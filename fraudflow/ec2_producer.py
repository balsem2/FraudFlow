"""Small, restartable BankSim CSV producer. No model or LLM on EC2."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time

from fraudflow.contract import FEATURES, CATEGORICAL
from fraudflow.scenario_context import validate_investigation_indicators


def save(path, state):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    with temp.open('w', encoding='utf-8') as output:
        json.dump(state, output)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temp, path)


def load_scenarios(path, dataset_digest):
    """Load sanitized synthetic indicators keyed to their original BankSim row."""
    scenarios = {}
    with Path(path).open(encoding='utf-8') as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            payload = json.loads(line)
            expected = {
                'scenario_version', 'synthetic_scenario', 'transaction_id',
                'transaction', 'investigation_indicators',
            }
            transaction_id = payload.get('transaction_id') if isinstance(payload, dict) else None
            prefix = f'banksim-{dataset_digest}-'
            if (not isinstance(payload, dict) or set(payload) != expected
                    or payload.get('scenario_version') != 1
                    or payload.get('synthetic_scenario') is not True
                    or not isinstance(payload.get('transaction'), dict)
                    or transaction_id != payload['transaction'].get('transaction_id')
                    or not isinstance(transaction_id, str)
                    or not transaction_id.startswith(prefix)):
                raise ValueError(f'invalid or mismatched synthetic scenario on line {line_number}')
            try:
                row_index = int(transaction_id[len(prefix):])
            except ValueError as error:
                raise ValueError(f'invalid BankSim row in scenario line {line_number}') from error
            if row_index < 0 or row_index in scenarios:
                raise ValueError(f'duplicate or invalid BankSim row in scenario line {line_number}')
            scenarios[row_index] = validate_investigation_indicators(
                payload['investigation_indicators']
            )
    if not scenarios:
        raise ValueError('synthetic scenario dataset contains no scenarios')
    return scenarios


def run(data, checkpoint, queue_url, run_id, client, limit=100, interval=1, min_step=144,
        repeat=False, scenario_data=None):
    if limit < 0 or interval < 0 or not run_id:
        raise ValueError('Nonnegative limit and interval and run_id required')
    digest = hashlib.sha256()
    with open(data, 'rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    identity = dict(dataset=digest.hexdigest(), run_id=run_id, queue_url=queue_url, min_step=min_step)
    scenarios = load_scenarios(scenario_data, identity['dataset']) if scenario_data else None
    scenario_digest = None
    if scenario_data:
        scenario_hash = hashlib.sha256()
        with open(scenario_data, 'rb') as source:
            for block in iter(lambda: source.read(1024 * 1024), b''):
                scenario_hash.update(block)
        scenario_digest = scenario_hash.hexdigest()
        identity['scenario_dataset'] = scenario_digest
    state = json.loads(Path(checkpoint).read_text()) if Path(checkpoint).exists() else dict(
        identity=identity, next_row=0, sent=0, pending=None, cycle=0)
    if state['identity'] != identity:
        raise ValueError('Checkpoint belongs to another dataset, run, filter or queue')
    state.setdefault('cycle', 0)
    while True:
        has_eligible_rows = False
        limit_reached = False
        with open(data, newline='', encoding='utf-8-sig') as source:
            for row_index, row in enumerate(csv.DictReader(source)):
                step = int(row['step'])
                if step < min_step:
                    continue
                if scenarios is not None and row_index not in scenarios:
                    continue
                has_eligible_rows = True
                if row_index < state['next_row']:
                    continue
                if limit and state['sent'] >= limit:
                    limit_reached = True
                    break
                if state['pending'] is None:
                    tx = {key: row[key] for key in FEATURES}
                    for key in CATEGORICAL:
                        tx[key] = str(tx[key]).strip().strip("'\"")
                    tx.update(step=step, amount=float(row['amount']),
                        transaction_id=f"{run_id}:{identity['dataset'][:16]}:{row_index}",
                        timestamp=datetime.now(timezone.utc).isoformat(), schema_version=1)
                    if scenarios is None:
                        state['pending'] = tx
                    else:
                        state['pending'] = {
                            'scenario_version': 1,
                            'synthetic_scenario': True,
                            'transaction_id': tx['transaction_id'],
                            'transaction': tx,
                            'investigation_indicators': scenarios[row_index],
                        }
                    save(checkpoint, state)
                # SQS Standard is at-least-once. A crash after send can repeat this
                # SAME ID/payload; detection's conditional DynamoDB write deduplicates.
                client.send_message(QueueUrl=queue_url, MessageBody=json.dumps(state['pending'], allow_nan=False))
                state.update(next_row=row_index + 1, sent=state['sent'] + 1, pending=None)
                save(checkpoint, state)
                print(json.dumps(dict(sent=state['sent'], next_row=state['next_row'],
                                      cycle=state['cycle'])), flush=True)
                if interval:
                    time.sleep(interval)
                if limit and state['sent'] >= limit:
                    limit_reached = True
                    break
        if limit_reached or not repeat or not has_eligible_rows:
            break
        state.update(cycle=state['cycle'] + 1, next_row=0)
        save(checkpoint, state)
    print(json.dumps(dict(status='completed', sent=state['sent'], limit=limit,
                          cycle=state['cycle'], repeat=repeat)), flush=True)
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', default='/opt/fraudflow/data/banksim.csv')
    parser.add_argument('--checkpoint', default=os.getenv(
        'FRAUDFLOW_CHECKPOINT', '/var/lib/fraudflow/checkpoint.json'))
    parser.add_argument('--run-id', default=os.getenv('FRAUDFLOW_RUN_ID', 'ec2-demo-001'))
    parser.add_argument('--queue-url', default=os.getenv('FRAUDFLOW_TRANSACTION_QUEUE_URL'))
    parser.add_argument('--region', default=os.getenv('AWS_REGION', 'eu-north-1'))
    parser.add_argument('--limit', type=int, default=int(os.getenv('FRAUDFLOW_LIMIT', '100')),
                        help='Maximum total messages; 0 means no cap')
    parser.add_argument('--interval', type=float, default=float(os.getenv('FRAUDFLOW_INTERVAL', '1')))
    parser.add_argument('--repeat', action='store_true',
                        default=os.getenv('FRAUDFLOW_REPEAT', '0') == '1')
    parser.add_argument('--scenario-data', default=os.getenv('FRAUDFLOW_SCENARIO_DATA') or None,
                        help='Optional sanitized scenario JSONL; sends this synthetic demo subset only')
    args = parser.parse_args()
    if not args.queue_url:
        parser.error('Queue URL required')
    import boto3
    run(args.data, args.checkpoint, args.queue_url, args.run_id,
        boto3.client('sqs', region_name=args.region), args.limit, args.interval,
        repeat=args.repeat, scenario_data=args.scenario_data)


if __name__ == '__main__':
    main()
