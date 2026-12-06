from pathlib import Path
import tempfile
import tomllib
import unittest

from fraudflow.dashboard_auth import (
    build_auth_secrets,
    dashboard_auth_enabled,
    write_auth_secrets,
)
from scripts.configure_dashboard_auth import store_dashboard_auth_secrets


class DashboardAuthTests(unittest.TestCase):
    def setUp(self):
        self.environment = {
            'FRAUDFLOW_AUTH_ENABLED': 'true',
            'FRAUDFLOW_AUTH_REDIRECT_URI': 'https://d123.cloudfront.net/oauth2callback',
            'FRAUDFLOW_AUTH_COOKIE_SECRET': 'cookie-"secret"',
            'FRAUDFLOW_COGNITO_CLIENT_ID': 'client-id',
            'FRAUDFLOW_COGNITO_CLIENT_SECRET': 'client-secret',
            'FRAUDFLOW_COGNITO_METADATA_URL':
                'https://cognito-idp.eu-north-1.amazonaws.com/pool-id/.well-known/openid-configuration',
        }

    def test_authentication_is_opt_in(self):
        self.assertFalse(dashboard_auth_enabled({}))
        self.assertFalse(dashboard_auth_enabled({'FRAUDFLOW_AUTH_ENABLED': 'false'}))
        self.assertTrue(dashboard_auth_enabled({'FRAUDFLOW_AUTH_ENABLED': 'TRUE'}))

    def test_auth_secrets_are_written_as_valid_toml(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            home = Path(temporary_directory)
            write_auth_secrets(self.environment, home)
            secrets_path = home / '.streamlit' / 'secrets.toml'
            with secrets_path.open('rb') as secrets_file:
                secrets = tomllib.load(secrets_file)

        self.assertEqual(secrets['auth']['client_id'], 'client-id')
        self.assertEqual(secrets['auth']['client_secret'], 'client-secret')
        self.assertEqual(secrets['auth']['cookie_secret'], 'cookie-"secret"')
        self.assertEqual(
            secrets['auth']['redirect_uri'],
            'https://d123.cloudfront.net/oauth2callback',
        )

    def test_disabled_auth_does_not_create_secrets(self):
        environment = dict(self.environment, FRAUDFLOW_AUTH_ENABLED='false')
        with tempfile.TemporaryDirectory() as temporary_directory:
            home = Path(temporary_directory)
            write_auth_secrets(environment, home)
            self.assertFalse((home / '.streamlit').exists())

    def test_auth_requires_https_callback_and_complete_secrets(self):
        environment = dict(
            self.environment,
            FRAUDFLOW_AUTH_REDIRECT_URI='http://13.53.170.151:8501/oauth2callback',
        )
        with self.assertRaisesRegex(ValueError, 'HTTPS URL'):
            build_auth_secrets(environment)

        del environment['FRAUDFLOW_COGNITO_CLIENT_SECRET']
        with self.assertRaisesRegex(ValueError, 'FRAUDFLOW_COGNITO_CLIENT_SECRET'):
            build_auth_secrets(environment)

    def test_cognito_client_and_cookie_secrets_are_stored_without_printing(self):
        class CognitoClient:
            def describe_user_pool_client(self, **kwargs):
                self.request = kwargs
                return {'UserPoolClient': {'ClientSecret': 'oidc-secret'}}

        class SecretsClient:
            def __init__(self):
                self.values = []

            def put_secret_value(self, **kwargs):
                self.values.append(kwargs)

        cognito = CognitoClient()
        secrets_client = SecretsClient()
        store_dashboard_auth_secrets(
            cognito,
            secrets_client,
            'pool-id',
            'client-id',
            'client-secret-arn',
            'cookie-secret-arn',
        )

        self.assertEqual(
            cognito.request,
            {'UserPoolId': 'pool-id', 'ClientId': 'client-id'},
        )
        self.assertEqual(secrets_client.values[0], {
            'SecretId': 'client-secret-arn',
            'SecretString': 'oidc-secret',
        })
        self.assertEqual(secrets_client.values[1]['SecretId'], 'cookie-secret-arn')
        self.assertGreaterEqual(len(secrets_client.values[1]['SecretString']), 64)


if __name__ == '__main__':
    unittest.main()
