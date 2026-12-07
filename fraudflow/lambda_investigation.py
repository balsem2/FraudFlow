"""SQS-triggered, alert-only investigation with a configured remote LLM."""
from datetime import datetime, timezone
from decimal import Decimal
import json
import logging
import os
import time

from fraudflow.investigation import BedrockLLM, FraudInvestigationAgent
from fraudflow.scenario_context import validate_investigation_indicators

LOGGER = logging.getLogger(__name__)


def _storage_value(value):
    """DynamoDB resource serializer requires Decimal, including nested tool traces."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: _storage_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_storage_value(item) for item in value]
    return value


def _clients():
    import boto3

    return boto3.resource("dynamodb").Table(os.environ["FRAUDFLOW_TABLE_NAME"])


def _configured_llm():
    mode = os.getenv("FRAUDFLOW_LLM_MODE", "bedrock")
    if mode == "groq":
        import boto3
        from botocore.config import Config
        from fraudflow.agentic_investigation import GroqToolLLM
        # Only the secret ARN is deployed by Terraform. Never log the value or
        # persist it in environment variables, Terraform state, or tool traces.
        secret = boto3.client("secretsmanager", config=Config(
            connect_timeout=3, read_timeout=5, retries={"total_max_attempts": 1}
        )).get_secret_value(SecretId=os.environ["FRAUDFLOW_GROQ_SECRET_ARN"])
        key = secret.get("SecretString", "").strip()
        if not key.startswith("gsk_") or not key.isascii() or any(c.isspace() for c in key):
            raise ValueError("Invalid Groq secret format")
        return GroqToolLLM(os.environ["FRAUDFLOW_GROQ_MODEL"], api_key=key)
    model_id = os.environ["FRAUDFLOW_BEDROCK_MODEL_ID"]
    region = os.environ["FRAUDFLOW_BEDROCK_REGION"]
    if mode == "bedrock_agent":
        from fraudflow.agentic_investigation import BedrockToolLLM
        return BedrockToolLLM(model_id, region)
    if mode == "bedrock":
        return BedrockLLM(model_id, region)
    raise ValueError("Unsupported AWS investigation mode")


def _investigate(table, transaction_id):
    from boto3.dynamodb.conditions import Key

    response = table.get_item(Key={"transaction_id": transaction_id}, ConsistentRead=True)
    item = response.get("Item")
    if not item or not item.get("alert"):
        raise ValueError("Investigation event has no matching alert")
    if item.get("investigation_status") in {"completed", "degraded"} and item.get("investigation"):
        return

    table.update_item(
        Key={"transaction_id": transaction_id},
        UpdateExpression="SET investigation_status = :processing",
        ConditionExpression="investigation_status IN (:pending, :degraded, :processing)",
        ExpressionAttributeValues={
            ":processing": "processing",
            ":pending": "pending",
            ":degraded": "degraded",
        },
    )
    try:
        precomputed_indicators = None
        if item.get("synthetic_scenario") is True:
            precomputed_indicators = validate_investigation_indicators(
                item.get("investigation_indicators")
            )
            context = {
                "timestamp": item["created_at"],
                "timestamp_source": "simulated",
                "synthetic": True,
            }
        else:
            prior = table.query(
                IndexName=os.environ["FRAUDFLOW_CUSTOMER_INDEX"],
                KeyConditionExpression=(
                    Key("customer_hash").eq(item["customer_hash"])
                    & Key("created_at").lt(item["created_at"])
                ),
                ScanIndexForward=False,
                Limit=100,
            ).get("Items", [])
            context = {
                "timestamp": item["created_at"],
                "timestamp_source": "observed",
                "history": [
                    {
                        "customer": row["customer"],
                        "merchant": row["merchant"],
                        "category": row["category"],
                        "step": row["step"],
                        "amount": row["amount"],
                        "risk_score": row["risk_score"],
                        "timestamp": row["created_at"],
                    }
                    for row in prior
                ],
            }
        transaction = {
            "customer": item["customer"],
            "merchant": item["merchant"],
            "category": item["category"],
            "step": item["step"],
            "amount": item["amount"],
        }
        decision = {
            "alert": True,
            "risk_score": float(item["risk_score"]),
            "threshold": float(item["threshold"]),
        }
        llm = _configured_llm()
        investigation = FraudInvestigationAgent(llm).investigate(
            decision,
            transaction,
            context,
            precomputed_indicators=precomputed_indicators,
        )
        table.update_item(
            Key={"transaction_id": transaction_id},
            UpdateExpression=(
                "SET investigation = :investigation, investigation_status = :status, "
                "investigated_at = :investigated_at"
            ),
            ExpressionAttributeValues={
                ":investigation": _storage_value(investigation),
                ":status": investigation["status"],
                ":investigated_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        if investigation["status"] not in {"completed", "degraded"}:
            raise RuntimeError("Investigation did not complete successfully")
    except Exception:
        table.update_item(
            Key={"transaction_id": transaction_id},
            UpdateExpression="SET investigation_status = :pending, retry_after = :retry_after",
            ExpressionAttributeValues={
                ":pending": "pending",
                ":retry_after": int(time.time()) + 60,
            },
        )
        raise


def _email_investigation_result(table, transaction_id):
    """Send one result email for a manually requested investigation."""
    topic_arn = os.getenv("FRAUDFLOW_FRAUD_ALERTS_TOPIC_ARN")
    if not topic_arn:
        raise RuntimeError("Fraud alert email topic is not configured")
    item = table.get_item(Key={"transaction_id": transaction_id}, ConsistentRead=True).get("Item")
    if not item or item.get("email_notification_status") != "requested":
        return
    investigation = item.get("investigation") or {}
    if investigation.get("status") not in {"completed", "degraded"}:
        raise RuntimeError("Investigation has no usable explanation; email was not sent")

    table.update_item(
        Key={"transaction_id": transaction_id},
        UpdateExpression="SET email_notification_status = :sending",
        ConditionExpression="email_notification_status = :requested",
        ExpressionAttributeValues={":sending": "sending", ":requested": "requested"},
    )
    import boto3

    score = float(item["risk_score"])
    fallback = investigation.get("status") == "degraded"
    prefix = "[explication de secours] " if fallback else ""
    subject = f"{prefix}FraudFlow: investigation result (score {score:.3f})"
    message = (
        "FraudFlow generated an investigation result for this new alert.\n"
        f"Analysis mode: {'rule-based fallback (LLM unavailable)' if fallback else 'LLM'}\n\n"
        f"Transaction: {transaction_id}\n"
        f"Risk score: {score:.4f} (alert threshold: {float(item['threshold']):.4f})\n"
        f"Category: {item.get('category', 'unknown')}\n"
        f"Amount: {item.get('amount', 'unknown')}\n\n"
        f"Probable cause: {investigation.get('probable_cause', 'undetermined')}\n"
        f"Explanation: {investigation.get('explanation', 'No explanation available.')}\n"
        f"Recommended action: {investigation.get('recommendation', 'Manual review.')}\n\n"
        "A risk alert is not proof of fraud; please review it in the dashboard."
    )
    try:
        boto3.client("sns").publish(TopicArn=topic_arn, Subject=subject[:100], Message=message)
    except Exception:
        table.update_item(
            Key={"transaction_id": transaction_id},
            UpdateExpression="SET email_notification_status = :requested",
            ConditionExpression="email_notification_status = :sending",
            ExpressionAttributeValues={":requested": "requested", ":sending": "sending"},
        )
        raise
    table.update_item(
        Key={"transaction_id": transaction_id},
        UpdateExpression="SET email_notification_status = :sent",
        ConditionExpression="email_notification_status = :sending",
        ExpressionAttributeValues={":sent": "sent", ":sending": "sending"},
    )


def handler(event, context):
    table = _clients()
    failures = []
    records = event.get("Records", [])
    for index, record in enumerate(records):
        try:
            body = json.loads(record["body"])
            transaction_id = body.get("transaction_id")
            if not isinstance(transaction_id, str) or not transaction_id:
                raise ValueError("transaction_id is required")
            # Ignore legacy queue entries; only explicitly dispatched new alerts
            # or dashboard requests can start an investigation or send email.
            if body.get("notify_email") is not True:
                continue
            _investigate(table, transaction_id)
            _email_investigation_result(table, transaction_id)
        except Exception as error:
            LOGGER.error("Investigation message failed (%s)", type(error).__name__)
            failures.extend(
                {"itemIdentifier": failed.get("messageId", "")}
                for failed in records[index:]
            )
            break
    return {"batchItemFailures": failures}
