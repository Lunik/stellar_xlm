# stellar-xlm

Small Python scripts for working with [Stellar](https://stellar.org) XLM — generate testnet keypairs and send payments on testnet or mainnet.

## Scripts

| Script | Purpose |
|---|---|
| `generate_testnet_keys.py` | Generate a new Stellar keypair and fund it via Friendbot (testnet only) |
| `send_xlm.py` | Send XLM to another wallet (testnet or mainnet) |

## Requirements

- Python 3.10+
- `stellar-sdk==13.2.1`

```bash
pip install -r requirements.txt
```

## Usage

### Generate a testnet keypair

```bash
python generate_testnet_keys.py
```

Outputs a new public/secret keypair, funds it with 10,000 XLM via Friendbot, and saves the secret key to `keys/<public>.secret` (chmod 600). The secret key is **never** written to the transaction log.

### Send XLM

```bash
read -s STELLAR_SECRET_KEY

# Testnet
python send_xlm.py --destination G... --amount 10 --testnet

# Mainnet (interactive confirmation required)
python send_xlm.py --destination G... --amount 10 --memo "payment"

# Dry run (no transaction submitted)
python send_xlm.py --destination G... --amount 10 --dry-run --testnet
```

All arguments:

| Flag | Required | Description |
|---|---|---|
| `--destination` | yes | Destination public key (`G...`) |
| `--amount` | yes | Amount of XLM (up to 7 decimal places) |
| `--memo` | no | Text memo (max 28 UTF-8 bytes) |
| `--testnet` | no | Use Stellar testnet instead of mainnet |
| `--dry-run` | no | Simulate the transaction without submitting |

Mainnet sends always prompt for interactive confirmation before submitting. Completed transactions are appended to `transactions.mainnet.log` or `transactions.testnet.log` (gitignored).

## Security notes

- Your secret key is passed via the `STELLAR_SECRET_KEY` environment variable — never hardcode it or pass it as a CLI argument.
- Secret key files in `keys/` are created with `chmod 600` and are gitignored.
- Transaction logs and the `keys/` directory are gitignored and will never be committed.

