"""Repair only public AI dependency files on the existing Ubuntu server."""

import json
import os
import stat
import subprocess
import sys
import sysconfig
import tempfile
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path("/srv/focusnest/backend")
VENV = BACKEND / ".venv"
BACKUPS = Path("/var/backups/focusnest")
PACKAGES = ("httpx", "httpcore", "certifi")


class PermissionRepairError(RuntimeError):
    pass


def permission_plan(site_packages: Path, venv: Path) -> list[dict]:
    """Validate every target before changing any permissions; reject links."""
    site_packages = site_packages.resolve(strict=True)
    if not site_packages.is_relative_to(venv.resolve(strict=True)):
        raise PermissionRepairError("Dependency directory is outside the virtual environment")
    roots = []
    for name in PACKAGES:
        metadata = list(site_packages.glob(name + "-*.dist-info"))
        if len(metadata) != 1:
            raise PermissionRepairError("Expected one installed metadata directory for " + name)
        roots.extend((site_packages / name, metadata[0]))
    result = []
    for root in roots:
        if root.is_symlink() or not root.is_dir():
            raise PermissionRepairError("Expected an ordinary package directory: " + root.name)
        # Parents first: existing 0700 children remain accessible to the root repair process.
        pending = [root]
        while pending:
            path = pending.pop()
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or not (
                stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)
            ):
                raise PermissionRepairError("Refusing a linked or special dependency file")
            if stat.S_ISREG(info.st_mode) and info.st_nlink != 1:
                raise PermissionRepairError("Refusing a hard-linked dependency file")
            mode = stat.S_IMODE(info.st_mode)
            desired = 0o755 if stat.S_ISDIR(info.st_mode) or mode & 0o111 else 0o644
            result.append({"path": str(path), "before": mode, "after": desired})
            if stat.S_ISDIR(info.st_mode):
                pending.extend(sorted(path.iterdir(), reverse=True))
    return result


def repair_permissions(site_packages: Path, venv: Path, backup_root: Path) -> tuple[Path, int]:
    plan = permission_plan(site_packages, venv)
    backup_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if backup_root.is_symlink():
        raise PermissionRepairError("Refusing a linked backup directory")
    backup_root.chmod(0o700)
    backup = Path(
        tempfile.mkdtemp(
            prefix="ai-dependency-permissions-"
            + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-"),
            dir=backup_root,
        )
    )
    backup.chmod(0o700)
    manifest = backup / "permissions.json"
    # This contains paths and modes only, never file contents or configuration.
    with manifest.open("x", encoding="utf-8") as output:
        manifest.chmod(0o600)
        json.dump({"files": plan}, output, indent=2)
        output.write("\n")
    for item in plan:
        Path(item["path"]).chmod(item["after"])
    return manifest, len(plan)


def verify_runtime(python: Path, backend: Path) -> None:
    """Use the service account and real TLS context without making a network request."""
    probe = """
import certifi
import httpcore
import httpx
import ssl
assert callable(httpx.Client)
assert callable(httpcore.ConnectionPool)
ssl.create_default_context(cafile=certifi.where())
with httpx.Client(trust_env=False, timeout=15):
    pass
print("AI_DEPENDENCIES_OK: service account imports HTTPX and loads TLS certificates.")
"""
    result = subprocess.run(
        ["runuser", "-u", "focusnest", "--", str(python), "-I", "-c", probe],
        cwd=backend,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        # Only a class name is reported; do not emit arbitrary runtime/environment details.
        raise PermissionRepairError("Service-account HTTPX/TLS verification failed")
    print(result.stdout.strip(), flush=True)


def main() -> int:
    if len(sys.argv) != 1:
        raise PermissionRepairError("This repair takes no arguments")
    if os.name != "posix" or os.geteuid() != 0:
        raise PermissionRepairError("Run with sudo and the SERVER virtual-environment Python")
    if Path(sys.prefix).resolve() != VENV.resolve(strict=True):
        raise PermissionRepairError("Use /srv/focusnest/backend/.venv/bin/python")
    os.umask(0o077)
    manifest, count = repair_permissions(Path(sysconfig.get_path("purelib")), VENV, BACKUPS)
    print(f"Permission backup: {manifest}", flush=True)
    print(f"Verified dependency entries: {count}", flush=True)
    verify_runtime(VENV / "bin/python", BACKEND)
    print("AI_DEPENDENCY_PERMISSIONS_READY: restart focusnest, then check website AI.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (PermissionRepairError, OSError) as error:
        print(f"Repair stopped ({type(error).__name__}).", file=sys.stderr)
        if isinstance(error, PermissionRepairError):
            print(str(error), file=sys.stderr)
        raise SystemExit(1)
