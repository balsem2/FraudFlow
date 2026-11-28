"""Replay BankSim transactions to the configured SQS queue."""
import argparse
from datetime import datetime, timezone
import json
import os
import time

from fraudflow.replay import load_transactions


def publish(data, queue_url, run_id, client, batch_size=10, max_attempts=5):
    if batch_size < 1 or batch_size > 10:
        raise ValueError("batch_size must be between 1 and 10")
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")

    rows = data.to_dict("records")
    for offset in range(0, len(rows), batch_size):
        entries = []
        for position, transaction in enumerate(rows[offset:offset + batch_size], offset):
            clean = {
                key: value.item() if hasattr(value, "item") else value
                for key, value in transaction.items()
                if key not in {"fraud", "_investigation_context", "investigation_cause"}
            }
            clean["transaction_id"] = f"{run_id}:{position}"
            clean["timestamp"] = datetime.now(timezone.utc).isoformat()
            clean["schema_version"] = 1
            entries.append({
                "Id": str(position - offset),
                "MessageBody": json.dumps(clean, separators=(",", ":"), allow_nan=False),
            })

        remaining = entries
        for attempt in range(max_attempts):
            response = client.send_message_batch(QueueUrl=queue_url, Entries=remaining)
            failures = response.get("Failed", [])
            if not failures:
                break
            failed_ids = {failure["Id"] for failure in failures}
            if not failed_ids.issubset({entry["Id"] for entry in remaining}):
                raise RuntimeError("SQS returned a failure for an unknown batch entry")
            permanent_failures = [failure for failure in failures if failure.get("SenderFault")]
            if permanent_failures:
                codes = ", ".join(sorted({failure.get("Code", "Unknown") for failure in permanent_failures}))
                raise RuntimeError(f"SQS rejected {len(permanent_failures)} invalid messages ({codes})")
            remaining = [entry for entry in remaining if entry["Id"] in failed_ids]
            if attempt + 1 == max_attempts:
                raise RuntimeError(
                    f"SQS did not accept {len(remaining)} messages after {max_attempts} attempts"
                )
            time.sleep(min(2 ** attempt, 8))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=os.getenv("FRAUDFLOW_DATA_PATH", "data/banksim.csv"))
    parser.add_argument("--queue-url", default=os.getenv("FRAUDFLOW_TRANSACTION_QUEUE_URL"))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--region", default=os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION"))
    args = parser.parse_args()
    if not args.queue_url:
        parser.error("--queue-url or FRAUDFLOW_TRANSACTION_QUEUE_URL is required")
    if not args.region:
        parser.error("--region or AWS_REGION is required")

    import boto3

    data = load_transactions(args.data)
    client = boto3.client("sqs", region_name=args.region)
    publish(data, args.queue_url, args.run_id, client)
    print(f"Published {len(data)} transactions to SQS with run-id {args.run_id}.")


if __name__ == "__main__":
    main()
