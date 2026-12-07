"""SQS-triggered, alert-only investigation with a configured remote LLM."""
from datetime import datetime, timezone
from decimal import Decimal
import json
import logging
import math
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
                "timestamp_source": "simulated_intraday",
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
    cause = investigation.get("probable_cause")
    if not cause or "indétermin" in str(cause).casefold() or "indetermine" in str(cause).casefold():
        cause = "Score au-dessus du seuil ; aucun facteur causal confirmé"
    indicators = investigation.get("indicators") or {}
    findings = []

    def numeric(field):
        try:
            value = float(indicators.get(field))
            return value if math.isfinite(value) else None
        except (TypeError, ValueError):
            return None

    ratio = numeric("amount_ratio")
    if ratio is not None and ratio >= 3:
        findings.append(f"montant {ratio:.1f}x la moyenne antérieure")
    for field, label in (
        ("new_merchant", "nouveau commerçant"),
        ("new_category", "nouvelle catégorie"),
        ("unknown_device", "appareil inhabituel"),
        ("unknown_ip", "adresse IP inhabituelle"),
        ("geographic_anomaly", "localisation inhabituelle"),
    ):
        if indicators.get(field) is True:
            findings.append(label)
    velocity = numeric("transactions_last_hour")
    if velocity is not None and velocity >= 5:
        findings.append(f"{int(velocity)} transactions en une heure")
    if not findings:
        findings.append("aucun facteur causal supplémentaire confirmé par les données reçues")
    short_findings = "; ".join(findings[:3])
    if len(findings) > 3:
        short_findings += f"; +{len(findings) - 3} autre(s) indice(s)"

    subject = f"FraudFlow : alerte de risque (score {score:.3f})"
    message = (
        "Nouvelle alerte FraudFlow\n"
        f"Transaction : {transaction_id}\n"
        f"Score de fraude : {score:.4f} (seuil : {float(item['threshold']):.4f})\n"
        f"Motif : {cause}\n"
        f"Indices : {short_findings}.\n"
        f"Action conseillée : {investigation.get('recommendation', 'Examen manuel.')}\n\n"
        "Le score signale un risque ; il ne confirme pas à lui seul une fraude. Consulte le dashboard pour l’analyse détaillée."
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
