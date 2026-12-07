import os
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update
from test_auth import bearer, login, registration
from test_auth import context as context

from app.ai.providers.deepseek import Reply
from app.ai.services import chat
from app.core.config import get_settings
from app.core.content_crypto import ContentCrypto
from app.core.content_keyring import ContentKeyring
from app.core.exceptions import AppError
from app.models.ai import AIConversation, AIMessage, AIModelConfig, AIRun
from app.models.user import User, utcnow

BASE = "/api/v1/ai"
SECRET = "synthetic-provider-key-for-tests-only"


class Provider:
    def __init__(self):
        self.calls = []
        self.error = None
        self.hook = None

    def complete(self, config, messages, *, test=False):
        self.calls.append((config, messages, test))
        if self.hook:
            self.hook()
        if self.error:
            raise self.error
        return Reply("只属于当前聊天的回答 <script>bad()</script>", "resolved-model", 32, 12)


@pytest.fixture
def account(context, monkeypatch):
    client, connection = context
    payload, user = registration(client)
    monkeypatch.setattr(get_settings(), "ai_enabled", True)
    crypto = ContentCrypto(ContentKeyring("ai-test", {"ai-test": os.urandom(32)}))
    monkeypatch.setattr(chat, "get_content_crypto", lambda: crypto)
    from app.api.v1.endpoints import ai

    monkeypatch.setattr(ai, "get_content_crypto", lambda: crypto)
    provider = Provider()
    monkeypatch.setattr(chat, "get_provider", lambda *args: provider)
    return client, connection, bearer(login(client, payload)), user, provider


def data(response, expected=200):
    assert response.status_code == expected, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()["data"]


def model(account, name="我的 DeepSeek"):
    client, _, headers, _, _ = account
    result = data(
        client.post(
            BASE + "/models",
            headers=headers,
            json={
                "name": name,
                "model": "deepseek-flash",
                "api_key": SECRET,
            },
        ),
        201,
    )
    assert "api_key" not in result and SECRET not in str(result)
    return result


def conversation(account, config=None):
    client, _, headers, _, _ = account
    config = config or model(account)
    return data(
        client.post(
            BASE + "/conversations",
            headers=headers,
            json={"config_id": config["id"], "title": "私密测试标题"},
        ),
        201,
    )


def detail(account, conv):
    client, _, headers, _, _ = account
    return data(client.get(BASE + "/conversations/" + conv["id"], headers=headers))


def send(account, conv, content="一个私密测试问题", request_id=None):
    client, _, headers, _, _ = account
    payload = {
        "content": content,
        "expected_revision": conv["revision"],
        "request_id": request_id or str(uuid4()),
    }
    return client.post(
        BASE + "/conversations/" + conv["id"] + "/messages", headers=headers, json=payload
    )


def test_lifecycle_encryption_model_switch_and_history(account):
    client, connection, headers, _, provider = account
    config = model(account)
    conv = conversation(account, config)
    result = data(send(account, conv))
    assert result["status"] == "completed" and result["prompt_tokens"] == 32
    history = detail(account, conv)
    assert [m["role"] for m in history["messages"]] == ["user", "assistant"]
    assert history["messages"][1]["model"] == "resolved-model"
    assert history["messages"][1]["config_name"] == config["name"]
    assert history["conversation"]["revision"] != conv["revision"]
    tables = (
        (AIModelConfig, SECRET),
        (AIConversation, "私密测试标题"),
        (AIMessage, "一个私密测试问题"),
    )
    for cls, private in tables:
        for stored in connection.execute(
            select(cls.__table__).where(cls.user_id == account[3]["id"])
        ).mappings():
            assert private not in str(stored)
            assert '"ciphertext"' in stored["encrypted_payload"]
    other = model(account, "第二个模型")
    current = history["conversation"]
    switched = data(
        client.put(
            BASE + "/conversations/" + conv["id"],
            headers=headers,
            json={
                "title": "重命名的聊天",
                "config_id": other["id"],
                "expected_revision": current["revision"],
            },
        )
    )
    assert switched["config_id"] == other["id"]
    assert data(send(account, switched, "第二轮"))["status"] == "completed"
    assert len(provider.calls[1][1]) == 4
    assert provider.calls[1][0]["name"] == "第二个模型"
    assert detail(account, conv)["messages"][1]["config_name"] == config["name"]
    assert data(client.get(BASE + "/conversations", headers=headers))["total"] == 1


