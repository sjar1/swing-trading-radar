#!/usr/bin/env python3
"""Authenticated backup envelope utility. Not called by an active workflow.

Requires cryptography==44.0.2. Encrypt/decrypt only to local private paths.
Never prints keys, plaintext, ciphertext, or connection strings.
"""
import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import struct
import sys

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"ITBK1"
AAD = b"intraday_paper:pg_dump:ITBK1"
MAX_INPUT = 64 * 1024 * 1024

def key_from_environment():
    encoded = os.environ.get("INTRADAY_BACKUP_ENCRYPTION_KEY_B64", "")
    try:
        key = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise ValueError("Invalid backup key encoding") from exc
    if len(key) != 32:
        raise ValueError("Backup key must decode to 32 bytes")
    return key

def read_bounded(path):
    with open(path, "rb") as handle:
        value = handle.read(MAX_INPUT + 1)
    if len(value) > MAX_INPUT:
        raise ValueError("Backup exceeds 64 MiB safety limit")
    return value

def private_write(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
    except BaseException:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise

def encrypt(source, dest):
    plaintext = read_bounded(source)
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(key_from_environment()).encrypt(nonce, plaintext, AAD)
    private_write(dest, MAGIC + nonce + struct.pack(">I", len(ciphertext)) + ciphertext)

def decrypt(source, dest):
    envelope = read_bounded(source)
    if len(envelope) < 5 + 12 + 4 + 16 or envelope[:5] != MAGIC:
        raise ValueError("Invalid encrypted backup envelope")
    nonce = envelope[5:17]
    length = struct.unpack(">I", envelope[17:21])[0]
    if length != len(envelope) - 21:
        raise ValueError("Encrypted backup length mismatch")
    plaintext = AESGCM(key_from_environment()).decrypt(nonce, envelope[21:], AAD)
    private_write(dest, plaintext)

def main():
    parser = argparse.ArgumentParser(description="Local AES-256-GCM backup envelope")
    parser.add_argument("mode", choices=("encrypt", "decrypt"))
    parser.add_argument("source")
    parser.add_argument("destination")
    args = parser.parse_args()
    if Path(args.destination).exists():
        parser.error("Destination already exists")
    try:
        (encrypt if args.mode == "encrypt" else decrypt)(args.source, args.destination)
    except Exception:
        print("Backup encryption or authentication failed; output not created", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
