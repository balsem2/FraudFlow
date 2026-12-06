"""Package synthetic investigation scenarios without their expected-cause labels."""
import argparse
import csv
import json
from pathlib import Path

from fraudflow.contract import FEATURES
from fraudflow.scenario_context import (
    BOOLEAN_INDICATORS,
    INDICATOR_FIELDS,
    validate_investigation_indicators,
)

FORBIDDEN_FIELDS = {"fraud", "investigation_cause", "label_source"}
MAX_SQS_MESSAGE_BYTES = 240_000


def _indicator_value(field, raw):
    if raw == "":
        return None
    if field in BOOLEAN_INDICATORS:
        if raw not in ("True", "False"):
            raise ValueError(f"invalid boolean value in {field}")
        return raw == "True"
    return float(raw)


def _read_indicators(path):
    indicators = {}
    with Path(path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"transaction_id", *INDICATOR_FIELDS, "investigation_cause", "label_source"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("indicator CSV is missing required columns")
        for row in reader:
            transaction_id = row["transaction_id"]
            if not transaction_id or transaction_id in indicators:
                raise ValueError("indicator CSV contains an empty or duplicate transaction_id")
            values = {
                field: _indicator_value(field, row[field])
                for field in sorted(INDICATOR_FIELDS)
            }
            indicators[transaction_id] = validate_investigation_indicators(values)
    return indicators


def package_scenarios(events_path, indicators_path, output_path):
    indicators = _read_indicators(indicators_path)
    seen = set()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with Path(events_path).open(encoding="utf-8") as source, output_path.open(
        "w", encoding="utf-8", newline="\n"
    ) as target:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            event = json.loads(line)
            transaction = event.get("transaction")
            transaction_id = event.get("transaction_id")
            if (
                event.get("synthetic") is not True
                or not isinstance(transaction, dict)
                or transaction_id != transaction.get("transaction_id")
                or transaction_id not in indicators
            ):
                raise ValueError(f"invalid or unmatched synthetic event on line {line_number}")
            if FORBIDDEN_FIELDS.intersection(transaction):
                raise ValueError(f"evaluation labels found in event on line {line_number}")
            clean_transaction = {
                field: transaction[field]
                for field in (*FEATURES, "transaction_id")
            }
            payload = {
                "scenario_version": 1,
                "synthetic_scenario": True,
                "transaction_id": transaction_id,
                "transaction": clean_transaction,
                "investigation_indicators": indicators[transaction_id],
            }
            encoded = json.dumps(payload, allow_nan=False, separators=(",", ":"))
            if len(encoded.encode("utf-8")) > MAX_SQS_MESSAGE_BYTES:
                raise ValueError(f"scenario on line {line_number} exceeds the SQS message limit")
            target.write(encoded + "\n")
            seen.add(transaction_id)

    if seen != set(indicators):
        raise ValueError("event and indicator files contain different transaction IDs")
    return len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", default="data/investigation_synthetic.jsonl")
    parser.add_argument("--indicators", default="data/investigation_synthetic.indicators.csv")
    parser.add_argument("--output", default="artifacts/aws/investigation_scenarios.jsonl")
    args = parser.parse_args()
    count = package_scenarios(args.events, args.indicators, args.output)
    print(f"Packaged {count} synthetic scenarios without expected-cause labels.")


if __name__ == "__main__":
    main()
