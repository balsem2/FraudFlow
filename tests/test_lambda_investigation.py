import json
import sys
import types
import unittest
from unittest.mock import patch

from fraudflow.lambda_investigation import handler
from fraudflow.scenario_context import INDICATOR_FIELDS


class FakeBedrock:
    name = "bedrock"

    def __init__(self):
        self.calls = 0

    def generate(self, evidence):
        self.calls += 1
        causes = evidence["candidate_causes"]
        return {
            "causes": causes,
            "confidence": "faible" if not causes else "modérée",
            "explanation": "Aucun indice fort dans l'historique fourni.",
            "action": "manual_review",
        }


class FakeTable:
    def __init__(self):
        self.item = {
            "transaction_id": "tx-1",
            "customer_hash": "hashed-customer",
            "customer": "hashed-customer",
            "merchant": "hashed-merchant",
            "category": "es_food",
            "step": 180,
            "amount": 12.5,
            "created_at": "2026-01-01T00:00:00Z",
            "risk_score": 0.9,
            "threshold": 0.34,
            "alert": True,
            "investigation_status": "pending",
        }
        self.query_calls = 0
        self.updates = []

    def get_item(self, **request):
        return {"Item": self.item}

    def query(self, **request):
        self.query_calls += 1
        return {"Items": []}

    def update_item(self, **request):
        self.updates.append(request)
        values = request["ExpressionAttributeValues"]
        if ":processing" in values:
            self.item["investigation_status"] = values[":processing"]
        if ":investigation" in values:
            self.item["investigation"] = values[":investigation"]
            self.item["investigation_status"] = values[":status"]


class FakeKey:
    def __init__(self, name):
        self.name = name

    def eq(self, value):
        return self

    def lt(self, value):
        return self

    def __and__(self, other):
        return self


