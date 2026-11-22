#!/usr/bin/env python3
"""
Creator-only CLI tool for generating Ed25519 keypairs and issuing/verifying
cryptographically signed time-limited licenses for Boardgame Café ERP.

SECURITY NOTICE:
- Keep this script and your private signing key OUTSIDE the deployed application
  and NEVER commit the private key to source control.
- Deploy ONLY the public key (LICENSE_PUBLIC_KEY or LICENSE_PUBLIC_KEY_PATH) to
  customer installations.

Usage examples:
  1. Generate a new Ed25519 keypair (outside the repo):
     python3 tools/license_generator.py generate-keypair --out-dir ~/.bgc-keys

  2. Issue a 365-day signed license (private key from env or file):
     export LICENSE_SIGNING_PRIVATE_KEY_PATH=~/.bgc-keys/license_private.pem
     python3 tools/license_generator.py issue \\
       --customer-id CAFE-001 \\
       --customer-name "کافه بردگیم نمونه" \\
       --days 365 \\
       --out cafe-001.lic

  3. Issue a recovery license bound to a specific installation_id:
     python3 tools/license_generator.py issue \\
       --customer-id CAFE-001 \\
       --customer-name "کافه بردگیم نمونه" \\
       --installation-id INST-ABCD1234 \\
       --expires-at 2027-12-31T23:59:59Z \\
       --recovery-nonce REC-20261122

  4. Verify a license using only the public key:
     python3 tools/license_generator.py verify \\
       --public-key-file ~/.bgc-keys/license_public.pem \\
       --license-file cafe-001.lic
"""
import argparse
import base64
import datetime
import json
import os
import stat
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

LICENSE_PREFIX = "BGC1"
DEFAULT_PRODUCT_ID = "boardgame-cafe-erp"


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def _canonical_json_bytes(payload: Dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _load_private_key(private_key_file: Optional[str]) -> Ed25519PrivateKey:
    raw_pem: Optional[str] = None
    if private_key_file:
        raw_pem = Path(private_key_file).expanduser().read_text(encoding="utf-8")
    elif os.getenv("LICENSE_SIGNING_PRIVATE_KEY_PATH"):
        raw_pem = Path(os.environ["LICENSE_SIGNING_PRIVATE_KEY_PATH"]).expanduser().read_text(encoding="utf-8")
    elif os.getenv("LICENSE_SIGNING_PRIVATE_KEY"):
        raw_pem = os.environ["LICENSE_SIGNING_PRIVATE_KEY"].replace("\\n", "\n")

    if not raw_pem or not raw_pem.strip():
        raise SystemExit(
            "ERROR: Private signing key not provided. Set --private-key-file, "
            "LICENSE_SIGNING_PRIVATE_KEY_PATH, or LICENSE_SIGNING_PRIVATE_KEY."
        )

    cleaned = raw_pem.strip()
    if "BEGIN PRIVATE KEY" in cleaned or "BEGIN ENCRYPTED PRIVATE KEY" in cleaned:
        passphrase = os.getenv("LICENSE_SIGNING_KEY_PASSPHRASE")
        key = serialization.load_pem_private_key(
            cleaned.encode("utf-8"),
            password=passphrase.encode("utf-8") if passphrase else None,
        )
        if not isinstance(key, Ed25519PrivateKey):
            raise SystemExit("ERROR: Loaded private key is not an Ed25519 private key.")
        return key

    # Allow raw base64 32-byte Ed25519 private seed
    raw_bytes = base64.b64decode(cleaned)
    return Ed25519PrivateKey.from_private_bytes(raw_bytes)


def _load_public_key(public_key_file: Optional[str], public_key_str: Optional[str]) -> Ed25519PublicKey:
    raw = public_key_str
    if not raw and public_key_file:
        raw = Path(public_key_file).expanduser().read_text(encoding="utf-8")
    if not raw and os.getenv("LICENSE_PUBLIC_KEY_PATH"):
        raw = Path(os.environ["LICENSE_PUBLIC_KEY_PATH"]).expanduser().read_text(encoding="utf-8")
    if not raw and os.getenv("LICENSE_PUBLIC_KEY"):
        raw = os.environ["LICENSE_PUBLIC_KEY"].replace("\\n", "\n")
    if not raw or not raw.strip():
        raise SystemExit("ERROR: Public key not provided.")

    cleaned = raw.strip()
    if "BEGIN PUBLIC KEY" in cleaned:
        key = serialization.load_pem_public_key(cleaned.encode("utf-8"))
        if not isinstance(key, Ed25519PublicKey):
            raise SystemExit("ERROR: Loaded public key is not Ed25519.")
        return key
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(cleaned))


