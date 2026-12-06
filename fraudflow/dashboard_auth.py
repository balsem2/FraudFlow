import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit

import streamlit as st


_AUTH_ENVIRONMENT = {
    'redirect_uri': 'FRAUDFLOW_AUTH_REDIRECT_URI',
    'cookie_secret': 'FRAUDFLOW_AUTH_COOKIE_SECRET',
    'client_id': 'FRAUDFLOW_COGNITO_CLIENT_ID',
    'client_secret': 'FRAUDFLOW_COGNITO_CLIENT_SECRET',
    'server_metadata_url': 'FRAUDFLOW_COGNITO_METADATA_URL',
}


def dashboard_auth_enabled(environment=None):
    source = os.environ if environment is None else environment
    return source.get('FRAUDFLOW_AUTH_ENABLED', '').lower() == 'true'


def build_auth_secrets(environment):
    missing = [
        variable for variable in _AUTH_ENVIRONMENT.values()
        if not environment.get(variable, '').strip()
    ]
    if missing:
        raise ValueError(
            'Missing dashboard authentication settings: ' + ', '.join(missing)
        )

    redirect_uri = environment[_AUTH_ENVIRONMENT['redirect_uri']]
    redirect = urlsplit(redirect_uri)
    if (
        redirect.scheme != 'https'
        or not redirect.netloc
        or redirect.path != '/oauth2callback'
        or redirect.query
        or redirect.fragment
    ):
        raise ValueError(
            'FRAUDFLOW_AUTH_REDIRECT_URI must be an HTTPS URL ending in /oauth2callback.'
        )

    metadata_url = environment[_AUTH_ENVIRONMENT['server_metadata_url']]
    if urlsplit(metadata_url).scheme != 'https':
        raise ValueError('FRAUDFLOW_COGNITO_METADATA_URL must use HTTPS.')

    return '[auth]\n' + ''.join(
        f'{key} = {json.dumps(environment[variable])}\n'
        for key, variable in _AUTH_ENVIRONMENT.items()
    )


def write_auth_secrets(environment=None, home=None):
    source = os.environ if environment is None else environment
    if not dashboard_auth_enabled(source):
        return

    contents = build_auth_secrets(source)
    secrets_directory = (Path.home() if home is None else Path(home)) / '.streamlit'
    secrets_directory.mkdir(parents=True, exist_ok=True)

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w',
            encoding='utf-8',
            dir=secrets_directory,
            prefix='.secrets-',
            suffix='.toml',
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(contents)
        os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, secrets_directory / 'secrets.toml')
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def require_dashboard_login():
    if not dashboard_auth_enabled():
        return
    if st.user.get('is_logged_in', False):
        return

    st.title('FraudFlow', icon=':material/security:')
    st.caption('Détection et investigation des transactions suspectes')
    with st.container(border=True):
        st.subheader('Espace sécurisé', icon=':material/lock:')
        st.write('Connectez-vous pour accéder au tableau de bord et aux investigations.')
        st.info('Accès réservé aux utilisateurs invités par un administrateur.')
    if st.button(
        'Se connecter avec AWS Cognito',
        type='primary',
        icon=':material/login:',
        width='stretch',
    ):
        st.login()
    st.stop()
