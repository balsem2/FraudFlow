import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from fraudflow.agentic_investigation import run_investigation, GroqToolLLM, BedrockToolLLM
from fraudflow.investigation import FraudInvestigationAgent
from fraudflow.dashboard_service import LocalHistory

TX = dict(customer='private-client', merchant='private-merchant', category='food', step=145, amount=400)
DECISION = dict(alert=True, risk_score=.9, threshold=.4)
CTX = dict(device='private-new-device', ip='203.0.113.5', country='TN',
    auth_failures_24h=4, synthetic=True, history=[dict(TX, step=144, amount=100,
    device='private-old-device', ip='192.0.2.1', country='TN')])


def call(name, args='{}', identifier='call-1'):
    return dict(role='assistant', tool_calls=[dict(id=identifier, type='function',
        function=dict(name=name, arguments=args))])


def final(causes, tools):
    return dict(content=json.dumps(dict(causes=causes, confidence='moderee',
        explanation='Indices suspects; verification humaine necessaire.',
        action='manual_review', evidence_tools=tools)))


class ScriptedLLM:
    name = 'scripted_test_only'

    def __init__(self, replies):
        self.replies, self.requests = iter(replies), []

    def step(self, messages, tools, timeout):
        self.requests.append(json.loads(json.dumps(messages)))
        return next(self.replies)


