import io
import json
import unittest
from unittest.mock import patch

from fraudflow.lambda_detection import handler
from fraudflow.scenario_context import INDICATOR_FIELDS


class FakeRuntime:
    def __init__(self):
        self.calls = []

    def invoke_endpoint(self, **request):
        self.calls.append(request)
        transaction = json.loads(request["Body"])
        prediction = {
            "transaction_id": transaction["transaction_id"],
            "risk_score": 0.9,
            "threshold": 0.34,
            "alert": True,
            "model_version": "model-v1",
        }
        return {"Body": io.BytesIO(json.dumps(prediction).encode("utf-8"))}


class FakeTable:
    def __init__(self):
        self.items = []

    def put_item(self, **request):
        self.items.append(request["Item"])

    def update_item(self, **request):
        self.items[-1]["investigation_dispatch_status"] = "queued"


class FakeQueue:
    def __init__(self):
        self.messages = []

    def send_message(self, **message):
        self.messages.append(message)


class DetectionLambdaTests(unittest.TestCase):
    def investigation_indicators(self):
        return {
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

    def transaction(self):
        return {
            "transaction_id": "tx-1",
            "step": 180,
            "amount": 12.5,
            "customer": "customer-1",
            "age": "3",
            "gender": "F",
            "zipcodeOri": "28007",
            "merchant": "merchant-1",
            "zipMerchant": "28007",
            "category": "es_transportation",
        }

    def test_handler_scores_persists_and_queues_one_result_email(self):
        runtime = FakeRuntime()
        table = FakeTable()
        queue = FakeQueue()
        record = self.transaction()
        event = {
            "Records": [{
                "messageId": "message-1",
                "body": json.dumps(record),
            }],
        }

        environment = {
            "FRAUDFLOW_TABLE_NAME": "transactions",
            "FRAUDFLOW_SAGEMAKER_ENDPOINT": "endpoint",
            "FRAUDFLOW_ALERT_QUEUE_URL": "queue-url",
        }
        with patch.dict("os.environ", environment), patch(
            "fraudflow.lambda_detection._clients", return_value=(runtime, table, queue)
        ):
            result = handler(event, None)

        self.assertEqual(result, {"batchItemFailures": []})
        self.assertTrue(table.items[0]["alert"])
        self.assertNotEqual(table.items[0]["customer"], record["customer"])
        self.assertEqual(table.items[0]["investigation_status"], "pending")
        self.assertEqual(table.items[0]["email_notification_status"], "requested")
        self.assertEqual(len(queue.messages), 1)
        message = json.loads(queue.messages[0]["MessageBody"])
        self.assertEqual(message, {"transaction_id": "tx-1", "notify_email": True})

    def test_handler_rejects_training_label_with_partial_failure(self):
        runtime = FakeRuntime()
        table = FakeTable()
        queue = FakeQueue()
        record = dict(self.transaction(), fraud=1)
        event = {
            "Records": [{
                "messageId": "message-2",
                "body": json.dumps(record),
            }],
        }

        environment = {
            "FRAUDFLOW_TABLE_NAME": "transactions",
            "FRAUDFLOW_SAGEMAKER_ENDPOINT": "endpoint",
            "FRAUDFLOW_ALERT_QUEUE_URL": "queue-url",
        }
        with patch.dict("os.environ", environment), patch(
            "fraudflow.lambda_detection._clients", return_value=(runtime, table, queue)
        ):
            result = handler(event, None)

        self.assertEqual(result, {"batchItemFailures": [{"itemIdentifier": "message-2"}]})
        self.assertEqual(runtime.calls, [])
        self.assertEqual(table.items, [])

    def test_synthetic_scenario_persists_indicators_but_not_expected_causes(self):
        runtime = FakeRuntime()
        table = FakeTable()
        queue = FakeQueue()
        transaction = self.transaction()
        indicators = self.investigation_indicators()
        payload = {
            "scenario_version": 1,
            "synthetic_scenario": True,
            "transaction_id": transaction["transaction_id"],
            "transaction": transaction,
            "investigation_indicators": indicators,
        }
        event = {"Records": [{"messageId": "scenario-1", "body": json.dumps(payload)}]}
        environment = {
            "FRAUDFLOW_TABLE_NAME": "transactions",
            "FRAUDFLOW_SAGEMAKER_ENDPOINT": "endpoint",
            "FRAUDFLOW_ALERT_QUEUE_URL": "queue-url",
        }
        with patch.dict("os.environ", environment), patch(
            "fraudflow.lambda_detection._clients", return_value=(runtime, table, queue)
        ):
            result = handler(event, None)

        self.assertEqual(result, {"batchItemFailures": []})
        self.assertTrue(table.items[0]["synthetic_scenario"])
        self.assertEqual(set(table.items[0]["investigation_indicators"]), INDICATOR_FIELDS)
        self.assertNotIn("investigation_cause", table.items[0])
        self.assertEqual(table.items[0]["investigation_status"], "pending")
        self.assertEqual(len(queue.messages), 1)

    def test_synthetic_scenario_rejects_cause_label(self):
        runtime = FakeRuntime()
        table = FakeTable()
        queue = FakeQueue()
        transaction = self.transaction()
        payload = {
            "scenario_version": 1,
            "synthetic_scenario": True,
            "transaction_id": transaction["transaction_id"],
            "transaction": transaction,
            "investigation_indicators": self.investigation_indicators(),
            "investigation_cause": ["account_takeover"],
        }
        event = {"Records": [{"messageId": "scenario-label", "body": json.dumps(payload)}]}
        environment = {
            "FRAUDFLOW_TABLE_NAME": "transactions",
            "FRAUDFLOW_SAGEMAKER_ENDPOINT": "endpoint",
        }
        with patch.dict("os.environ", environment), patch(
            "fraudflow.lambda_detection._clients", return_value=(runtime, table, queue)
        ):
            result = handler(event, None)

        self.assertEqual(result, {"batchItemFailures": [{"itemIdentifier": "scenario-label"}]})
        self.assertEqual(runtime.calls, [])
        self.assertEqual(table.items, [])

    def test_handler_reports_malformed_sqs_body(self):
        runtime = FakeRuntime()
        table = FakeTable()
        event = {"Records": [{"messageId": "message-bad", "body": "not-json"}]}
        queue = FakeQueue()
        environment = {
            "FRAUDFLOW_TABLE_NAME": "transactions",
            "FRAUDFLOW_SAGEMAKER_ENDPOINT": "endpoint",
        }

        with patch.dict("os.environ", environment), patch(
            "fraudflow.lambda_detection._clients", return_value=(runtime, table, queue)
        ):
            result = handler(event, None)

        self.assertEqual(result, {"batchItemFailures": [{"itemIdentifier": "message-bad"}]})
        self.assertEqual(runtime.calls, [])
        self.assertEqual(table.items, [])


if __name__ == "__main__":
    unittest.main()
