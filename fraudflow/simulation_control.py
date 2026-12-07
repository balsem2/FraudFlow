"""Control the EC2 demo producer through AWS Systems Manager."""

from __future__ import annotations

import time
import os
from uuid import uuid4

import boto3
from botocore.exceptions import ClientError


TARGET = [{"Key": "tag:Name", "Values": ["fraudflow-producer"]}]
DOCUMENT = "AWS-RunShellScript"


def _run(commands: list[str]) -> str:
    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "eu-north-1"
    client = boto3.client("ssm", region_name=region)
    response = client.send_command(
        Targets=TARGET,
        DocumentName=DOCUMENT,
        Parameters={"commands": commands},
        TimeoutSeconds=30,
        Comment="FraudFlow dashboard simulation control",
    )
    command_id = response["Command"]["CommandId"]
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        invocations = client.list_command_invocations(
            CommandId=command_id, Details=True
        ).get("CommandInvocations", [])
        if not invocations:
            time.sleep(0.5)
            continue
        invocation = invocations[0]
        status = invocation["Status"]
        if status == "Success":
            result = client.get_command_invocation(
                CommandId=command_id, InstanceId=invocation["InstanceId"]
            )
            return result.get("StandardOutputContent", "").strip()
        if status in {"Failed", "Cancelled", "TimedOut", "Cancelling"}:
            result = client.get_command_invocation(
                CommandId=command_id, InstanceId=invocation["InstanceId"]
            )
            detail = result.get("StandardErrorContent", "").strip()
            raise RuntimeError(f"SSM command {status}: {detail[:500]}")
        time.sleep(0.5)
    raise TimeoutError("Timed out waiting for the EC2 producer command")


def control_simulation(action: str) -> str:
    """Start one bounded pass, stop the producer, or return its systemd status."""
    if action == "status":
        script = "\n".join(
            [
                "if sudo systemctl is-active --quiet fraudflow-producer; then",
                '  echo "active"',
                "  sudo sed -n 's/^FRAUDFLOW_RUN_ID=//p' /etc/fraudflow-producer.env",
                "else",
                '  echo "inactive"',
                "  sudo sed -n 's/^FRAUDFLOW_RUN_ID=//p' /etc/fraudflow-producer.env",
                "fi",
            ]
        )
        return _run([script])

    if action == "stop":
        return _run(["sudo systemctl stop fraudflow-producer", "echo stopped"])

    if action != "start":
        raise ValueError("Unsupported simulation action")

    run_id = f"dashboard-{uuid4().hex[:12]}"
    script = "\n".join(
        [
            "set -eu",
            "if sudo systemctl is-active --quiet fraudflow-producer; then",
            "  sudo sed -n 's/^FRAUDFLOW_RUN_ID=//p' /etc/fraudflow-producer.env",
            "  exit 0",
            "fi",
            f"if sudo test -f /var/lib/fraudflow/checkpoint.json; then sudo mv /var/lib/fraudflow/checkpoint.json /var/lib/fraudflow/checkpoint.json.{run_id}.previous; fi",
            f"sudo sed -i 's/^FRAUDFLOW_RUN_ID=.*/FRAUDFLOW_RUN_ID={run_id}/; s/^FRAUDFLOW_LIMIT=.*/FRAUDFLOW_LIMIT=1000/; s/^FRAUDFLOW_REPEAT=.*/FRAUDFLOW_REPEAT=0/' /etc/fraudflow-producer.env",
            "sudo systemctl reset-failed fraudflow-producer || true",
            "sudo systemctl start fraudflow-producer",
            'echo "Simulation démarrée (maximum 1 000 transactions, sans répétition)."',
        ]
    )
    return _run([script]).splitlines()[-1]
