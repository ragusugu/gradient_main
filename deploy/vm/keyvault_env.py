#!/usr/bin/python3
"""Fetch the PostgreSQL app URL for the Media API through the VM's managed identity.

Run by the service's ExecStartPre (installed as /usr/local/bin/gradient-main-keyvault-env).
It reads exactly one secret and writes one JSON-quoted line,
MEDIA_DATABASE_URL="...", with mode 0600, to the target file, which the unit loads as
an EnvironmentFile. It never prints the value.

Usage: gradient-main-keyvault-env [target]   (default /run/gradient-main/provider.env)

Environment:
  GRADIENT_KEY_VAULT  the Key Vault name (required; not a secret)
  GRADIENT_PG_SECRET  the secret holding the URL (default: gradient-postgres-app)
"""

import json
import os
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

TOKEN_URL = (
    "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01"
    "&resource=https%3A%2F%2Fvault.azure.net"
)


def main() -> None:
    vault = os.environ["GRADIENT_KEY_VAULT"]
    secret = os.environ.get("GRADIENT_PG_SECRET", "gradient-postgres-app")
    target = Path(
        sys.argv[1] if len(sys.argv) > 1 else "/run/gradient-main/provider.env"
    )
    with urllib.request.urlopen(
        urllib.request.Request(TOKEN_URL, headers={"Metadata": "true"}), timeout=10
    ) as response:
        token = json.load(response)["access_token"]
    request = urllib.request.Request(
        f"https://{vault}.vault.azure.net/secrets/{urllib.parse.quote(secret)}"
        "?api-version=7.4",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        value = json.load(response)["value"]
    if any(c in value for c in "\r\n\x00"):
        raise ValueError("Multiline secrets need a separate encoding contract")
    with tempfile.NamedTemporaryFile(
        "w", dir=target.parent, prefix=".provider-", delete=False
    ) as stream:
        staging = Path(stream.name)
        stream.write(f"MEDIA_DATABASE_URL={json.dumps(value)}\n")
    staging.chmod(0o600)
    staging.replace(target)


if __name__ == "__main__":
    main()
