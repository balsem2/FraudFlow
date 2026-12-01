"""Invoke investigation Lambda for one existing alert, then verify DynamoDB."""
import argparse
import json

import boto3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transaction-id", required=True)
    parser.add_argument("--profile")
    parser.add_argument("--region", default="eu-north-1")
    parser.add_argument("--function", default="fraudflow-investigation")
    parser.add_argument("--table", default="fraudflow-transactions")
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    table = session.resource("dynamodb").Table(args.table)
    key = {"transaction_id": args.transaction_id}
    before = table.get_item(Key=key, ConsistentRead=True).get("Item", {})
    if not before.get("alert"):
        raise SystemExit("Choose an existing alerted transaction; no record was modified.")
    if before.get("investigation_status") == "completed":
        raise SystemExit("Already investigated: choose a pending alert to test a NEW LLM invocation.")
    response = session.client("lambda").invoke(
        FunctionName=args.function,
        Payload=json.dumps({"Records": [{"messageId": "manual-smoke-test",
            "body": json.dumps(key)}]}).encode(),
    )
    body = json.loads(response["Payload"].read())
    after = table.get_item(Key=key, ConsistentRead=True).get("Item", {})
    investigation = after.get("investigation", {})
    unchanged = all(before.get(k) == after.get(k) for k in ("alert", "risk_score", "threshold"))
    success = (not response.get("FunctionError") and body.get("batchItemFailures") == []
               and investigation.get("status") == "completed"
               and investigation.get("backend") == "groq" and unchanged)
    # No raw transaction, secrets, provider payloads, or PII printed.
    print(json.dumps({"success": success, "decision_unchanged": unchanged,
        "status": investigation.get("status"), "backend": investigation.get("backend"),
        "stop_reason": investigation.get("stop_reason"),
        "tools": [t.get("tool") for t in investigation.get("tool_trace", [])]}, indent=2))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
