"""Control the EC2 demo producer through AWS Systems Manager."""

from __future__ import annotations

import os
import shlex
import time
from uuid import uuid4

import boto3


TARGET = [{"Key": "tag:Name", "Values": ["fraudflow-producer"]}]
DOCUMENT = "AWS-RunShellScript"
DEFAULT_SCENARIO_S3_URI = (
    "s3://fraudflow-model-042916801339-eu-north-1/"
    "investigation/synthetic-scenarios.jsonl"
)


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
    scenario_uri = (
        os.getenv("FRAUDFLOW_SCENARIO_S3_URI", "").strip()
        or DEFAULT_SCENARIO_S3_URI
    )
    scenario_path = "/opt/fraudflow/data/investigation_synthetic.jsonl"
    checkpoint_path = (
        "/var/lib/fraudflow/scenario-checkpoint.json"
        if scenario_uri
        else "/var/lib/fraudflow/checkpoint.json"
    )
    commands = [
        "set -eu",
        "if sudo systemctl is-active --quiet fraudflow-producer; then",
        "  sudo sed -n 's/^FRAUDFLOW_RUN_ID=//p' /etc/fraudflow-producer.env",
        "  exit 0",
        "fi",
    ]
    if scenario_uri:
        commands.extend(
            [
                f"sudo aws s3 cp {shlex.quote(scenario_uri)} {shlex.quote(scenario_path)} --region {shlex.quote(os.getenv('AWS_REGION') or os.getenv('AWS_DEFAULT_REGION') or 'eu-north-1')}",
                "sudo chown fraudflow:fraudflow /opt/fraudflow/data/investigation_synthetic.jsonl",
                "sudo sed -i '/^FRAUDFLOW_SCENARIO_DATA=/d; /^FRAUDFLOW_CHECKPOINT=/d' /etc/fraudflow-producer.env",
                "echo 'FRAUDFLOW_SCENARIO_DATA=/opt/fraudflow/data/investigation_synthetic.jsonl' | sudo tee -a /etc/fraudflow-producer.env >/dev/null",
                "echo 'FRAUDFLOW_CHECKPOINT=/var/lib/fraudflow/scenario-checkpoint.json' | sudo tee -a /etc/fraudflow-producer.env >/dev/null",
            ]
        )
    else:
        commands.append(
            "sudo sed -i '/^FRAUDFLOW_SCENARIO_DATA=/d; /^FRAUDFLOW_CHECKPOINT=/d' /etc/fraudflow-producer.env"
        )
    commands.extend(
        [
            f"if sudo test -f {shlex.quote(checkpoint_path)}; then sudo mv {shlex.quote(checkpoint_path)} {shlex.quote(checkpoint_path + '.' + run_id + '.previous')}; fi",
            f"sudo sed -i 's/^FRAUDFLOW_RUN_ID=.*/FRAUDFLOW_RUN_ID={run_id}/; s/^FRAUDFLOW_LIMIT=.*/FRAUDFLOW_LIMIT=1000/; s/^FRAUDFLOW_REPEAT=.*/FRAUDFLOW_REPEAT=0/' /etc/fraudflow-producer.env",
            "sudo systemctl reset-failed fraudflow-producer || true",
            "sudo systemctl start fraudflow-producer",
            'echo "Simulation started (maximum 1000 transactions, no repeats)."',
        ]
    )
    return _run(["\n".join(commands)]).splitlines()[-1]
