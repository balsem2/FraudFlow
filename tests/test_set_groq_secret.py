import io
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from scripts.set_groq_secret import main


class SecretUploadTests(unittest.TestCase):
    def test_invalid_key_does_not_replace_aws_secret(self):
        error = HTTPError('https://api.groq.com', 401, 'unauthorized', {}, io.BytesIO())
        with patch('sys.argv', ['set_groq_secret', '--secret-id', 'test']), \
             patch('getpass.getpass', return_value='gsk_fake'), \
             patch('urllib.request.urlopen', side_effect=error), \
             patch('boto3.Session') as session, patch('sys.stderr', new_callable=io.StringIO) as output:
            self.assertEqual(main(), 1)
            session.assert_not_called()
            self.assertNotIn('gsk_fake', output.getvalue())

    def test_verified_key_is_uploaded_without_printing(self):
        session = MagicMock()
        with patch('sys.argv', ['set_groq_secret', '--secret-id', 'test']), \
             patch('getpass.getpass', return_value='gsk_fake'), \
             patch('urllib.request.urlopen'), patch('boto3.Session', return_value=session), \
             patch('sys.stdout', new_callable=io.StringIO) as output:
            self.assertEqual(main(), 0)
            self.assertNotIn('gsk_fake', output.getvalue())
        session.client.return_value.put_secret_value.assert_called_once_with(
            SecretId='test', SecretString='gsk_fake')