class InvestigationLambdaTests(unittest.TestCase):
    def test_synthetic_investigation_uses_stored_indicators_without_customer_history_query(self):
        from unittest.mock import MagicMock
        table = FakeTable()
        indicators = {
            field: (
                True if field in {"new_merchant", "unknown_device", "unknown_ip"}
                else False if field in {"new_category", "geographic_anomaly"}
                else 0 if field in {
                    "history_count", "merchant_history_count", "transactions_last_hour",
                    "auth_failures_24h",
                }
                else None
            )
            for field in INDICATOR_FIELDS
        }
        table.item["synthetic_scenario"] = True
        table.item["investigation_indicators"] = indicators
        llm = MagicMock(name="llm")
        llm.name = "groq"
        result = {"status": "completed", "backend": "groq"}
        with patch.dict("os.environ", {"FRAUDFLOW_CUSTOMER_INDEX": "customer-history-index"}), \
             patch("fraudflow.lambda_investigation._clients", return_value=table), \
             patch("fraudflow.lambda_investigation._configured_llm", return_value=llm), \
             patch("fraudflow.lambda_investigation.FraudInvestigationAgent") as agent, \\
             patch("fraudflow.lambda_investigation._email_investigation_result"):
            agent.return_value.investigate.return_value = result
            event = {"Records": [{"messageId": "m-synthetic", "body": '{"transaction_id":"tx-1","notify_email":true}'}]}
            self.assertEqual(handler(event, None), {"batchItemFailures": []})

        self.assertEqual(table.query_calls, 0)
        call_args = agent.return_value.investigate.call_args
        self.assertEqual(call_args.kwargs["precomputed_indicators"], indicators)
        self.assertTrue(call_args.args[2]["synthetic"])

    def test_groq_reads_key_from_secrets_manager(self):
        from fraudflow.lambda_investigation import _configured_llm
        from unittest.mock import MagicMock
        secret_client = MagicMock()
        secret_client.get_secret_value.return_value = {"SecretString": "gsk_test-only"}
        env = {"FRAUDFLOW_LLM_MODE": "groq", "FRAUDFLOW_GROQ_MODEL": "test-model",
               "FRAUDFLOW_GROQ_SECRET_ARN": "arn:test-secret"}
        with patch.dict("os.environ", env, clear=True), patch("boto3.client", return_value=secret_client):
            llm = _configured_llm()
        self.assertEqual(llm.name, "groq")
        self.assertEqual(llm.api_key, "gsk_test-only")
        self.assertEqual(llm.model, "test-model")
        secret_client.get_secret_value.assert_called_once_with(SecretId="arn:test-secret")

    def test_groq_completed_result_is_acknowledged_and_not_retried(self):
        from unittest.mock import MagicMock
        table = FakeTable()
        llm = MagicMock(name="llm")
        llm.name = "groq"
        result = {"status": "completed", "backend": "groq", "tool_trace": [
            {"result": {"mean_amount": 12.5}}]}
        with patch.dict("os.environ", {"FRAUDFLOW_CUSTOMER_INDEX": "customer-history-index"}), \
             patch("fraudflow.lambda_investigation._clients", return_value=table), \
             patch("fraudflow.lambda_investigation._configured_llm", return_value=llm) as factory, \
             patch("fraudflow.lambda_investigation.FraudInvestigationAgent") as agent, \
             patch("fraudflow.lambda_investigation._email_investigation_result"):
            agent.return_value.investigate.return_value = result
            event = {"Records": [{"messageId": "m1", "body": '{"transaction_id":"tx-1","notify_email":true}'}]}
            self.assertEqual(handler(event, None), {"batchItemFailures": []})
            self.assertEqual(handler(event, None), {"batchItemFailures": []})
            factory.assert_called_once()
        self.assertEqual(table.item["investigation_status"], "completed")

    def test_groq_failure_retries_without_leaking_secret(self):
        table = FakeTable()
        with patch.dict("os.environ", {"FRAUDFLOW_CUSTOMER_INDEX": "customer-history-index"}), \
             patch("fraudflow.lambda_investigation._clients", return_value=table), \
             patch("fraudflow.lambda_investigation._configured_llm", side_effect=ValueError("secret-value")), \
             self.assertLogs("fraudflow.lambda_investigation", level="ERROR") as logs:
            result = handler({"Records": [{"messageId": "m1", "body": '{"transaction_id":"tx-1","notify_email":true}'}]}, None)
        self.assertEqual(result, {"batchItemFailures": [{"itemIdentifier": "m1"}]})
        self.assertNotIn("secret-value", str(logs.output))

    def test_handler_persists_bedrock_investigation_for_alert(self):
        table = FakeTable()
        bedrock = FakeBedrock()
        event = {
            "Records": [{
                "messageId": "message-1",
                "body": json.dumps({"transaction_id": "tx-1", "notify_email": True}),
            }],
        }
        environment = {
            "FRAUDFLOW_TABLE_NAME": "transactions",
            "FRAUDFLOW_CUSTOMER_INDEX": "customer-history-index",
            "FRAUDFLOW_BEDROCK_MODEL_ID": "model-id",
            "FRAUDFLOW_BEDROCK_REGION": "eu-north-1",
        }
        conditions = types.ModuleType("boto3.dynamodb.conditions")
        conditions.Key = FakeKey
        dynamodb = types.ModuleType("boto3.dynamodb")
        dynamodb.conditions = conditions
        boto3 = types.ModuleType("boto3")
        boto3.dynamodb = dynamodb

        with patch.dict("os.environ", environment), patch.dict(
            sys.modules,
            {
                "boto3": boto3,
                "boto3.dynamodb": dynamodb,
                "boto3.dynamodb.conditions": conditions,
            },
        ), patch(
            "fraudflow.lambda_investigation._clients", return_value=table
        ), patch("fraudflow.lambda_investigation.BedrockLLM", return_value=bedrock), patch(
            "fraudflow.lambda_investigation._email_investigation_result"
        ):
            result = handler(event, None)

        self.assertEqual(result, {"batchItemFailures": []})
        self.assertEqual(bedrock.calls, 1)
        self.assertEqual(table.item["investigation_status"], "completed")
        self.assertEqual(table.item["investigation"]["backend"], "bedrock")
        self.assertEqual(table.item["investigation"]["status"], "completed")


if __name__ == "__main__":
    unittest.main()