def test_config_edit_retains_key_and_never_returns_it(account):
    client, _, headers, _, provider = account
    config = model(account)
    edited = data(
        client.put(
            BASE + "/models/" + config["id"],
            headers=headers,
            json={
                "name": "updated",
                "model": "deepseek-v4-pro",
                "expected_revision": config["revision"],
            },
        )
    )
    assert edited["revision"] != config["revision"]
    request_id = str(uuid4())
    result = data(
        client.post(
            BASE + "/models/" + config["id"] + "/test",
            headers=headers,
            json={"request_id": request_id, "expected_revision": edited["revision"]},
        )
    )
    assert result["status"] == "completed"
    assert provider.calls[0][0]["api_key"] == SECRET and provider.calls[0][2] is True
    assert SECRET not in client.get(BASE + "/models", headers=headers).text
    assert data(client.get(BASE + "/requests/" + request_id, headers=headers)) == result


def test_isolated_accounts_and_admin_cannot_read_other_resources(account, monkeypatch):
    client, connection, headers, user, provider = account
    config = model(account)
    conv = conversation(account, config)
    run = data(send(account, conv))
    payload, other = registration(client)
    connection.execute(update(User).where(User.id == other["id"]).values(role="admin"))
    other_headers = bearer(login(client, payload))
    assert data(client.get(BASE + "/models", headers=other_headers)) == []
    assert data(client.get(BASE + "/conversations", headers=other_headers))["total"] == 0
    for path in ("/conversations/" + conv["id"], "/requests/" + run["request_id"]):
        assert client.get(BASE + path, headers=other_headers).status_code == 404
    assert (
        client.delete(
            BASE + "/models/" + config["id"],
            headers=other_headers,
            params={"revision": config["revision"]},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            BASE + "/conversations/" + conv["id"],
            headers=other_headers,
            params={"revision": conv["revision"]},
        ).status_code
        == 404
    )
    assert (
        client.post(
            BASE + "/conversations", headers=other_headers, json={"config_id": config["id"]}
        ).status_code
        == 404
    )
    assert len(provider.calls) == 1


def test_global_feature_switch_and_authentication(account, monkeypatch):
    client, _, headers, _, _ = account
    assert client.get(BASE + "/models").status_code == 401
    assert data(client.get(BASE + "/status", headers=headers))["enabled"] is True
    assert data(client.get(BASE + "/models", headers=headers)) == []
    monkeypatch.setattr(get_settings(), "ai_enabled", False)
    assert data(client.get(BASE + "/status", headers=headers))["enabled"] is False
    assert client.get(BASE + "/models", headers=headers).status_code == 403
    assert (
        client.post(
            BASE + "/conversations", headers=headers, json={"config_id": str(uuid4())}
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("base_url", "http://127.0.0.1"),
        ("base_url", "https://api.deepseek.com.evil.test"),
        ("base_url", "https://user:pass@api.deepseek.com"),
        ("base_url", "https://api.deepseek.com/?key=private"),
        ("base_url", "https://169.254.169.254"),
        ("model", "bad\nmodel"),
        ("name", "  "),
        ("api_key", "key\ninvalid"),
        ("provider", "arbitrary"),
        ("user_id", "foreign"),
    ],
)
def test_validation_rejects_unsafe_endpoints_and_private_errors(account, field, value):
    client, _, headers, _, provider = account
    result = client.post(
        BASE + "/models",
        headers=headers,
        json={
            "name": "test",
            "model": "deepseek-flash",
            "api_key": SECRET,
            field: value,
        },
    )
    assert result.status_code == 422 and SECRET not in result.text and value not in result.text
    assert not provider.calls


def test_idempotency_and_stale_revision(account):
    client, _, headers, _, provider = account
    conv = conversation(account)
    request_id = str(uuid4())
    first = data(send(account, conv, request_id=request_id))
    assert data(send(account, conv, request_id=request_id)) == first
    assert len(provider.calls) == 1
    assert send(account, conv).status_code == 409
    assert send(account, conv, "changed", request_id=request_id).status_code == 409
    assert len(provider.calls) == 1
    assert len(detail(account, conv)["messages"]) == 2
    assert (
        data(client.get(BASE + "/requests/" + request_id, headers=headers))["status"] == "completed"
    )


def test_active_request_blocks_second_call_without_network_retry(account):
    client, _, headers, _, provider = account
    conv = conversation(account)
    current_id = str(uuid4())

    def during_network():
        current = detail(account, conv)
        replay = data(send(account, conv, request_id=current_id))
        assert replay["status"] == "pending"
        assert send(account, current["conversation"], "another").status_code == 409
        assert (
            client.delete(
                BASE + "/conversations/" + conv["id"],
                headers=headers,
                params={"revision": current["conversation"]["revision"]},
            ).status_code
            == 409
        )

    provider.hook = during_network
    assert data(send(account, conv, request_id=current_id))["status"] == "completed"
    assert len(provider.calls) == 1


