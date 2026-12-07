import pytest
from dotenv import dotenv_values
from test_ai import BASE, conversation, data, detail, model, send
from test_ai import account as account
from test_auth import bearer, login, registration
from test_auth import context as context

from app.core.config import Settings, get_settings
from scripts import manage_ai


def other_account(account):
    client, connection, _, _, provider = account
    payload, user = registration(client)
    return client, connection, bearer(login(client, payload)), user, provider


def test_new_registered_user_can_use_only_their_own_key_and_conversations(account):
    client, _, headers, _, provider = account
    first_model = model(account)
    first = conversation(account, first_model)
    data(send(account, first, "first account private input"))
    other = other_account(account)
    other_headers = other[2]
    assert data(client.get(BASE + "/status", headers=other_headers))["enabled"] is True
    assert data(client.get(BASE + "/models", headers=other_headers)) == []
    assert data(client.get(BASE + "/conversations", headers=other_headers))["items"] == []
    # A new account must configure a key; it never inherits the first user's key.
    assert (
        client.post(
            BASE + "/conversations", headers=other_headers, json={"config_id": first_model["id"]}
        ).status_code
        == 404
    )
    second_key = "synthetic-second-account-provider-key"
    second_model = data(
        client.post(
            BASE + "/models",
            headers=other_headers,
            json={
                "name": "second personal model",
                "model": "deepseek-flash",
                "api_key": second_key,
            },
        ),
        201,
    )
    second = conversation(other, second_model)
    data(send(other, second, "second account private input"))
    assert provider.calls[-1][0]["api_key"] == second_key
    assert provider.calls[-2][0]["api_key"] != second_key
    assert "first account private input" not in str(provider.calls[-1][1])
    assert second_key not in client.get(BASE + "/models", headers=other_headers).text
    assert client.get(BASE + "/conversations/" + second["id"], headers=headers).status_code == 404
    assert (
        client.get(BASE + "/conversations/" + first["id"], headers=other_headers).status_code == 404
    )
    assert len(detail(account, first)["messages"]) == 2


def test_call_limits_are_per_account_not_shared_between_users(account):
    first_model = model(account)
    client, _, headers, _, provider = account
    from uuid import uuid4

    for _ in range(6):
        data(
            client.post(
                BASE + "/models/" + first_model["id"] + "/test",
                headers=headers,
                json={"request_id": str(uuid4()), "expected_revision": first_model["revision"]},
            )
        )
    assert (
        client.post(
            BASE + "/models/" + first_model["id"] + "/test",
            headers=headers,
            json={"request_id": str(uuid4()), "expected_revision": first_model["revision"]},
        ).status_code
        == 429
    )
    other = other_account(account)
    second = conversation(other)
    assert data(send(other, second))["status"] == "completed"
    assert len(provider.calls) == 7


def test_global_disable_blocks_both_accounts_but_not_login(account, monkeypatch):
    other = other_account(account)
    monkeypatch.setattr(get_settings(), "ai_enabled", False)
    for current in (account, other):
        client, _, headers, _, _ = current
        assert data(client.get(BASE + "/status", headers=headers))["enabled"] is False
        assert client.get(BASE + "/models", headers=headers).status_code == 403
        assert client.get("/api/v1/users/me", headers=headers).status_code == 200
    assert account[0].get(BASE + "/status").status_code == 401


def test_another_account_can_call_while_first_account_is_pending(account):
    first = conversation(account)
    other = other_account(account)
    second = conversation(other)
    provider = account[4]

    def while_pending():
        provider.hook = None
        assert data(send(other, second, "independent request"))["status"] == "completed"

    provider.hook = while_pending
    assert data(send(account, first))["status"] == "completed"
    assert len(provider.calls) == 2


def test_old_allowlist_is_ignored_in_configuration(tmp_path):
    env = tmp_path / "old.env"
    env.write_text(
        'AI_ENABLED=true\nAI_ALLOWED_USER_IDS=["old-single-account"]\n', encoding="utf-8"
    )
    settings = Settings(_env_file=env)
    assert settings.ai_enabled is True
    assert not hasattr(settings, "ai_allowed_user_ids")


def test_management_command_updates_switch_removes_old_list_and_preserves_config(
    tmp_path, monkeypatch, capsys
):
    env = tmp_path / ".env"
    env.write_text(
        'AI_ENABLED=false\nAI_ALLOWED_USER_IDS=["old"]\nMYSQL_PASSWORD=synthetic-config-value\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(manage_ai, "BACKEND_DIR", tmp_path)
    manage_ai.main(["enable"])
    values = dotenv_values(env)
    assert values["AI_ENABLED"] == "true" and "AI_ALLOWED_USER_IDS" not in values
    assert values["MYSQL_PASSWORD"] == "synthetic-config-value"
    output = capsys.readouterr().out
    assert "ALL signed-in" in output and "synthetic-config-value" not in output
    manage_ai.main(["disable"])
    assert dotenv_values(env)["AI_ENABLED"] == "false"


def test_old_account_specific_command_is_rejected_before_changes(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("AI_ENABLED=false\n", encoding="utf-8")
    monkeypatch.setattr(manage_ai, "BACKEND_DIR", tmp_path)
    with pytest.raises(SystemExit) as exc:
        manage_ai.main(["enable", "--account", "old@example.com"])
    assert exc.value.code == 2 and env.read_text(encoding="utf-8") == "AI_ENABLED=false\n"
