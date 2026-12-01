"""Populate an existing Secrets Manager container without shell/history secrets."""
import argparse
import getpass
import sys
import urllib.request
import urllib.error

import boto3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--secret-id", required=True)
    parser.add_argument("--region", default="eu-north-1")
    parser.add_argument("--profile")
    args = parser.parse_args()
    key = getpass.getpass("Nouvelle cle Groq (saisie masquee): ").strip()
    if not key.startswith("gsk_") or not key.isascii() or any(c.isspace() for c in key):
        print("Format de cle invalide.", file=sys.stderr)
        return 1
    try:
        request = urllib.request.Request("https://api.groq.com/openai/v1/models", headers={
            "Authorization": "Bearer " + key, "Accept": "application/json",
            "User-Agent": "FraudFlow/1.0",
        })
        with urllib.request.urlopen(request, timeout=12):
            pass
    except urllib.error.HTTPError as error:
        print(f"Groq refuse la verification (HTTP {error.code}). Secret non modifie.", file=sys.stderr)
        error.close()
        return 1
    except Exception as error:
        print(f"Verification Groq impossible ({type(error).__name__}). Secret non modifie.", file=sys.stderr)
        return 1
    try:
        session = boto3.Session(profile_name=args.profile, region_name=args.region)
        session.client("secretsmanager").put_secret_value(
            SecretId=args.secret_id, SecretString=key
        )
    except Exception as error:
        # Do not print request parameters or exception bodies containing secrets.
        print(f"Enregistrement impossible ({type(error).__name__}).", file=sys.stderr)
        return 1
    print("Cle enregistree dans Secrets Manager. Aucune cle ecrite dans Terraform.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