def generate_keypair(out_dir: str, force: bool = False) -> None:
    target = Path(out_dir).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    priv_path = target / "license_private.pem"
    pub_path = target / "license_public.pem"

    if (priv_path.exists() or pub_path.exists()) and not force:
        raise SystemExit(
            f"ERROR: Key files already exist in {target}. Use --force to overwrite."
        )

    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key()

    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    pub_raw_b64 = base64.b64encode(
        public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
    ).decode("ascii")

    priv_path.write_bytes(priv_pem)
    try:
        os.chmod(priv_path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    pub_path.write_bytes(pub_pem)

    print("Ed25519 keypair generated successfully:")
    print(f"  Private key (KEEP SECRET, DO NOT COMMIT): {priv_path}")
    print(f"  Public key  (Deploy to application):      {pub_path}")
    print("\nSingle-line env var for backend (.env / docker-compose.yml):")
    print(f"  LICENSE_PUBLIC_KEY={pub_raw_b64}")


def issue_license(
    private_key: Ed25519PrivateKey,
    *,
    customer_id: str,
    customer_name: str,
    product_id: str = DEFAULT_PRODUCT_ID,
    installation_id: Optional[str] = None,
    days: Optional[int] = None,
    expires_at: Optional[str] = None,
    issued_at: Optional[str] = None,
    recovery_nonce: Optional[str] = None,
    license_id: Optional[str] = None,
) -> str:
    now = datetime.datetime.utcnow().replace(microsecond=0)
    if issued_at:
        issued_dt = datetime.datetime.fromisoformat(issued_at.replace("Z", "+00:00")).astimezone(datetime.timezone.utc).replace(tzinfo=None)
    else:
        issued_dt = now

    if expires_at:
        expires_dt = datetime.datetime.fromisoformat(expires_at.replace("Z", "+00:00")).astimezone(datetime.timezone.utc).replace(tzinfo=None)
    elif days is not None:
        if days <= 0:
            raise ValueError("--days must be a positive integer")
        expires_dt = issued_dt + datetime.timedelta(days=days)
    else:
        expires_dt = issued_dt + datetime.timedelta(days=365)

    if expires_dt <= issued_dt:
        raise ValueError("expires_at must be strictly later than issued_at")

    payload: Dict[str, Any] = {
        "license_id": license_id or f"LIC-{uuid.uuid4().hex[:12].upper()}",
        "product_id": product_id,
        "customer_id": customer_id.strip(),
        "customer_name": customer_name.strip(),
        "issued_at": issued_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expires_at": expires_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if installation_id:
        payload["installation_id"] = installation_id.strip()
    if recovery_nonce:
        payload["recovery_nonce"] = recovery_nonce.strip()

    canonical = _canonical_json_bytes(payload)
    signature = private_key.sign(canonical)
    return f"{LICENSE_PREFIX}.{_b64url_encode(canonical)}.{_b64url_encode(signature)}"


def verify_license_token(token: str, public_key: Ed25519PublicKey) -> Dict[str, Any]:
    parts = token.strip().split(".")
    if len(parts) != 3 or parts[0] != LICENSE_PREFIX:
        raise ValueError("Invalid license format (expected BGC1.<payload>.<signature>)")
    payload_bytes = _b64url_decode(parts[1])
    sig_bytes = _b64url_decode(parts[2])
    public_key.verify(sig_bytes, payload_bytes)
    return json.loads(payload_bytes.decode("utf-8"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Boardgame Café ERP — Creator-only Signed License CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_gen = sub.add_parser("generate-keypair", help="Generate a new Ed25519 signing keypair")
    p_gen.add_argument("--out-dir", required=True, help="Directory outside the repo to store keys")
    p_gen.add_argument("--force", action="store_true", help="Overwrite existing key files")

    p_issue = sub.add_parser("issue", help="Issue a signed time-limited license")
    p_issue.add_argument("--private-key-file", help="Path to Ed25519 private key PEM (or set LICENSE_SIGNING_PRIVATE_KEY_PATH)")
    p_issue.add_argument("--product-id", default=DEFAULT_PRODUCT_ID, help=f"Product ID (default: {DEFAULT_PRODUCT_ID})")
    p_issue.add_argument("--customer-id", required=True, help="Customer identifier (e.g. CAFE-001)")
    p_issue.add_argument("--customer-name", required=True, help="Customer / café display name")
    p_issue.add_argument("--installation-id", help="Optional installation ID to bind this license to a single deployment")
    p_issue.add_argument("--days", type=int, help="License validity in days (default: 365 if --expires-at omitted)")
    p_issue.add_argument("--expires-at", help="Explicit UTC expiry ISO-8601 timestamp (e.g. 2027-12-31T23:59:59Z)")
    p_issue.add_argument("--issued-at", help="Optional explicit UTC issue timestamp (defaults to current UTC time)")
    p_issue.add_argument("--recovery-nonce", help="Optional recovery nonce when re-issuing after clock-rollback lock")
    p_issue.add_argument("--out", help="Optional path to write the license token file (.lic)")

    p_ver = sub.add_parser("verify", help="Verify a signed license using only the public key")
    p_ver.add_argument("--public-key-file", help="Path to Ed25519 public key PEM")
    p_ver.add_argument("--public-key", help="Public key PEM or raw base64 string")
    p_ver.add_argument("--license", dest="license_str", help="License string (BGC1....)")
    p_ver.add_argument("--license-file", help="Path to .lic file")

    args = parser.parse_args(argv)

    if args.command == "generate-keypair":
        generate_keypair(args.out_dir, force=args.force)
        return 0

    if args.command == "issue":
        priv = _load_private_key(args.private_key_file)
        token = issue_license(
            priv,
            customer_id=args.customer_id,
            customer_name=args.customer_name,
            product_id=args.product_id,
            installation_id=args.installation_id,
            days=args.days,
            expires_at=args.expires_at,
            issued_at=args.issued_at,
            recovery_nonce=args.recovery_nonce,
        )
        if args.out:
            out_path = Path(args.out).expanduser()
            out_path.write_text(token + "\n", encoding="utf-8")
            print(f"License written to: {out_path}")
        print("\n=== SIGNED LICENSE TOKEN ===")
        print(token)
        return 0

    if args.command == "verify":
        pub = _load_public_key(args.public_key_file, args.public_key)
        tok = args.license_str
        if not tok and args.license_file:
            tok = Path(args.license_file).expanduser().read_text(encoding="utf-8").strip()
        if not tok:
            raise SystemExit("ERROR: Provide --license or --license-file.")
        payload = verify_license_token(tok, pub)
        print("Signature VALID:")
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