def test_failures_are_saved_no_automatic_retry_and_not_context(account):
    _, _, _, _, provider = account
    conv = conversation(account)
    request_id = str(uuid4())
    provider.error = AppError(502, 50251, "DO NOT LEAK " + SECRET)
    result = data(send(account, conv, request_id=request_id))
    assert result["status"] == "failed" and result["error_code"] == 50251
    assert SECRET not in str(result)
    assert data(send(account, conv, request_id=request_id)) == result
    assert len(provider.calls) == 1
    provider.error = None
    current = detail(account, conv)
    assert current["messages"][0]["status"] == "failed"
    assert data(send(account, current["conversation"], "重新提问"))["status"] == "completed"
    assert len(provider.calls[-1][1]) == 2


def test_interrupted_run_expires_as_unknown_without_reissuing(account):
    client, connection, headers, _, provider = account
    conv = conversation(account)

    def expire():
        connection.execute(
            update(AIRun)
            .where(AIRun.status == "pending")
            .values(lease_until=utcnow() - timedelta(seconds=1))
        )

    provider.hook = expire
    result = data(send(account, conv))
    assert result["status"] == "failed" and result["error_code"] == 50450
    # Simulate a process crash after reservation and before finalization.
    connection.execute(
        update(AIRun)
        .where(AIRun.id == result["request_id"])
        .values(status="pending", active_user_id=account[3]["id"])
    )
    status = data(client.get(BASE + "/requests/" + result["request_id"], headers=headers))
    assert status["status"] == "unknown" and len(provider.calls) == 1


def test_delete_model_preserves_history_and_delete_chat_removes_messages(account):
    client, connection, headers, _, _ = account
    config = model(account)
    conv = conversation(account, config)
    data(send(account, conv))
    assert (
        client.delete(
            BASE + "/models/" + config["id"],
            headers=headers,
            params={"revision": config["revision"]},
        ).status_code
        == 200
    )
    history = detail(account, conv)
    assert history["conversation"]["config_id"] is None and len(history["messages"]) == 2
    assert send(account, history["conversation"]).status_code == 404
    assert (
        client.delete(
            BASE + "/conversations/" + conv["id"],
            headers=headers,
            params={"revision": history["conversation"]["revision"]},
        ).status_code
        == 200
    )
    assert not connection.execute(
        select(AIMessage.id).where(AIMessage.user_id == account[3]["id"])
    ).all()
    # Usage records remain to prevent bypassing the daily limit by deleting chats.
    assert (
        len(connection.execute(select(AIRun.id).where(AIRun.user_id == account[3]["id"])).all())
        == 1
    )


def test_context_excludes_other_chats_and_has_character_budget(account):
    _, _, _, _, provider = account
    config = model(account)
    first, second = conversation(account, config), conversation(account, config)
    data(send(account, first, "ONLY_FIRST"))
    data(send(account, second, "ONLY_SECOND"))
    assert "ONLY_FIRST" not in str(provider.calls[-1][1])
    for _ in range(3):
        data(send(account, detail(account, second)["conversation"], "字" * 4000))
    result = data(send(account, detail(account, second)["conversation"], "final"))
    assert result["context_truncated"] is True
    assert len(str(provider.calls[-1][1])) < 16000


def test_rate_limits_include_connection_tests(account):
    client, _, headers, _, provider = account
    config = model(account)
    for _ in range(6):
        assert (
            client.post(
                BASE + "/models/" + config["id"] + "/test",
                headers=headers,
                json={"request_id": str(uuid4()), "expected_revision": config["revision"]},
            ).status_code
            == 200
        )
    assert (
        client.post(
            BASE + "/models/" + config["id"] + "/test",
            headers=headers,
            json={"request_id": str(uuid4()), "expected_revision": config["revision"]},
        ).status_code
        == 429
    )
    assert len(provider.calls) == 6


def test_missing_key_fails_closed_without_plaintext_save(account, monkeypatch):
    client, connection, headers, _, _ = account

    def fail():
        raise AppError(503, 50330, "Key unavailable")

    monkeypatch.setattr(chat, "get_content_crypto", fail)
    response = client.post(
        BASE + "/models", headers=headers, json={"name": "test", "model": "test", "api_key": SECRET}
    )
    assert response.status_code == 503 and SECRET not in response.text
    assert not connection.execute(
        select(AIModelConfig.id).where(AIModelConfig.user_id == account[3]["id"])
    ).all()
