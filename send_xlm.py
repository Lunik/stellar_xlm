"""
Send XLM (Stellar Lumens) to another wallet.

Usage:
    export STELLAR_SECRET_KEY="S..."
    python send_xlm.py --destination G... --amount 10 [--memo "payment"] [--testnet] [--dry-run]
"""

import argparse
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from stellar_sdk import (
    Asset,
    Keypair,
    Network,
    Server,
    TransactionBuilder,
)
from stellar_sdk.exceptions import (
    BadRequestError,
    Ed25519SecretSeedInvalidError,
    NotFoundError,
)

TX_TIMEOUT_SECONDS = 180
MEMO_MAX_BYTES = 28
AMOUNT_MAX_DECIMALS = 7


def _log_path(testnet: bool) -> Path:
    name = "transactions.testnet.log" if testnet else "transactions.mainnet.log"
    return Path(__file__).parent / name


def _log_transaction(
    testnet: bool,
    source: str,
    destination: str,
    amount: str,
    memo: str,
    tx_hash: str,
) -> None:
    timestamp = datetime.now(timezone.utc).isoformat()
    network_label = "testnet" if testnet else "mainnet"
    line = (
        f"{timestamp} | {network_label} | from={source} | to={destination} "
        f"| amount={amount} XLM | memo={memo!r} | tx={tx_hash}\n"
    )
    with _log_path(testnet).open("a", encoding="utf-8") as f:
        f.write(line)


def _validate_amount(amount: str) -> None:
    try:
        value = Decimal(amount)
    except InvalidOperation:
        raise ValueError(f"Amount {amount!r} is not a valid number")
    if value <= 0:
        raise ValueError(f"Amount must be positive, got {amount}")
    exponent = value.as_tuple().exponent
    decimals = -exponent if isinstance(exponent, int) and exponent < 0 else 0
    if decimals > AMOUNT_MAX_DECIMALS:
        raise ValueError(
            f"Amount has {decimals} decimal places, Stellar supports at most {AMOUNT_MAX_DECIMALS}"
        )


def _validate_memo(memo: str) -> None:
    if not memo:
        return
    length = len(memo.encode("utf-8"))
    if length > MEMO_MAX_BYTES:
        raise ValueError(
            f"Memo is {length} bytes, Stellar text memos are limited to {MEMO_MAX_BYTES}"
        )


def _explain_bad_request(e: BadRequestError) -> str:
    extras = getattr(e, "extras", None) or {}
    result_codes = extras.get("result_codes") or {}
    tx_code = result_codes.get("transaction")
    op_codes = result_codes.get("operations") or []
    hints = {
        "tx_insufficient_balance": "source account does not have enough XLM to cover amount + fee + min reserve",
        "tx_bad_seq": "sequence number mismatch — another tx may have been submitted concurrently",
        "tx_too_late": "transaction timebound expired before inclusion — retry",
        "tx_no_source_account": "source account does not exist on this network",
        "op_underfunded": "source balance would drop below the minimum reserve after this payment",
        "op_no_destination": "destination account does not exist (needs create_account first)",
        "op_line_full": "destination cannot receive more of this asset",
    }
    parts = [f"Horizon rejected the transaction: tx={tx_code} ops={op_codes}"]
    for code in [tx_code, *op_codes]:
        if code in hints:
            parts.append(f"  → {code}: {hints[code]}")
    return "\n".join(parts)


def _confirm(source: str, destination: str, amount: str, memo: str, fee_xlm: str) -> bool:
    print("-" * 60)
    print("TRANSACTION — please confirm:")
    print(f"  From   : {source}")
    print(f"  To     : {destination}")
    print(f"  Amount : {amount} XLM")
    print(f"  Memo   : {memo!r}")
    print(f"  Fee    : {fee_xlm} XLM")
    print("-" * 60)
    answer = input("Submit this transaction to mainnet? [y/N]: ").strip().lower()
    return answer == "y"


