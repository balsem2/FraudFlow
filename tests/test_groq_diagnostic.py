import json
import unittest
from fraudflow.diagnose_groq import safe_error


class GroqDiagnosticTests(unittest.TestCase):
    def test_secret_redaction_and_omitted_generation(self):
        raw = json.dumps({'error': {'message': 'key private-key gsk_example Bearer abc',
            'code': 'invalid_request', 'failed_generation': 'sensitive text'}})
        result = json.dumps(safe_error(raw, 'private-key'))
        for forbidden in ('private-key', 'gsk_example', 'abc', 'sensitive text'):
            self.assertNotIn(forbidden, result)
        self.assertIn('invalid_request', result)

    def test_non_json_body_is_cleaned_and_secret_redacted(self):
        result = str(safe_error(b'<html>Bad Request gsk_example 192.0.2.1 private-key</html>', 'private-key'))
        self.assertIn('Bad Request', result)
        for value in ('<html>', 'gsk_example', '192.0.2.1', 'private-key'):
            self.assertNotIn(value, result)
