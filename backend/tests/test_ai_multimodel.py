import json
from uuid import uuid4

import httpx
import pytest
from test_ai import BASE, SECRET, conversation, data, detail, model, send
from test_ai import account as account
from test_auth import context as context

from app.ai.providers import deepseek, get_provider
from app.ai.providers.catalog import validate_endpoint

ENDPOINTS = {
    "deepseek": "https://api.deepseek.com",
    "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "moonshot": "https://api.moonshot.cn/v1",
    "zhipu": "https://open.bigmodel.cn/api/paas/v4",
}


@pytest.mark.parametrize("provider", ENDPOINTS)
def test_each_provider_has_its_own_official_request_options(monkeypatch, provider):
    client_type = httpx.Client
    calls = []

    def handler(request):
        calls.append(request)
        assert str(request.url) == ENDPOINTS[provider] + "/chat/completions"
        body = json.loads(request.content)
        assert body["max_tokens"] == 2048 and "tools" not in body
        if provider == "deepseek":
            assert body["thinking"] == {"type": "disabled"}
        elif provider == "qwen":
            assert body["enable_thinking"] is False and "thinking" not in body
        else:
            assert "enable_thinking" not in body and "thinking" not in body
        return httpx.Response(200, json={"choices": [{"message": {"content": "# Heading"}}]})

    monkeypatch.setattr(
        deepseek.httpx,
        "Client",
        lambda **kwargs: client_type(**kwargs, transport=httpx.MockTransport(handler)),
    )
    result = get_provider(provider).complete(
        {
            "provider": provider,
            "base_url": ENDPOINTS[provider],
            "api_key": SECRET,
            "model": "qwen-plus" if provider == "qwen" else "test",
        },
        [{"role": "user", "content": "hello"}],
    )
    assert result.content == "# Heading" and len(calls) == 1


@pytest.mark.parametrize(
    "url",
    [
        "https://ws_example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "https://ws_example.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/",
    ],
)
def test_qwen_workspace_official_addresses_are_accepted(url):
    assert validate_endpoint("qwen", url) == url.rstrip("/")


@pytest.mark.parametrize(
    "url",
    [
        "https://ws.cn-beijing.maas.aliyuncs.com.evil.test/compatible-mode/v1",
        "https://user:pass@ws.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "https://ws.cn-beijing.maas.aliyuncs.com:443/compatible-mode/v1",
        "https://ws.cn-beijing.maas.aliyuncs.com/compatible-mode/v1?key=secret",
        "https://ws.cn-beijing.maas.aliyuncs.com/compatible-mode/v1#fragment",
        "http://127.0.0.1/compatible-mode/v1",
    ],
)
def test_workspace_endpoint_validation_does_not_expand_network_scope(url):
    with pytest.raises(ValueError):
        validate_endpoint("qwen", url)


def test_cross_vendor_switch_requires_confirmed_target_revision(account):
    client, _, headers, _, provider = account
    old = model(account)
    conv = conversation(account, old)
    data(send(account, conv))
    current = detail(account, conv)["conversation"]
    target = data(
        client.post(
            BASE + "/models",
            headers=headers,
            json={
                "name": "千问",
                "provider": "qwen",
                "model": "qwen-plus",
                "base_url": ENDPOINTS["qwen"],
                "api_key": SECRET,
            },
        ),
        201,
    )
    body = {
        "title": current["title"],
        "config_id": target["id"],
        "expected_revision": current["revision"],
    }
    url = BASE + "/conversations/" + conv["id"]
    result = client.put(url, headers=headers, json=body)
    assert result.status_code == 409 and result.json()["code"] == 40952
    result = client.put(
        url,
        headers=headers,
        json={**body, "confirm_context_transfer": True, "expected_config_revision": str(uuid4())},
    )
    assert result.status_code == 409
    switched = data(
        client.put(
            url,
            headers=headers,
            json={
                **body,
                "confirm_context_transfer": True,
                "expected_config_revision": target["revision"],
            },
        )
    )
    data(send(account, switched, "使用新模型"))
    assert provider.calls[-1][0]["provider"] == "qwen"
    history = detail(account, conv)["messages"]
    assert history[1]["provider"] == "deepseek" and history[-1]["provider"] == "qwen"


def test_saved_config_cannot_silently_change_destination_or_reuse_key(account):
    client, _, headers, _, provider = account
    config = model(account)
    result = client.put(
        BASE + "/models/" + config["id"],
        headers=headers,
        json={
            "name": "改名",
            "provider": "qwen",
            "model": "qwen-plus",
            "base_url": ENDPOINTS["qwen"],
            "expected_revision": config["revision"],
        },
    )
    assert result.status_code == 409 and result.json()["code"] == 40953
    assert data(client.get(BASE + "/models", headers=headers))[0]["provider"] == "deepseek"
    assert not provider.calls


def test_reasoning_only_probe_is_connection_success_but_chat_requires_answer(monkeypatch):
    client_type = httpx.Client
    monkeypatch.setattr(
        deepseek.httpx,
        "Client",
        lambda **kwargs: client_type(
            **kwargs,
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    200,
                    json={
                        "choices": [
                            {"message": {"content": None, "reasoning_content": "private reasoning"}}
                        ]
                    },
                )
            ),
        ),
    )
    config = {"base_url": ENDPOINTS["zhipu"], "model": "test", "api_key": SECRET}
    assert get_provider("zhipu").complete(config, [], test=True).content == "Connection accepted"
    from app.core.exceptions import AppError

    with pytest.raises(AppError) as exc:
        get_provider("zhipu").complete(config, [])
    assert exc.value.code == 50254 and "private reasoning" not in exc.value.message