def send_xlm(
    secret_key: str,
    destination: str,
    amount: str,
    memo: str = "",
    testnet: bool = False,
    dry_run: bool = False,
) -> str:
    _validate_amount(amount)
    _validate_memo(memo)

    horizon_url = (
        "https://horizon-testnet.stellar.org"
        if testnet
        else "https://horizon.stellar.org"
    )
    network_passphrase = (
        Network.TESTNET_NETWORK_PASSPHRASE
        if testnet
        else Network.PUBLIC_NETWORK_PASSPHRASE
    )

    server = Server(horizon_url)
    try:
        source_keypair = Keypair.from_secret(secret_key)
    except Ed25519SecretSeedInvalidError:
        raise ValueError("STELLAR_SECRET_KEY is not a valid Stellar secret seed")
    source_public = source_keypair.public_key

    network_label = "testnet" if testnet else "mainnet"

    try:
        source_account = server.load_account(source_public)
    except NotFoundError:
        raise ValueError(
            f"Source account {source_public} does not exist on {network_label}. "
            "Fund it with at least 1 XLM (Friendbot on testnet) before sending."
        )

    try:
        server.load_account(destination)
    except NotFoundError:
        raise ValueError(
            f"Destination account {destination} does not exist on {network_label}. "
            "Sending XLM to a non-existent account requires a create_account operation."
        )

    base_fee = server.fetch_base_fee()
    builder = TransactionBuilder(
        source_account=source_account,
        network_passphrase=network_passphrase,
        base_fee=base_fee,
    )
    builder.append_payment_op(
        destination=destination,
        asset=Asset.native(),
        amount=amount,
        source=source_public,
    )
    if memo:
        builder.add_text_memo(memo)
    builder.set_timeout(TX_TIMEOUT_SECONDS)
    transaction = builder.build()

    fee_xlm = f"{(base_fee * len(transaction.transaction.operations)) / 10_000_000:.7f}"

    if dry_run:
        native_balance = next(
            (b["balance"] for b in source_account.raw_data["balances"] if b["asset_type"] == "native"),
            "unknown",
        )
        print("[DRY RUN] Transaction would be submitted with:")
        print(f"  From       : {source_public}")
        print(f"  To         : {destination}")
        print(f"  Amount     : {amount} XLM")
        print(f"  Memo       : {memo!r}")
        print(f"  Total fee  : {fee_xlm} XLM ({len(transaction.transaction.operations)} op(s))")
        print(f"  Balance    : {native_balance} XLM")
        print(f"  Network    : {network_label}")
        print(f"  Unsigned XDR: {transaction.to_xdr()}")
        return ""

    if not _confirm(source_public, destination, amount, memo, fee_xlm):
        raise ValueError("Aborted by user — transaction not submitted.")

    transaction.sign(source_keypair)
    response = server.submit_transaction(transaction)
    tx_hash = response["hash"]

    _log_transaction(
        testnet=testnet,
        source=source_public,
        destination=destination,
        amount=amount,
        memo=memo,
        tx_hash=tx_hash,
    )
    return tx_hash


def main():
    parser = argparse.ArgumentParser(description="Send XLM to a Stellar wallet")
    parser.add_argument("--destination", required=True, help="Destination public key (G...)")
    parser.add_argument("--amount", required=True, help="Amount of XLM to send (e.g. 10.5)")
    parser.add_argument("--memo", default="", help="Optional text memo (max 28 UTF-8 bytes)")
    parser.add_argument("--testnet", action="store_true", help="Use Stellar testnet")
    parser.add_argument("--dry-run", action="store_true", help="Simulate the transaction without submitting")
    args = parser.parse_args()

    secret_key = os.environ.get("STELLAR_SECRET_KEY")
    if not secret_key:
        print("Error: STELLAR_SECRET_KEY environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    network_label = "testnet" if args.testnet else "mainnet"
    action = "Simulating" if args.dry_run else "Sending"
    print(f"{action} {args.amount} XLM to {args.destination} on {network_label}...")

    try:
        tx_hash = send_xlm(
            secret_key=secret_key,
            destination=args.destination,
            amount=args.amount,
            memo=args.memo,
            testnet=args.testnet,
            dry_run=args.dry_run,
        )
        if args.dry_run:
            return
        print(f"Success! Transaction hash: {tx_hash}")
        explorer_base = (
            "https://stellar.expert/explorer/testnet/tx/"
            if args.testnet
            else "https://stellar.expert/explorer/public/tx/"
        )
        print(f"Explorer: {explorer_base}{tx_hash}")
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except BadRequestError as e:
        print(_explain_bad_request(e), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