class AgenticTests(unittest.TestCase):
    def test_all_five_tools_then_final_without_more_tools(self):
        from fraudflow.agentic_investigation import TOOLS
        class ExhaustiveLLM:
            name = 'scripted_test_only'
            def step(self, messages, tools, timeout):
                results = [m for m in messages if m['role'] == 'tool']
                if not results:
                    return dict(tool_calls=[call(t['function']['name'], identifier=str(i))['tool_calls'][0]
                                            for i, t in enumerate(tools)])
                assert tools == []
                assert len(results) == 5
                return final(['unknown_device'], ['check_device_history'])
        result = run_investigation(ExhaustiveLLM(), DECISION, TX, CTX)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(len(result['tool_trace']), 5)
        self.assertEqual(result['turns'], 2)

    def test_groq_final_turn_disables_tool_calls(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, limit):
                return json.dumps({'choices': [{'message': final([], ['get_customer_history'])}]}).encode()
        with patch('urllib.request.urlopen', return_value=Response()) as mocked:
            GroqToolLLM('test', 'test-key').step([], [], 5)
        payload = json.loads(mocked.call_args.args[0].data)
        self.assertEqual(payload['tool_choice'], 'none')

    def test_http_diagnostic_does_not_leak_provider_body(self):
        import io
        from urllib.error import HTTPError
        for status, code in [(401, 'authentication_failed'), (429, 'rate_limit_or_quota'), (403, 'access_denied')]:
            error = HTTPError('https://api.groq.com', status, 'private-secret', {},
                              io.BytesIO(b'{"error":{"message":"private-secret"}}'))
            with patch('urllib.request.urlopen', side_effect=error):
                result = run_investigation(GroqToolLLM('model', 'private-secret'), DECISION, TX, CTX)
            self.assertEqual(result['stop_reason'], code)
            self.assertNotIn('private-secret', json.dumps(result))

    def test_next_tool_depends_on_previous_observation(self):
        class AdaptiveTestLLM:
            name = 'adaptive_test_only'

            def step(self, messages, tools, timeout):
                results = [json.loads(m['content']) for m in messages if m['role'] == 'tool']
                if not results:
                    return call('get_customer_history')
                if results[0]['amount_ratio'] < 3:
                    return final([], ['get_customer_history'])
                if len(results) == 1:
                    return call('check_device_history', identifier='security')
                return final(['unusual_amount', 'unknown_device'],
                             ['get_customer_history', 'check_device_history'])

        for amount, expected_calls in [(100, 1), (400, 2)]:
            with self.subTest(amount=amount):
                result = run_investigation(AdaptiveTestLLM(), DECISION, dict(TX, amount=amount), CTX)
                self.assertEqual(result['status'], 'completed')
                self.assertEqual(len(result['tool_trace']), expected_calls)

    def test_dynamodb_tool_trace_is_serializable(self):
        from decimal import Decimal
        from fraudflow.lambda_investigation import _storage_value
        value = _storage_value({'tool_trace': [{'result': {'mean_amount': 1.25, 'missing': None}}]})
        self.assertEqual(value['tool_trace'][0]['result']['mean_amount'], Decimal('1.25'))
        self.assertIsNone(value['tool_trace'][0]['result']['missing'])

    def test_final_cannot_override_xgboost_or_cite_unread_tools(self):
        override = json.loads(final(['unusual_amount'], ['get_customer_history'])['content'])
        override['alert'] = False
        for answer in [dict(content=json.dumps(override)), final(['unusual_amount'], ['get_merchant_history'])]:
            r = run_investigation(ScriptedLLM([call('get_customer_history'), answer]), DECISION, TX, CTX)
            self.assertEqual(r['status'], 'degraded')
            self.assertNotIn('alert', r)

    def test_llm_selects_tools_and_receives_results_before_next_turn(self):
        llm = ScriptedLLM([call('check_device_history'),
            call('get_customer_history', identifier='call-2'),
            final(['unknown_device', 'unusual_amount'], ['check_device_history', 'get_customer_history'])])
        result = FraudInvestigationAgent(llm).investigate(DECISION, TX, CTX)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual([t['tool'] for t in result['tool_trace']], ['check_device_history', 'get_customer_history'])
        self.assertEqual(llm.requests[1][-1]['role'], 'tool')
        outbound = json.dumps(llm.requests)
        for value in ['private-client', 'private-merchant', 'private-new-device', '203.0.113.5']:
            self.assertNotIn(value, outbound)
        self.assertNotIn('alert', result)
        self.assertEqual(DECISION['risk_score'], .9)

    def test_synthetic_scenario_uses_validated_precomputed_indicators(self):
        from fraudflow.scenario_context import INDICATOR_FIELDS
        values = {field: None for field in INDICATOR_FIELDS}
        values.update({
            "history_count": 10,
            "mean_amount": 50,
            "amount_ratio": 4,
            "merchant_history_count": 0,
            "merchant_mean_amount": None,
            "prior_mean_risk": 0.1,
            "prior_high_risk_rate_at_0_5": 0,
            "merchant_mean_risk": None,
            "transactions_last_hour": 6,
            "auth_failures_24h": 4,
            "new_merchant": True,
            "new_category": False,
            "unknown_device": True,
            "unknown_ip": True,
            "geographic_anomaly": False,
        })
        llm = ScriptedLLM([
            call('get_customer_history'),
            final(['unusual_amount'], ['get_customer_history']),
        ])
        result = run_investigation(
            llm,
            DECISION,
            TX,
            {"synthetic": True},
            precomputed_indicators=values,
        )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["indicators"]["amount_ratio"], 4)
        self.assertEqual(result["context_source"], "synthetic")

    def test_sqlite_is_read_only_and_loaded_only_on_tool_request(self):
        with tempfile.TemporaryDirectory() as temp:
            history = LocalHistory(Path(temp)/'history.db')
            history.add(dict(TX, step=144, amount=100, id='prior'))
            history.add(dict(TX, step=146, id='future'))
            history.add(dict(TX, customer='someone-else', step=144, id='other'))
            before = history.path.read_bytes()
            calls = []
            def loader():
                calls.append(True)
                return history.context_for(TX)
            llm = ScriptedLLM([call('get_customer_history'), final(['unusual_amount'], ['get_customer_history'])])
            result = run_investigation(llm, DECISION, TX, {'_history_loader': loader})
            self.assertEqual(result['indicators']['history_count'], 1)
            self.assertEqual(len(calls), 1)
            self.assertEqual(history.path.read_bytes(), before)

    def test_no_alert_no_llm_or_history_access(self):
        llm = ScriptedLLM([])
        with self.assertRaises(ValueError):
            run_investigation(llm, dict(DECISION, alert=False), TX, CTX)
        self.assertEqual(llm.requests, [])

    def test_arbitrary_sql_other_customer_unknown_tool_and_repeats_rejected(self):
        for replies in [[call('execute_sql')], [call('get_customer_history', '{"customer":"other"}')],
                        [call('get_customer_history'), call('get_customer_history', identifier='call-2')]]:
            with self.subTest(replies=replies):
                result = run_investigation(ScriptedLLM(replies), DECISION, TX, CTX)
                self.assertEqual(result['status'], 'degraded')
                self.assertEqual(result['causes'], [])

    def test_unsupported_final_and_missing_evidence_fail_closed(self):
        for replies in [[final(['unknown_device'], ['check_device_history'])],
                        [call('get_customer_history'), final(['unknown_device'], ['get_customer_history'])]]:
            result = run_investigation(ScriptedLLM(replies), DECISION, TX, CTX)
            self.assertEqual(result['status'], 'degraded')

    def test_budget_and_timeout_do_not_claim_success_or_mock(self):
        llm = ScriptedLLM([call('get_customer_history')])
        r = run_investigation(llm, DECISION, TX, CTX, max_turns=1)
        self.assertEqual(r['stop_reason'], 'budget_exhausted')
        self.assertEqual(r['status'], 'degraded')
        self.assertEqual(r['backend'], 'scripted_test_only')
        self.assertEqual(run_investigation(ScriptedLLM([]), DECISION, TX, CTX, budget_seconds=0)['turns'], 1)
        class Timeout:
            name = 'timeout_test'
            def step(self, *args, **kwargs):
                raise TimeoutError('secret provider details')
        result = run_investigation(Timeout(), DECISION, TX, CTX)
        self.assertNotIn('secret provider details', json.dumps(result))
        self.assertEqual(result['status'], 'degraded')

    def test_bedrock_tool_use_round_trip(self):
        class Client:
            def converse(self, **request):
                self.request = request
                return {'output': {'message': {'content': [{'text': final([], ['get_customer_history'])['content']}]}}}
        client = Client()
        llm = BedrockToolLLM('test', client=client)
        messages = [dict(role='system', content='system'), dict(role='user', content='input'),
                    dict(call('get_customer_history'), content=None),
                    dict(role='tool', tool_call_id='call-1', content='{"history_count":0}')]
        from fraudflow.agentic_investigation import TOOLS
        llm.step(messages, TOOLS, 5)
        self.assertEqual(client.request['messages'][-1]['content'][0]['toolResult']['toolUseId'], 'call-1')
        self.assertEqual(len(client.request['toolConfig']['tools']), 5)

    def test_groq_request_has_native_tools_and_fixed_endpoint(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, limit):
                return json.dumps({'choices': [{'message': call('check_device_history')}]}).encode()
        with patch('urllib.request.urlopen', return_value=Response()) as mocked:
            from fraudflow.agentic_investigation import TOOLS
            result = GroqToolLLM('test-model', 'test-key').step([], TOOLS, 5)
            req = mocked.call_args.args[0]
            self.assertEqual(req.full_url, 'https://api.groq.com/openai/v1/chat/completions')
            self.assertEqual(req.get_header('User-agent'), 'FraudFlow/1.0')
            self.assertEqual(req.get_header('Accept'), 'application/json')
            self.assertEqual(len(json.loads(req.data)['tools']), 5)
            self.assertEqual(result['tool_calls'][0]['function']['name'], 'check_device_history')
