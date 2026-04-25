"""
Generate a new Stellar keypair and fund it on testnet via Friendbot.

The secret key is printed once to stdout AND written to ``keys/<public>.secret``
(chmod 600). It is never written to the shared transaction log.

Usage:
    python generate_testnet_keys.py
"""

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from stellar_sdk import Keypair

LOG_FILE = Path(__file__).parent / "transactions.testnet.log"
KEYS_DIR = Path(__file__).parent / "keys"
FRIENDBOT_URL = "https://friendbot.stellar.org"


def fund_via_friendbot(public_key: str) -> tuple[bool, str]:
    """Return (success, info). info is the funding tx hash on success, else an error message."""
    url = f"{FRIENDBOT_URL}?addr={public_key}"
    req = urllib.request.Request(url, headers={"User-Agent": "stellar-xlm-script/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            if response.status != 200:
                return False, f"http_{response.status}"
            body = json.loads(response.read().decode("utf-8"))
            return True, body.get("hash", "")
    except urllib.error.HTTPError as e:
        return False, f"http_{e.code}"
    except urllib.error.URLError as e:
        return False, f"url_error:{e.reason}"
    except (TimeoutError, json.JSONDecodeError) as e:
        return False, f"{type(e).__name__}:{e}"


def _log_keygen(public_key: str, funded: bool, info: str) -> None:
    timestamp = datetime.now(timezone.utc).isoformat()
    status = f"funded tx={info}" if funded else f"fund_failed reason={info}"
    line = (
        f"{timestamp} | testnet | action=keygen | public={public_key} | {status}\n"
    )
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line)


def _save_secret(public_key: str, secret_key: str) -> Path:
    KEYS_DIR.mkdir(exist_ok=True)
    path = KEYS_DIR / f"{public_key}.secret"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(secret_key + "\n")
    return path


def main():
    keypair = Keypair.random()
    public_key = keypair.public_key
    secret_key = keypair.secret

    secret_path = _save_secret(public_key, secret_key)

    print("Generated Stellar keypair:")
    print(f"  Public key : {public_key}")
    print(f"  Secret key : {secret_key}")
    print(f"  Saved to   : {secret_path} (chmod 600)")
    print()
    print("Funding via Friendbot (testnet only)...")

    funded, info = fund_via_friendbot(public_key)
    if funded:
        print("Account funded with 10,000 XLM on testnet.")
        if info:
            print(f"  Funding tx: {info}")
        print(f"  Explorer  : https://stellar.expert/explorer/testnet/account/{public_key}")
    else:
        print(f"Friendbot request failed ({info}) — try manually at {FRIENDBOT_URL}")

    _log_keygen(public_key, funded, info)

    print()
    print("To use this account with send_xlm.py:")
    print(f'  export STELLAR_SECRET_KEY="$(cat {secret_path})"')


if __name__ == "__main__":
    main()
