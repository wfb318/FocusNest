"""Deployment regressions: public dependencies readable, secrets outside repair scope."""

import importlib
import json
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def scripts(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "deploy"))
    return (
        importlib.import_module("repair_ai_dependencies"),
        importlib.import_module("install_ai_chat"),
    )


@pytest.fixture
def packages(tmp_path):
    venv = tmp_path / ".venv"
    site = venv / "lib/python3.12/site-packages"
    site.mkdir(parents=True)
    for name in ("httpx", "httpcore", "certifi"):
        package = site / name
        package.mkdir()
        (package / "__init__.py").write_text("# synthetic dependency\n")
        metadata = site / (name + "-1.0.dist-info")
        metadata.mkdir()
        (metadata / "METADATA").write_text("Name: " + name + "\n")
    # Sensitive and unrelated files must never enter the chmod plan.
    (tmp_path / ".env").write_text("SYNTHETIC_PRIVATE_CONFIG=keep\n")
    (site / "unrelated").mkdir()
    (site / "unrelated/private.txt").write_text("synthetic private value\n")
    return venv, site


def test_repair_backs_up_original_modes_and_changes_only_allowlisted_entries(
    scripts, packages, tmp_path, monkeypatch
):
    repair, _ = scripts
    venv, site = packages
    expected = repair.permission_plan(site, venv)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    calls = []
    chmod = Path.chmod

    def tracked(path, mode, **kwargs):
        calls.append((str(path), mode))
        return chmod(path, mode, **kwargs)

    monkeypatch.setattr(Path, "chmod", tracked)
    manifest, count = repair.repair_permissions(site, venv, tmp_path / "backups")
    assert json.loads(manifest.read_text())["files"] == expected
    assert count == 12
    dependency_calls = [(p, mode) for p, mode in calls if Path(p).is_relative_to(site)]
    assert dependency_calls == [(item["path"], item["after"]) for item in expected]
    assert all(p.read_bytes() == content for p, content in before.items())
    assert not any("unrelated" in p or ".env" in p for p, _ in calls)
    # Idempotent rerun makes a separate backup rather than overwriting the first.
    second, _ = repair.repair_permissions(site, venv, tmp_path / "backups")
    assert second != manifest


@pytest.mark.parametrize("invalid", ["missing_package", "missing_metadata", "duplicate_metadata"])
def test_invalid_installation_fails_before_any_mutation(scripts, packages, tmp_path, invalid):
    repair, _ = scripts
    venv, site = packages
    if invalid == "missing_package":
        (site / "certifi").rename(site / "certifi-missing")
    elif invalid == "missing_metadata":
        (site / "certifi-1.0.dist-info").rename(site / "certifi-missing")
    else:
        (site / "certifi-2.0.dist-info").mkdir()
    with pytest.raises(repair.PermissionRepairError):
        repair.repair_permissions(site, venv, tmp_path / "backups")
    assert not (tmp_path / "backups").exists()


def test_site_packages_must_be_inside_the_virtual_environment(scripts, packages, tmp_path):
    repair, _ = scripts
    _, site = packages
    other = tmp_path / "other-venv"
    other.mkdir()
    with pytest.raises(repair.PermissionRepairError, match="outside"):
        repair.permission_plan(site, other)


def test_linked_entry_is_rejected_before_chmod(scripts, packages, tmp_path, monkeypatch):
    repair, _ = scripts
    venv, site = packages
    target = site / "httpx/__init__.py"
    original = Path.lstat

    def linked(path):
        return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777) if path == target else original(path)

    monkeypatch.setattr(Path, "lstat", linked)
    with pytest.raises(repair.PermissionRepairError, match="linked"):
        repair.repair_permissions(site, venv, tmp_path / "backups")
    assert not (tmp_path / "backups").exists()


def test_hard_linked_entry_is_rejected_before_chmod(scripts, packages, tmp_path, monkeypatch):
    repair, _ = scripts
    venv, site = packages
    target = site / "certifi/__init__.py"
    original = Path.lstat

    def linked(path):
        if path == target:
            return SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_nlink=2)
        return original(path)

    monkeypatch.setattr(Path, "lstat", linked)
    with pytest.raises(repair.PermissionRepairError, match="hard-linked"):
        repair.repair_permissions(site, venv, tmp_path / "backups")
    assert not (tmp_path / "backups").exists()


def test_runtime_check_uses_service_user_isolated_python_and_no_network(scripts, monkeypatch):
    repair, _ = scripts
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        # Execute the actual probe against local packages; any network call fails this test.
        import socket

        def no_network(*args, **kwargs):
            raise AssertionError("Runtime preflight must not contact a provider")

        monkeypatch.setattr(socket, "create_connection", no_network)
        exec(args[-1], {})
        return SimpleNamespace(returncode=0, stdout="AI_DEPENDENCIES_OK\n")

    monkeypatch.setattr(repair.subprocess, "run", fake_run)
    repair.verify_runtime(Path("python"), Path("backend"))
    args, options = calls[0]
    assert args[:7] == ["runuser", "-u", "focusnest", "--", "python", "-I", "-c"]
    assert options["capture_output"] is True


def test_runtime_failure_stops_installation_without_printing_raw_exception(
    scripts, monkeypatch, capsys
):
    repair, _ = scripts
    monkeypatch.setattr(
        repair.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(returncode=1, stdout="", stderr="synthetic private error"),
    )
    with pytest.raises(repair.PermissionRepairError, match="verification failed"):
        repair.verify_runtime(Path("python"), Path("backend"))
    assert "synthetic private" not in str(capsys.readouterr())


def test_installer_limits_umask_override_to_pip_then_repairs_and_checks_runtime(
    scripts, monkeypatch, tmp_path
):
    _, installer = scripts
    calls = []
    monkeypatch.setattr(installer, "run", lambda *a, **kw: calls.append(("run", a, kw)))

    def repair(*args):
        calls.append(("repair", args))
        return tmp_path / "permissions.json", 12

    monkeypatch.setattr(installer, "repair_permissions", repair)
    monkeypatch.setattr(installer, "verify_runtime", lambda *a: calls.append(("verify", a)))
    monkeypatch.setattr(
        installer.os, "umask", lambda _: pytest.fail("Do not change the parent process umask")
    )
    installer.install_dependencies(tmp_path)
    assert [c[0] for c in calls] == ["run", "repair", "run", "verify"]
    assert calls[0][2] == {"umask": 0o022}
    assert calls[0][1][1:5] == ("-m", "pip", "install", "-r")
    assert calls[2][2] == {}


def test_installer_stops_before_success_when_dependency_preflight_fails(
    scripts, monkeypatch, tmp_path
):
    repair, installer = scripts
    calls = []
    monkeypatch.setattr(installer, "run", lambda *a, **kw: calls.append("pip"))
    monkeypatch.setattr(installer, "repair_permissions", lambda *a: (tmp_path / "m.json", 12))

    def unavailable(*args):
        raise repair.PermissionRepairError("TLS unavailable")

    monkeypatch.setattr(installer, "verify_runtime", unavailable)
    with pytest.raises(repair.PermissionRepairError, match="TLS unavailable"):
        installer.install_dependencies(tmp_path)
    assert calls == ["pip", "pip"]
