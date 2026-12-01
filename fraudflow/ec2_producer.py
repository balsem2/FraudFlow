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


def save(path, state):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    with temp.open('w', encoding='utf-8') as output:
        json.dump(state, output)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temp, path)


def run(data, checkpoint, queue_url, run_id, client, limit=100, interval=1, min_step=144):
    if limit < 1 or interval < 0 or not run_id:
        raise ValueError('Positive limit, nonnegative interval and run_id required')
    digest = hashlib.sha256()
    with open(data, 'rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    identity = dict(dataset=digest.hexdigest(), run_id=run_id, queue_url=queue_url, min_step=min_step)
    state = json.loads(Path(checkpoint).read_text()) if Path(checkpoint).exists() else dict(
        identity=identity, next_row=0, sent=0, pending=None)
    if state['identity'] != identity:
        raise ValueError('Checkpoint belongs to another dataset, run, filter or queue')
    with open(data, newline='', encoding='utf-8-sig') as source:
        for row_index, row in enumerate(csv.DictReader(source)):
            if row_index < state['next_row']:
                continue
            if state['sent'] >= limit:
                break
            step = int(row['step'])
            if step < min_step:
                continue
            if state['pending'] is None:
                tx = {key: row[key] for key in FEATURES}
                for key in CATEGORICAL:
                    tx[key] = str(tx[key]).strip().strip("'\"")
                tx.update(step=step, amount=float(row['amount']),
                    transaction_id=f"{run_id}:{identity['dataset'][:16]}:{row_index}",
                    timestamp=datetime.now(timezone.utc).isoformat(), schema_version=1)
                state['pending'] = tx
                save(checkpoint, state)
            # SQS Standard is at-least-once. A crash after send can repeat this
            # SAME ID/payload; detection's conditional DynamoDB write deduplicates.
            client.send_message(QueueUrl=queue_url, MessageBody=json.dumps(state['pending'], allow_nan=False))
            state.update(next_row=row_index + 1, sent=state['sent'] + 1, pending=None)
            save(checkpoint, state)
            print(json.dumps(dict(sent=state['sent'], next_row=state['next_row'])), flush=True)
            if interval:
                time.sleep(interval)
    print(json.dumps(dict(status='completed', sent=state['sent'], limit=limit)), flush=True)
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', default='/opt/fraudflow/data/banksim.csv')
    parser.add_argument('--checkpoint', default='/var/lib/fraudflow/checkpoint.json')
    parser.add_argument('--run-id', default=os.getenv('FRAUDFLOW_RUN_ID', 'ec2-demo-001'))
    parser.add_argument('--queue-url', default=os.getenv('FRAUDFLOW_TRANSACTION_QUEUE_URL'))
    parser.add_argument('--region', default=os.getenv('AWS_REGION', 'eu-north-1'))
    parser.add_argument('--limit', type=int, default=int(os.getenv('FRAUDFLOW_LIMIT', '100')))
    parser.add_argument('--interval', type=float, default=float(os.getenv('FRAUDFLOW_INTERVAL', '1')))
    args = parser.parse_args()
    if not args.queue_url:
        parser.error('Queue URL required')
    import boto3
    run(args.data, args.checkpoint, args.queue_url, args.run_id,
        boto3.client('sqs', region_name=args.region), args.limit, args.interval)


if __name__ == '__main__':
    main()
