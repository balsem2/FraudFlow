import json
import unittest

from fraudflow.aws_scenario_producer import load_scenario, publish_scenario
from fraudflow.scenario_context import INDICATOR_FIELDS


def scenario():
    indicators = {field: None for field in INDICATOR_FIELDS}
    indicators.update({
        "history_count": 1,
        "mean_amount": 10.0,
        "amount_ratio": 4.0,
        "merchant_history_count": 0,
        "prior_mean_risk": 0.1,
        "prior_high_risk_rate_at_0_5": 0.0,
        "transactions_last_hour": 5,
        "auth_failures_24h": 3,
        "new_merchant": True,
        "new_category": False,
        "unknown_device": True,
        "unknown_ip": True,
        "geographic_anomaly": False,
    })
    return {
        "scenario_version": 1,
        "synthetic_scenario": True,
        "transaction_id": "tx-1",
        "transaction": {"transaction_id": "tx-1"},
        "investigation_indicators": indicators,
    }


class FakeBody:
    def __init__(self, lines):
        self.lines = lines
        self.closed = False

    def iter_lines(self):
        return iter(self.lines)

    def close(self):
        self.closed = True


class AwsScenarioProducerTests(unittest.TestCase):
    def test_publishes_only_validated_scenario_data(self):
        payload = scenario()

        class S3:
            def get_object(self, **request):
                self.request = request
                return {"Body": FakeBody([json.dumps(payload).encode()])}

        class SQS:
            def send_message(self, **request):
                self.request = request
                return {"MessageId": "message-1"}

        s3, sqs = S3(), SQS()
        transaction_id, message_id = publish_scenario(
            s3, sqs, "private-bucket", "scenarios.jsonl", 0, "queue"
        )
        self.assertEqual((transaction_id, message_id), ("tx-1", "message-1"))
        self.assertEqual(s3.request, {"Bucket": "private-bucket", "Key": "scenarios.jsonl"})
        sent = json.loads(sqs.request["MessageBody"])
        self.assertNotIn("investigation_cause", sent)
        self.assertNotIn("label_source", sent)

    def test_rejects_expected_cause_label_in_uploaded_scenario(self):
        payload = scenario()
        payload["investigation_cause"] = ["unusual_amount"]
        body = FakeBody([json.dumps(payload).encode()])

        class S3:
            def get_object(self, **request):
                return {"Body": body}

        with self.assertRaisesRegex(ValueError, "invalid envelope"):
            load_scenario(S3(), "private-bucket", "scenarios.jsonl", 0)
        self.assertTrue(body.closed)


if __name__ == "__main__":
    unittest.main()
