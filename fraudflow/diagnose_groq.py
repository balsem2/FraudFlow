"""One minimal tool-calling probe; no transactions, database writes or raw headers."""
import json
import html
import argparse
import os
import re
import urllib.error
import urllib.request


def clean_text(value, api_key):
    text = html.unescape(str(value))
    if api_key:
        text = text.replace(api_key, '[REDACTED]')
    text = re.sub(r'gsk_[A-Za-z0-9_-]+', '[REDACTED]', text)
    text = re.sub(r'Bearer\s+\S+', 'Bearer [REDACTED]', text, flags=re.I)
    text = re.sub(r'<[^>]*>', ' ', text)
    text = re.sub(r'\b(?:\d{1,3}\.){3}\d{1,3}\b', '[IP]', text)
    return ' '.join(''.join(c for c in text if c.isprintable() or c.isspace()).split())[:1200]


def safe_error(raw, api_key):
    try:
        error = json.loads(raw).get('error', {})
    except (ValueError, AttributeError):
        text = raw.decode('utf-8', errors='replace') if isinstance(raw, bytes) else raw
        return {'format': 'non_json', 'message': clean_text(text, api_key)}
    if not isinstance(error, dict):
        return {'message': 'Unexpected error body omitted.'}
    result = {}
    for field in ('message', 'code', 'type', 'param'):
        value = error.get(field)
        if isinstance(value, (str, int)):
            result[field] = clean_text(value, api_key)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare-http', action='store_true',
                        help='Compare unauthenticated and authenticated model-list requests using requests.')
    args = parser.parse_args()
    key, model = os.getenv('GROQ_API_KEY'), os.getenv('FRAUDFLOW_GROQ_MODEL')
    if not key or not model:
        raise SystemExit('Configurer GROQ_API_KEY et FRAUDFLOW_GROQ_MODEL dans ce terminal.')
    print(json.dumps({'key_has_surrounding_whitespace': key != key.strip(),
                      'proxy_configured': bool(urllib.request.getproxies()),
                      'key_has_expected_prefix': key.startswith('gsk_'),
                      'key_is_ascii': key.isascii(),
                      'key_contains_whitespace': any(c.isspace() for c in key)}))
    if args.compare_http:
        import requests
        for authenticated in (False, True):
            headers = {'User-Agent': 'FraudFlow/1.0', 'Accept': 'application/json'}
            if authenticated:
                headers['Authorization'] = 'Bearer ' + key
            try:
                response = requests.get('https://api.groq.com/openai/v1/models',
                                        headers=headers, timeout=20)
                result = {'transport': 'requests', 'authenticated': authenticated,
                          'http_status': response.status_code,
                          'content_type': clean_text(response.headers.get('Content-Type', ''), key)}
                if response.status_code == 200:
                    try:
                        available = [entry['id'] for entry in response.json()['data']]
                        result.update(selected_model_listed=model in available, available_models=available[:30])
                    except (ValueError, KeyError, TypeError):
                        result['error'] = 'Unexpected model-list response'
                else:
                    result['error'] = safe_error(response.content[:16384], key)
                print(json.dumps(result, indent=2))
            except Exception as error:
                # Some HTTP libraries include invalid header values in error messages.
                print(json.dumps({'authenticated': authenticated, 'failure_type': type(error).__name__}))
        return
    # Read-only preflight distinguishes connectivity/authentication from generation.
    request = urllib.request.Request('https://api.groq.com/openai/v1/models',
        headers={'Authorization': 'Bearer '+key, 'User-Agent': 'FraudFlow/1.0',
                 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            models = json.loads(response.read(131072))
        available = [entry['id'] for entry in models['data']]
        print(json.dumps({'stage': 'models', 'http_status': 200,
                          'selected_model_listed': model in available,
                          'available_models': available[:30]}))
        if model not in available:
            raise SystemExit('Selected model absent. No generation call made.')
    except urllib.error.HTTPError as error:
        try:
            print(json.dumps({'stage': 'models', 'http_status': error.code,
                'content_type': clean_text(error.headers.get('Content-Type', ''), key),
                'error': safe_error(error.read(16384), key)}, indent=2))
        finally:
            error.close()
        raise SystemExit(1)
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
        raise SystemExit('Models preflight failed: network/TLS/timeout or unexpected response.')
    payload = dict(model=model, messages=[{'role': 'user', 'content': 'Call the ping tool once.'}],
        tools=[{'type': 'function', 'function': {'name': 'ping', 'description': 'Connectivity test.',
            'parameters': {'type': 'object', 'properties': {}, 'additionalProperties': False}}}],
        tool_choice='auto', temperature=0, max_completion_tokens=800)
    request = urllib.request.Request('https://api.groq.com/openai/v1/chat/completions',
        data=json.dumps(payload).encode(), headers={'Authorization': 'Bearer '+key,
            'Content-Type': 'application/json', 'User-Agent': 'FraudFlow/1.0',
            'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            body = json.loads(response.read(65536))
        choice = body['choices'][0]
        calls = choice['message'].get('tool_calls') or []
        print(json.dumps({'http_status': 200, 'tool_call_received': bool(calls),
                          'finish_reason': choice.get('finish_reason')}, indent=2))
        print('Minimal request accepted. This does not yet validate the full investigation.')
    except urllib.error.HTTPError as error:
        try:
            print(json.dumps({'stage': 'tool_call', 'http_status': error.code,
                'content_type': clean_text(error.headers.get('Content-Type', ''), key),
                'error': safe_error(error.read(16384), key)}, indent=2))
        finally:
            error.close()
        raise SystemExit(1)
    except (urllib.error.URLError, TimeoutError):
        raise SystemExit('Network/TLS/timeout failure; no credentials displayed.')


if __name__ == '__main__':
    main()
