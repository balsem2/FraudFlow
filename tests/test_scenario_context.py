import csv
import json
import tempfile
import unittest
from pathlib import Path

from fraudflow.scenario_context import INDICATOR_FIELDS
from scripts.package_investigation_scenarios import package_scenarios


def indicator_row():
    values = {field: None for field in INDICATOR_FIELDS}
    values.update({
        "history_count": 12,
        "mean_amount": 40.0,
        "amount_ratio": 4.0,
        "merchant_history_count": 0,
        "merchant_mean_amount": None,
        "prior_mean_risk": 0.1,
        "prior_high_risk_rate_at_0_5": 0.0,
        "merchant_mean_risk": None,
        "transactions_last_hour": 5,
        "auth_failures_24h": 4,
        "new_merchant": True,
        "new_category": False,
        "unknown_device": True,
        "unknown_ip": True,
        "geographic_anomaly": False,
    })
    return values


class ScenarioContextTests(unittest.TestCase):
    def test_package_strips_expected_causes_and_keeps_only_transaction_evidence(self):
        transaction = {
            "transaction_id": "tx-1",
            "step": 180,
            "amount": 160.0,
            "customer": "customer-1",
            "age": "3",
            "gender": "F",
            "zipcodeOri": "28007",
            "merchant": "merchant-1",
            "zipMerchant": "28007",
            "category": "es_food",
        }
        event = {
            "synthetic": True,
            "transaction_id": "tx-1",
            "transaction": transaction,
            "context": {"synthetic": True, "device": "synthetic-device"},
            "investigation_cause": ["unusual_amount"],
            "label_source": "injected_security_scenario_not_real_fraud",
        }
        row = {
            "transaction_id": "tx-1",
            **indicator_row(),
            "investigation_cause": "unusual_amount",
            "label_source": "injected_security_scenario_not_real_fraud",
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            events_path = root / "events.jsonl"
            indicators_path = root / "indicators.csv"
            output_path = root / "aws-scenarios.jsonl"
            events_path.write_text(json.dumps(event) + "\n", encoding="utf-8")
            with indicators_path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=row)
                writer.writeheader()
                writer.writerow(row)

            self.assertEqual(package_scenarios(events_path, indicators_path, output_path), 1)
            payload = json.loads(output_path.read_text(encoding="utf-8"))

        self.assertEqual(payload["transaction"], transaction)
        self.assertEqual(set(payload["investigation_indicators"]), INDICATOR_FIELDS)
        self.assertNotIn("investigation_cause", payload)
        self.assertNotIn("label_source", payload)
        self.assertNotIn("fraud", payload["transaction"])
        self.assertFalse({"context", "investigation_cause", "label_source"}.intersection(payload))

    def test_package_rejects_mismatched_event_and_indicator_ids(self):
        event = {
            "synthetic": True,
            "transaction_id": "tx-1",
            "transaction": {"transaction_id": "tx-1"},
        }
        row = {
            "transaction_id": "tx-other",
            **indicator_row(),
            "investigation_cause": "",
            "label_source": "",
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            events_path = root / "events.jsonl"
            indicators_path = root / "indicators.csv"
            events_path.write_text(json.dumps(event) + "\n", encoding="utf-8")
            with indicators_path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=row)
                writer.writeheader()
                writer.writerow(row)
            with self.assertRaisesRegex(ValueError, "invalid or unmatched"):
                package_scenarios(events_path, indicators_path, root / "output.jsonl")


if __name__ == "__main__":
    unittest.main()
