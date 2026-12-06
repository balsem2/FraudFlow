import argparse
import secrets

import boto3


def store_dashboard_auth_secrets(
    cognito_client,
    secrets_client,
    user_pool_id,
    client_id,
    client_secret_arn,
    cookie_secret_arn,
):
    response = cognito_client.describe_user_pool_client(
        UserPoolId=user_pool_id,
        ClientId=client_id,
    )
    client_secret = response['UserPoolClient'].get('ClientSecret')
    if not client_secret:
        raise ValueError('The Cognito app client has no client secret.')

    secrets_client.put_secret_value(
        SecretId=client_secret_arn,
        SecretString=client_secret,
    )
    secrets_client.put_secret_value(
        SecretId=cookie_secret_arn,
        SecretString=secrets.token_urlsafe(48),
    )


def main():
    parser = argparse.ArgumentParser(
        description='Store Streamlit OIDC secrets without printing their values.'
    )
    parser.add_argument('--profile', default='fraudflow')
    parser.add_argument('--region', default='eu-north-1')
    parser.add_argument('--user-pool-id', required=True)
    parser.add_argument('--client-id', required=True)
    parser.add_argument('--client-secret-arn', required=True)
    parser.add_argument('--cookie-secret-arn', required=True)
    args = parser.parse_args()

    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    store_dashboard_auth_secrets(
        session.client('cognito-idp'),
        session.client('secretsmanager'),
        args.user_pool_id,
        args.client_id,
        args.client_secret_arn,
        args.cookie_secret_arn,
    )
    print('Cognito client and Streamlit cookie secrets stored in Secrets Manager.')


if __name__ == '__main__':
    main()
