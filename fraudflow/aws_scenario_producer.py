"""Publish one sanitized synthetic investigation scenario to the AWS SQS queue."""
import argparse
import json
import os

from fraudflow.scenario_context import validate_investigation_indicators

EXPECTED_FIELDS = {
    "scenario_version",
    "synthetic_scenario",
    "transaction_id",
    "transaction",
    "investigation_indicators",
}


def load_scenario(s3, bucket, key, index):
    if index < 0:
        raise ValueError("scenario index must be non-negative")
    response = s3.get_object(Bucket=bucket, Key=key)
    body = response["Body"]
    try:
        for position, line in enumerate(body.iter_lines()):
            if position != index:
                continue
            payload = json.loads(line)
            if (
                not isinstance(payload, dict)
                or set(payload) != EXPECTED_FIELDS
                or payload["scenario_version"] != 1
                or payload["synthetic_scenario"] is not True
                or not isinstance(payload["transaction"], dict)
                or payload["transaction_id"] != payload["transaction"].get("transaction_id")
            ):
                raise ValueError("uploaded scenario has an invalid envelope")
            transaction = payload["transaction"]
            if {"fraud", "investigation_cause", "label_source"}.intersection(transaction):
                raise ValueError("uploaded scenario contains evaluation labels")
            payload["investigation_indicators"] = validate_investigation_indicators(
                payload["investigation_indicators"]
            )
            return payload
    finally:
        body.close()
    raise ValueError("scenario index is outside the uploaded dataset")


def publish_scenario(s3, sqs, bucket, key, index, queue_url):
    payload = load_scenario(s3, bucket, key, index)
    body = json.dumps(payload, allow_nan=False, separators=(",", ":"))
    if len(body.encode("utf-8")) > 256_000:
        raise ValueError("scenario exceeds the SQS message size limit")
    response = sqs.send_message(QueueUrl=queue_url, MessageBody=body)
    return payload["transaction_id"], response["MessageId"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-index", type=int, required=True)
    parser.add_argument("--bucket", default=os.getenv("FRAUDFLOW_MODEL_BUCKET"))
    parser.add_argument("--key", default="investigation/synthetic-scenarios.jsonl")
    parser.add_argument("--queue-url", default=os.getenv("FRAUDFLOW_TRANSACTION_QUEUE_URL"))
    parser.add_argument("--region", default=os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION"))
    parser.add_argument("--profile", default=os.getenv("AWS_PROFILE"))
    args = parser.parse_args()
    if not args.bucket or not args.queue_url or not args.region:
        parser.error("bucket, queue URL, and region are required")

    import boto3

    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    transaction_id, message_id = publish_scenario(
        session.client("s3"),
        session.client("sqs"),
        args.bucket,
        args.key,
        args.scenario_index,
        args.queue_url,
    )
    print(f"Published synthetic scenario {args.scenario_index} as {transaction_id} ({message_id}).")


if __name__ == "__main__":
    main()
