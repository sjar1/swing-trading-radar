# Encrypted backup activation security test update — 2026-12-02

The user reported **SUCCESS** for the initial synthetic cross-runner encrypted PostgreSQL restore workflow. No exact run URL was provided for independent log verification.

Commit `2a74c32ef961d0850849ca63616dbe0299b80754` extends the **manual-only synthetic** workflow with two checks:

1. Flip one byte in the downloaded AES-256-GCM ciphertext. Decryption must fail and produce no plaintext file.
2. After the independent PostgreSQL restore, verify the exact `last_value` and `is_called` state of both synthetic identity sequences (in addition to the four table counts and indexes).

The updated checks are **not yet tested**; manually rerun the workflow. No production data is accessed or retained. The environment backup encryption key is used but not displayed.

Remaining production activation gates: reviewed immutable action SHA pins, environment protection review, password-manager key recovery, size and consistent snapshot handling, explicit authorization for production encrypted artifact retention, and a separately authorized downloaded production-artifact restore. Production backup schedule and trading remain disabled.
