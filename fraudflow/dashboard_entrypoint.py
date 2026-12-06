import os
import sys

from fraudflow.dashboard_auth import write_auth_secrets


def main():
    write_auth_secrets()
    os.execv(
        sys.executable,
        [
            sys.executable,
            '-m',
            'streamlit',
            'run',
            'app.py',
            '--server.address',
            '0.0.0.0',
            '--server.headless',
            'true',
        ],
    )


if __name__ == '__main__':
    main()
