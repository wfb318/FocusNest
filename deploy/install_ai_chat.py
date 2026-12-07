"""Install the 0021 AI chat module update on the existing Ubuntu FocusNest server."""

import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path

import pymysql
from dotenv import dotenv_values
from repair_ai_dependencies import repair_permissions, verify_runtime

ROOT = Path("/srv/focusnest")
BACKEND = ROOT / "backend"
PYTHON = BACKEND / ".venv/bin/python"
PACKAGE = Path(__file__).resolve().parent
SCHEMA_REVISION = "0021_ai_chat"
ACCEPTED_REVISIONS = {"0019_admin_and_presence", "0020_ideas", "0021_ai_chat"}
READY_LABEL = "AI_CHAT_UPDATE_READY"


class DeploymentError(RuntimeError):
    pass


def run(*args, **kwargs):
    return subprocess.run([str(arg) for arg in args], check=True, **kwargs)


def option(value):
    return (
        '"'
        + str(value)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        + '"'
    )


def copy_code(source, destination):
    shutil.copytree(source, destination, dirs_exist_ok=True)
    owner = ROOT.stat()
    for directory, _, files in os.walk(destination):
        os.chown(directory, owner.st_uid, owner.st_gid)
        os.chmod(directory, 0o755)
        for name in files:
            path = Path(directory) / name
            os.chown(path, owner.st_uid, owner.st_gid)
            os.chmod(path, 0o644)


def healthy():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(15):
        try:
            with opener.open(
                "http://127.0.0.1:8000/api/v1/health?check_database=true", timeout=3
            ) as response:
                result = json.load(response)
            if result.get("data", {}).get("database") == "connected":
                return True
        except (OSError, ValueError):
            pass
        time.sleep(1)
    return False


def table_counts(password):
    connection = pymysql.connect(
        host="127.0.0.1",
        port=3306,
        user="focusnest_migrate",
        password=password,
        database="focusnest",
        connect_timeout=5,
    )
    with connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT TABLE_NAME FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA=%s AND TABLE_TYPE='BASE TABLE'",
            ("focusnest",),
        )
        tables = [row[0] for row in cursor.fetchall()]
        result = {}
        for name in tables:
            cursor.execute("SELECT COUNT(*) FROM `" + name.replace("`", "``") + "`")
            result[name] = cursor.fetchone()[0]
        return result


def install_dependencies(backup_root):
    # Only pip's child process uses public-code modes. Private backups keep umask 0077.
    run(PYTHON, "-m", "pip", "install", "-r", BACKEND / "requirements.txt", umask=0o022)
    # Existing installations may contain root-only packages from an earlier update.
    manifest, _ = repair_permissions(
        Path(sysconfig.get_path("purelib")), BACKEND / ".venv", backup_root
    )
    print(f"Dependency permission backup: {manifest}", flush=True)
    run(PYTHON, "-m", "pip", "check")
    verify_runtime(PYTHON, BACKEND)


