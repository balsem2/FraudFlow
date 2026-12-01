"""Explicit single-alert test of a real tool-calling provider; no DB writes."""
import argparse
import json
import os

from fraudflow.dashboard_service import LocalScorer
from fraudflow.investigation import FraudInvestigationAgent, configured_llm
from fraudflow.synthetic_investigation import read_event


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=int, default=66)
    parser.add_argument('--data', default='data/investigation_synthetic.jsonl')
    parser.add_argument('--model', default='artifacts/model.joblib')
    args = parser.parse_args()
    if os.getenv('FRAUDFLOW_LLM_MODE') not in ('groq', 'bedrock_agent'):
        parser.exit(1, 'Choisir FRAUDFLOW_LLM_MODE=groq ou bedrock_agent. Aucun appel effectue.\n')
    try:
        llm = configured_llm()
    except ValueError as error:
        parser.exit(1, str(error) + '\n')
    event = read_event(args.data, args.index)
    result = LocalScorer(args.model, FraudInvestigationAgent(llm)).score(event['transaction'], event['context'])
    print(json.dumps({k: result[k] for k in ('risk_score', 'threshold', 'alert', 'investigation') if k in result}, indent=2))
    if result.get('investigation', {}).get('status') != 'completed':
        parser.exit(1, 'Agent non valide : absence d\'alerte ou investigation incomplete.\n')


if __name__ == '__main__':
    main()
