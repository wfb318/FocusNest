import importlib.util
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.ai.providers import deepseek
from app.core.exceptions import AppError

CONFIG = {"base_url": "https://api.deepseek.com", "api_key": "synthetic-key", "model": "test"}


def adapter(monkeypatch, handler):
    original = httpx.Client
    monkeypatch.setattr(
        deepseek.httpx,
        "Client",
        lambda **kwargs: original(**kwargs, transport=httpx.MockTransport(handler)),
    )
    return deepseek.DeepSeekProvider()


def test_provider_posts_only_expected_context_and_bounds_output(monkeypatch):
    import json

    def respond(request):
        assert request.url == "https://api.deepseek.com/chat/completions"
        assert request.headers["Authorization"] == "Bearer synthetic-key"
        body = json.loads(request.content)
        assert body["messages"] == [{"role": "user", "content": "hello"}]
        assert body["max_tokens"] == 2048 and "tools" not in body
        assert body["thinking"] == {"type": "disabled"}
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "response"}, "finish_reason": "length"}],
                "model": "actual",
                "usage": {"prompt_tokens": 2},
            },
        )

    reply = adapter(monkeypatch, respond).complete(CONFIG, [{"role": "user", "content": "hello"}])
    assert reply.content == "response" and reply.model == "actual" and reply.length_limited


@pytest.mark.parametrize(
    "status,code", [(401, 50251), (402, 50252), (429, 50253), (302, 50250), (500, 50250)]
)
def test_provider_does_not_echo_errors_or_follow_redirects(monkeypatch, status, code):
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(
            status, text="private key upstream text", headers={"Location": "https://untrusted.test"}
        )

    provider = adapter(monkeypatch, respond)
    with pytest.raises(AppError) as exc:
        provider.complete(CONFIG, [])
    assert exc.value.code == code and "private" not in str(exc.value.message)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "body",
    [
        b"not-json",
        b" " * (256 * 1024 + 1),
        b'{"choices":[{"message":{"content":"", "reasoning_content":"private"}}]}',
        b'{"choices":[{"message":{"content":"hi","tool_calls":[{}]}}]}',
        b'{"choices":[{"message":{"content":"hi"}}],"usage":{"prompt_tokens":-1}}',
    ],
    ids=["invalid-json", "oversized", "empty-answer", "tool-response", "invalid-usage"],
)
def test_provider_rejects_malformed_oversized_or_tool_response(monkeypatch, body):
    provider = adapter(monkeypatch, lambda request: httpx.Response(200, content=body))
    with pytest.raises(AppError) as exc:
        provider.complete(CONFIG, [])
    assert exc.value.code == (50254 if b'reasoning_content' in body else 50250)


def test_provider_timeout_is_not_retried(monkeypatch):
    calls = []

    def timeout(request):
        calls.append(request)
        raise httpx.ReadTimeout("synthetic-key private", request=request)

    provider = adapter(monkeypatch, timeout)
    with pytest.raises(AppError) as exc:
        provider.complete(CONFIG, [])
    assert exc.value.code == 50450 and len(calls) == 1


def test_ai_migration_preserves_users_and_refuses_dropping_saved_data():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(sa.text("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY)"))
        connection.execute(sa.text("INSERT INTO users VALUES ('existing')"))
        path = Path(__file__).resolve().parents[1] / "alembic/versions/0021_ai_chat.py"
        spec = importlib.util.spec_from_file_location("ai_migration_test", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.op = Operations(MigrationContext.configure(connection))
        module.upgrade()
        for table in ("ai_model_configs", "ai_conversations", "ai_messages", "ai_runs"):
            assert connection.scalar(sa.text(f"SELECT COUNT(*) FROM {table}")) == 0
        connection.execute(
            sa.text(
                "INSERT INTO ai_model_configs "
                "(id,user_id,revision,encrypted_payload,created_at,updated_at) VALUES "
                "('model','existing','revision','ciphertext',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"
            )
        )
        with pytest.raises(RuntimeError, match="Back up"):
            module.downgrade()
        assert connection.scalar(sa.text("SELECT COUNT(*) FROM ai_model_configs")) == 1
        connection.execute(sa.text("DELETE FROM ai_model_configs"))
        module.downgrade()
        assert connection.scalar(sa.text("SELECT COUNT(*) FROM users")) == 1
        assert not any(name.startswith("ai_") for name in sa.inspect(connection).get_table_names())
    engine.dispose()
