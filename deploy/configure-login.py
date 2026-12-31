"""Provision the shared dashboard account without storing a plaintext password."""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import tempfile
from pathlib import Path

from dotenv import dotenv_values
from werkzeug.security import generate_password_hash

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from lib.web_auth import WebAuth


def configure(username: str, password: str) -> bool:
    """Set the dashboard password and retain device ownership for the same user."""
    if not username or username != username.strip() or len(username) > 254 or not password or len(password) > 4096:
        raise ValueError("Configure a valid username and password before enabling dashboard login.")
    if any(name in os.environ for name in ("MAYZING_WEB_USER", "MAYZING_WEB_PASSWORD_HASH")):
        raise ValueError("Update the dashboard credential environment overrides instead.")

    auth = WebAuth(config.BASE_DATA_ROOT, config.session_secret())
    current = auth.credentials()
    if current is not None and current.username == username and auth.authenticate(username, password):
        return False
    payload = {"username": username, "password_hash": generate_password_hash(password)}
    if current is not None and current.username == username:
        payload["previous_workspace_identities"] = list(
            dict.fromkeys((*current.previous_workspace_identities, auth.identity(current)))
        )

    auth.directory.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=auth.directory, encoding="utf-8", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle)
            handle.write("\n")
        temporary.chmod(0o600)
        os.replace(temporary, auth.credentials_path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-podsach-env", type=Path,
                        help="Copy the existing PodSach username/password into a private password hash.")
    args = parser.parse_args()
    if args.from_podsach_env:
        values = dotenv_values(args.from_podsach_env)
        username = values.get("PODSACH_WEB_USER") or ""
        password = values.get("PODSACH_WEB_PASSWORD") or ""
    else:
        username = input("Username: ").strip()
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Confirm password: "):
            parser.error("Passwords do not match.")
    try:
        changed = configure(username, password)
    except ValueError as exc:
        parser.error(str(exc))
    if changed:
        print("Dashboard account configured. Existing login sessions are invalidated.")
    else:
        print("Dashboard credentials already match.")


if __name__ == "__main__":
    main()
