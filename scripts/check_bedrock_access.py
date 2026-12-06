"""Small real Bedrock tool-call probe; no project data or infrastructure changes."""
import argparse
import json

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', default='fraudflow')
    parser.add_argument('--region', default='eu-north-1')
    parser.add_argument('--model', default='amazon.nova-lite-v1:0')
    args = parser.parse_args()
    client = boto3.Session(profile_name=args.profile).client('bedrock-runtime',
        region_name=args.region, config=Config(connect_timeout=5, read_timeout=20,
                                              retries={'total_max_attempts': 1}))
    messages = [{'role': 'user', 'content': [{'text':
        'Call the ping tool exactly once to check service availability.'}]}]
    tool_config = {'tools': [{'toolSpec': {'name': 'ping',
        'description': 'Return service availability.',
        'inputSchema': {'json': {'type': 'object', 'properties': {}, 'required': []}}}}]}
    try:
        response = client.converse(modelId=args.model, messages=messages,
            toolConfig=tool_config, inferenceConfig={'maxTokens': 128, 'temperature': 0})
        calls = [b['toolUse'] for b in response['output']['message']['content'] if 'toolUse' in b]
        if len(calls) != 1 or calls[0]['name'] != 'ping' or calls[0]['input'] != {}:
            print(json.dumps({'success': False, 'stage': 'tool_request'}))
            return 1
        messages.append(response['output']['message'])
        messages.append({'role': 'user', 'content': [{'toolResult': {
            'toolUseId': calls[0]['toolUseId'], 'content': [{'json': {'available': True}}]}}]})
        response = client.converse(modelId=args.model, messages=messages,
            toolConfig=tool_config, inferenceConfig={'maxTokens': 128, 'temperature': 0})
        success = response.get('stopReason') == 'end_turn'
        print(json.dumps({'success': success, 'model': args.model, 'region': args.region,
                          'stage': 'tool_result', 'stop_reason': response.get('stopReason')}))
        return 0 if success else 1
    except ClientError as error:
        print(json.dumps({'success': False, 'code': error.response['Error']['Code'],
                          'message': error.response['Error'].get('Message', '')[:400]}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
