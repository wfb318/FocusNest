"""Install the journal reading frontend on the existing FocusNest server."""

import os
import shutil
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

FRONTEND = Path("/srv/focusnest/frontend")
PACKAGE = Path(__file__).resolve().parent


def install_file(source: Path, target: Path, owner: os.stat_result) -> None:
    temporary = target.with_name("." + target.name + ".journal-reading-update")
    shutil.copyfile(source, temporary)
    os.chown(temporary, owner.st_uid, owner.st_gid)
    os.chmod(temporary, 0o644)
    temporary.replace(target)


def main() -> None:
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        raise SystemExit("Run with sudo and the server virtual-environment Python.")
    os.umask(0o077)
    index = FRONTEND / "index.html"
    source_index = PACKAGE / "frontend/index.html"
    source_assets = PACKAGE / "frontend/assets"
    if not index.is_file() or not (FRONTEND / "assets").is_dir():
        raise SystemExit("The existing /srv/focusnest/frontend installation was not found.")
    if not source_index.is_file() or not source_assets.is_dir():
        raise SystemExit("Extract the complete update package before running this script.")
    assets = sorted(source_assets.iterdir())
    if not assets or any(not asset.is_file() for asset in assets):
        raise SystemExit("The built frontend assets are incomplete.")

    backup_root = Path("/var/backups/focusnest")
    backup_root.mkdir(parents=True, exist_ok=True)
    os.chmod(backup_root, 0o700)
    backup = Path(
        tempfile.mkdtemp(
            prefix="journal-reading-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-"),
            dir=backup_root,
        )
    )
    shutil.copyfile(index, backup / "index.html")
    with tarfile.open(backup / "previous-frontend.tar.gz", "x:gz") as archive:
        archive.add(FRONTEND, arcname="frontend")
    print(f"Frontend backup: {backup}", flush=True)

    owner = FRONTEND.stat()
    for asset in assets:
        install_file(asset, FRONTEND / "assets" / asset.name, owner)
    install_file(source_index, index, owner)
    print("JOURNAL_READING_READY: frontend installed. Refresh the website with Ctrl+F5.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, tarfile.TarError, KeyboardInterrupt) as error:
        print(
            f"Update stopped ({type(error).__name__}). Check the backup path above.",
            file=sys.stderr,
        )
        raise SystemExit(1)
