"""Disposable-only tests for the backup envelope; no production credentials."""
import base64
import os
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / 'scripts'))
from intraday_backup_envelope import decrypt, encrypt

class BackupEnvelopeTests(unittest.TestCase):
    def test_roundtrip_tamper_wrong_key_and_truncation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            plain = root / "input.dump"
            plain.write_bytes(b"synthetic pg_dump test bytes")
            key = base64.b64encode(os.urandom(32)).decode()
            with patch.dict(os.environ, {"INTRADAY_BACKUP_ENCRYPTION_KEY_B64": key}):
                encrypted = root / "backup.enc"
                encrypt(plain, encrypted)
                recovered = root / "restored.dump"
                decrypt(encrypted, recovered)
                self.assertEqual(plain.read_bytes(), recovered.read_bytes())
                corrupted = root / "tampered.enc"
                data = bytearray(encrypted.read_bytes())
                data[-1] ^= 1
                corrupted.write_bytes(data)
                with self.assertRaises(Exception):
                    decrypt(corrupted, root / "tampered-output")
                self.assertFalse((root / "tampered-output").exists())
                truncated = root / "truncated.enc"
                truncated.write_bytes(encrypted.read_bytes()[:-4])
                with self.assertRaises(Exception):
                    decrypt(truncated, root / "truncated-output")
                self.assertFalse((root / "truncated-output").exists())
            with patch.dict(os.environ, {"INTRADAY_BACKUP_ENCRYPTION_KEY_B64": base64.b64encode(os.urandom(32)).decode()}):
                with self.assertRaises(Exception):
                    decrypt(encrypted, root / "wrong-key-output")
                self.assertFalse((root / "wrong-key-output").exists())

if __name__ == "__main__":
    unittest.main()
