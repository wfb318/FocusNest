"""Enable or disable AI for all signed-in accounts without handling their API keys."""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import dotenv_values, set_key, unset_key  # noqa: E402

from app.core.config import BACKEND_DIR  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["enable", "disable"])
    args = parser.parse_args(argv)
    path = BACKEND_DIR / ".env"
    if not path.is_file():
        raise SystemExit("Create backend/.env first.")
    stat = path.stat()
    try:
        set_key(path, "AI_ENABLED", "true" if args.action == "enable" else "false")
        # Remove only the obsolete allowlist; provider keys and user data are untouched.
        if "AI_ALLOWED_USER_IDS" in dotenv_values(path):
            unset_key(path, "AI_ALLOWED_USER_IDS")
    finally:
        os.chmod(path, stat.st_mode & 0o777)
        if hasattr(os, "chown"):
            os.chown(path, stat.st_uid, stat.st_gid)
    if args.action == "enable":
        print("AI enabled for ALL signed-in accounts; each account uses its own API keys.")
    else:
        print("AI disabled for all accounts. Saved configurations and chats are retained.")
    print("Restart the FocusNest backend to apply. No provider API keys were displayed.")


if __name__ == "__main__":
    main()
