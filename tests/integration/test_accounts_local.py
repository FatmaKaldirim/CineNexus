"""Opt-in test of an ephemeral, unprivileged account through localhost and Chrome."""

import os
import secrets
import subprocess
from pathlib import Path

import pytest

from etl.load.mongodb_connection import database

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.accounts_local
def test_membership_browser_round_trip(pytestconfig):
    if (pytestconfig.getoption("markexpr").strip() != "accounts_local"
            or os.environ.get("CINENEXUS_ACCOUNTS_TEST") != "1"):
        pytest.skip("Select accounts_local and enable the temporary membership test.")
    name = "cncheck_" + secrets.token_hex(10)
    selector = {"username": name, "email": name + "@example.org", "role": "user"}
    with database() as db:
        assert db.users.count_documents({"username": name}) == 0
        try:
            result = subprocess.run(
                ["node", "tests/accounts-local.mjs", name],
                cwd=ROOT / "frontend", timeout=75, capture_output=True, check=False,
            )
            if result.returncode:
                checkpoint = result.stdout.decode("ascii", errors="ignore").strip()
                number = checkpoint if checkpoint.isdigit() else "unknown"
                pytest.fail(f"Local membership check failed at step {number}.")
            account = db.users.find_one(selector, {"_id": 1, "display_name": 1})
            assert account and account["display_name"] == "Deniz"
            assert db.users.count_documents({**selector, "password_hash": {
                "$regex": r"^\$argon2id\$"
            }}) == 1
            assert db.user_sessions.count_documents({"user_id": account["_id"]}) == 0
        finally:
            # Only a fresh random test identity may be removed. Never clean by prefix.
            owned = db.users.find_one(selector, {"_id": 1})
            if owned:
                db.user_sessions.delete_many({"user_id": owned["_id"]})
                db.users.delete_one({**selector, "_id": owned["_id"]})
            assert db.users.count_documents({"username": name}) == 0