def main():
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        raise SystemExit("Run with sudo and the SERVER virtual-environment Python.")
    os.umask(0o077)
    for path in (
        PYTHON,
        BACKEND / ".env",
        PACKAGE / "backend/app/main.py",
        PACKAGE / ("backend/alembic/versions/" + SCHEMA_REVISION + ".py"),
        PACKAGE / "backend/scripts/manage_admin.py",
        PACKAGE / "backend/alembic.ini",
        PACKAGE / "backend/requirements.txt",
        PACKAGE / "backend/scripts/manage_ai.py",
        PACKAGE / "repair_ai_dependencies.py",
        PACKAGE / "frontend/index.html",
    ):
        if not path.is_file():
            raise SystemExit(f"Missing deployment input: {path}")
    values = dotenv_values(BACKEND / ".env")
    if (
        values.get("MYSQL_HOST") != "127.0.0.1"
        or values.get("MYSQL_PORT") != "3306"
        or values.get("MYSQL_DATABASE") != "focusnest"
    ):
        raise SystemExit("Unexpected database target; this package is for the existing server.")
    dump_tool = shutil.which("mysqldump")
    if not dump_tool:
        raise SystemExit("mysqldump was not found; no deployment was started.")
    keys = subprocess.run(
        [
            "runuser",
            "-u",
            "focusnest",
            "--",
            str(PYTHON),
            "-c",
            "from app.core.content_crypto import get_content_crypto; get_content_crypto()",
        ],
        cwd=BACKEND,
        capture_output=True,
        check=False,
    )
    if keys.returncode:
        raise SystemExit("Existing content encryption keys are unavailable; no update was started.")
    password = getpass("MySQL focusnest_migrate password (hidden): ")
    connection = pymysql.connect(
        host="127.0.0.1",
        port=3306,
        user="focusnest_migrate",
        password=password,
        database="focusnest",
        connect_timeout=5,
    )
    with connection, connection.cursor() as cursor:
        cursor.execute("SELECT version_num FROM alembic_version")
        revisions = {row[0] for row in cursor.fetchall()}
    if revisions not in ({revision} for revision in ACCEPTED_REVISIONS):
        raise SystemExit("Unexpected schema version; no deployment was started.")

    backup_root = Path("/var/backups/focusnest")
    backup_root.mkdir(parents=True, exist_ok=True)
    os.chown(backup_root, 0, 0)
    os.chmod(backup_root, 0o700)
    backup = Path(
        tempfile.mkdtemp(
            prefix="ai-chat-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-"),
            dir=backup_root,
        )
    )
    print(f"Private pre-update backup: {backup}", flush=True)
    was_running = (
        subprocess.run(["systemctl", "is-active", "--quiet", "focusnest"], check=False).returncode
        == 0
    )
    stopped = False
    code_changed = False
    migrated = False
    try:
        run("systemctl", "stop", "focusnest")
        stopped = True
        before = table_counts(password)
        with tempfile.TemporaryDirectory(prefix="mysql-client-", dir=backup) as directory:
            client_file = Path(directory) / "client.cnf"
            client_file.write_text(
                "[client]\nhost=127.0.0.1\nport=3306\nuser=focusnest_migrate\n"
                + "password="
                + option(password)
                + "\nprotocol=TCP\n",
                encoding="utf-8",
            )
            os.chmod(client_file, 0o600)
            with (backup / "focusnest-before-update.sql").open("xb") as output:
                result = subprocess.run(
                    [
                        dump_tool,
                        "--defaults-file=" + str(client_file),
                        "--single-transaction",
                        "--no-tablespaces",
                        "--set-gtid-purged=OFF",
                        "--hex-blob",
                        "--default-character-set=utf8mb4",
                        "focusnest",
                    ],
                    stdout=output,
                    stderr=subprocess.PIPE,
                    check=False,
                )
            if result.returncode:
                raise DeploymentError("Database backup failed; code was not installed")
        with tarfile.open(backup / "previous-code.tar.gz", "x:gz") as archive:
            for relative in (
                "backend/app",
                "backend/alembic",
                "backend/scripts",
                "backend/requirements.txt",
                "backend/alembic.ini",
                "frontend",
            ):
                archive.add(ROOT / relative, arcname=relative)

        code_changed = True
        for name in ("app", "alembic", "scripts"):
            copy_code(PACKAGE / "backend" / name, BACKEND / name)
        shutil.copyfile(PACKAGE / "backend/alembic.ini", BACKEND / "alembic.ini")
        os.chmod(BACKEND / "alembic.ini", 0o644)
        shutil.copyfile(PACKAGE / "backend/requirements.txt", BACKEND / "requirements.txt")
        os.chmod(BACKEND / "requirements.txt", 0o644)
        install_dependencies(backup_root)
        environment = dict(os.environ, MYSQL_USER="focusnest_migrate", MYSQL_PASSWORD=password)
        run(PYTHON, "-m", "alembic", "upgrade", SCHEMA_REVISION, cwd=BACKEND, env=environment)
        after = table_counts(password)
        preserved = all(after.get(name) == count for name, count in before.items())
        expected_tables = set(before) | {
            "ideas",
            "ai_model_configs",
            "ai_conversations",
            "ai_messages",
            "ai_runs",
        }
        if not preserved or set(after) != expected_tables:
            raise DeploymentError(
                "Table row counts changed; keep the backend stopped and inspect the backup"
            )
        if any(after[name] != 0 for name in set(after) - set(before)):
            raise DeploymentError("A new table was not empty after migration")
        print("All existing table row counts were preserved.")
        migrated = True
        run("systemctl", "start", "focusnest")
        if not healthy():
            raise DeploymentError("Backend health check failed; inspect the focusnest journal")
        copy_code(PACKAGE / "frontend/assets", ROOT / "frontend/assets")
        index = ROOT / "frontend/.index-ai-chat-update.html"
        shutil.copyfile(PACKAGE / "frontend/index.html", index)
        owner = ROOT.stat()
        os.chown(index, owner.st_uid, owner.st_gid)
        os.chmod(index, 0o644)
        index.replace(ROOT / "frontend/index.html")
        print(
            f"{READY_LABEL}: schema {SCHEMA_REVISION.split('_')[0]}, "
            "backend healthy, frontend installed."
        )
        print("Refresh with Ctrl+F5 and open /ai. If disabled, run scripts/manage_ai.py enable.")
        print("API keys must be entered in the website, never in terminal arguments.")
        return 0
    except (
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
        pymysql.Error,
        tarfile.TarError,
    ) as error:
        # SQL/client exceptions can contain connection or query details.
        print(
            f"Update stopped ({type(error).__name__}). Backup retained: {backup}",
            file=sys.stderr,
        )
        if isinstance(error, DeploymentError):
            print(str(error), file=sys.stderr)
        if code_changed and not migrated:
            print(
                "Backend remains stopped. Check the migration error before starting new code; "
                "database backups are not restored automatically.",
                file=sys.stderr,
            )
        return 1
    finally:
        if stopped and was_running and (not code_changed or migrated):
            subprocess.run(["systemctl", "start", "focusnest"], check=False)


def cli():
    try:
        raise SystemExit(main())
    except (pymysql.Error, OSError):
        raise SystemExit(
            "Could not prepare the update. Check the migration login and server paths."
        )
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("Update cancelled. Check service status before leaving the terminal.")


if __name__ == "__main__":
    cli()
