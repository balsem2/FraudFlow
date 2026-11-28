import json
import unittest

import pandas as pd

from fraudflow.aws_producer import publish


class PartialFailureSqs:
    def __init__(self):
        self.calls = []

    def send_message_batch(self, **request):
        self.calls.append(request["Entries"])
        if len(self.calls) == 1:
            return {
                "Successful": [{"Id": "0", "MessageId": "message-1"}],
                "Failed": [
                    {
                        "Id": "1",
                        "Code": "ServiceUnavailable",
                        "SenderFault": False,
                    },
                ],
            }
        return {"Successful": [{"Id": "1", "MessageId": "message-2"}]}


class AwsProducerTests(unittest.TestCase):
    def test_sqs_retries_only_failed_messages_without_label(self):
        transactions = pd.DataFrame([
            {
                "step": 1,
                "amount": 10.0,
                "customer": "customer-1",
                "age": "3",
                "gender": "F",
                "zipcodeOri": "28007",
                "merchant": "merchant-1",
                "zipMerchant": "28007",
                "category": "es_food",
                "fraud": 1,
            },
            {
                "step": 2,
                "amount": 20.0,
                "customer": "customer-2",
                "age": "2",
                "gender": "M",
                "zipcodeOri": "28007",
                "merchant": "merchant-2",
                "zipMerchant": "28007",
                "category": "es_food",
                "fraud": 0,
            },
        ])
        client = PartialFailureSqs()

        publish(transactions, "queue-url", "run-1", client, batch_size=2)

        first = [json.loads(entry["MessageBody"]) for entry in client.calls[0]]
        retried = [json.loads(entry["MessageBody"]) for entry in client.calls[1]]
        self.assertEqual([row["transaction_id"] for row in first], ["run-1:0", "run-1:1"])
        self.assertEqual(len(retried), 1)
        self.assertEqual(retried[0]["transaction_id"], "run-1:1")
        self.assertTrue(all("fraud" not in row for row in first))

    def test_sqs_batch_size_cannot_exceed_api_limit(self):
        transactions = pd.DataFrame([{"step": 1, "amount": 1}])
        with self.assertRaisesRegex(ValueError, "between 1 and 10"):
            publish(transactions, "queue-url", "run-1", PartialFailureSqs(), batch_size=11)

    def test_sqs_permanent_failure_is_reported_without_retry(self):
        class InvalidMessageSqs:
            def __init__(self):
                self.calls = 0

            def send_message_batch(self, **request):
                self.calls += 1
                return {
                    "Failed": [{
                        "Id": "0",
                        "Code": "InvalidMessageContents",
                        "SenderFault": True,
                    }],
                }

        client = InvalidMessageSqs()
        transactions = pd.DataFrame([{"step": 1, "amount": 1}])

        with self.assertRaisesRegex(RuntimeError, "InvalidMessageContents"):
            publish(transactions, "queue-url", "run-1", client)

        self.assertEqual(client.calls, 1)


if __name__ == "__main__":
    unittest.main()
