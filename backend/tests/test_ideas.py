from datetime import datetime, timedelta

import pytest
from sqlalchemy import update
from test_auth import bearer, login, registration
from test_auth import context as context

from app.models.user import User
from app.services import ideas

BASE = "/api/v1/ideas"


@pytest.fixture
def account(context):
    client, connection = context
    payload, user = registration(client)
    return client, connection, bearer(login(client, payload)), user


def create(client, headers, content="给自己做一个灵感收集站\n保留这个念头。"):
    result = client.post(BASE, headers=headers, json={"content": content})
    assert result.status_code == 201, result.text
    assert result.headers["cache-control"] == "no-store"
    return result.json()["data"]


def listing(client, headers, **params):
    result = client.get(BASE, headers=headers, params=params)
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "no-store"
    return result.json()["data"]


def test_lifecycle_preserves_creation_time_and_rejects_stale_writes(account):
    client, _, headers, _ = account
    item = create(client, headers)
    url = BASE + "/" + item["id"]
    assert item["pinned"] is False and "user_id" not in item
    assert item["created_at"].endswith("+00:00")
    assert client.get(url, headers=headers).json()["data"] == item
    edited = client.put(
        url,
        headers=headers,
        json={"content": "  新想法 🐦\n下一行  ", "expected_revision": item["revision"]},
    )
    assert edited.status_code == 200
    changed = edited.json()["data"]
    assert changed["content"] == "  新想法 🐦\n下一行  "
    assert changed["created_at"] == item["created_at"]
    assert changed["revision"] != item["revision"]
    for method, suffix, payload in (
        ("put", "", {"content": "stale"}),
        ("patch", "/pin", {"pinned": True}),
    ):
        result = getattr(client, method)(
            url + suffix,
            headers=headers,
            json={**payload, "expected_revision": item["revision"]},
        )
        assert result.status_code == 409 and result.json()["code"] == 40941
    assert (
        client.delete(url, headers=headers, params={"revision": item["revision"]}).status_code
        == 409
    )
    pinned = client.patch(
        url + "/pin",
        headers=headers,
        json={"pinned": True, "expected_revision": changed["revision"]},
    ).json()["data"]
    repeated = client.patch(
        url + "/pin",
        headers=headers,
        json={"pinned": True, "expected_revision": pinned["revision"]},
    ).json()["data"]
    assert repeated == pinned
    assert (
        client.delete(url, headers=headers, params={"revision": pinned["revision"]}).status_code
        == 200
    )
    assert client.get(url, headers=headers).status_code == 404
    assert listing(client, headers)["total"] == 0


def test_owner_isolation_applies_to_admins_and_all_actions(account):
    client, connection, headers, _ = account
    item = create(client, headers)
    payload, other = registration(client)
    connection.execute(update(User).where(User.id == other["id"]).values(role="admin"))
    other_headers = bearer(login(client, payload))
    url = BASE + "/" + item["id"]
    assert listing(client, other_headers)["total"] == 0
    for target in (url, BASE + "/missing"):
        assert client.get(target, headers=other_headers).status_code == 404
        assert (
            client.put(
                target,
                headers=other_headers,
                json={"content": "foreign", "expected_revision": item["revision"]},
            ).status_code
            == 404
        )
        assert (
            client.patch(
                target + "/pin",
                headers=other_headers,
                json={"pinned": True, "expected_revision": item["revision"]},
            ).status_code
            == 404
        )
        assert (
            client.delete(
                target,
                headers=other_headers,
                params={"revision": item["revision"]},
            ).status_code
            == 404
        )
    assert client.get(url, headers=headers).json()["data"] == item
    for method, path, kwargs in (
        ("get", BASE, {}),
        ("post", BASE, {"json": {"content": "anonymous"}}),
        ("get", url, {}),
        ("put", url, {"json": {"content": "anonymous", "expected_revision": item["revision"]}}),
        ("patch", url + "/pin", {"json": {"pinned": True, "expected_revision": item["revision"]}}),
        ("delete", url, {"params": {"revision": item["revision"]}}),
    ):
        result = getattr(client, method)(path, **kwargs)
        assert result.status_code == 401
        assert result.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "payload",
    [
        {"content": ""},
        {"content": " \n "},
        {"content": None},
        {"content": "x" * 10001},
        {"content": 123},
        {"content": "valid", "user_id": "foreign"},
        {"content": "valid", "pinned": True},
        {"content": "valid", "created_at": "2026-01-01"},
    ],
)
def test_invalid_and_protected_creation_fields(account, payload):
    client, _, headers, _ = account
    result = client.post(BASE, headers=headers, json=payload)
    assert result.status_code == 422
    assert listing(client, headers)["total"] == 0


def test_literal_search_pinned_order_pagination_and_query_validation(account, monkeypatch):
    client, _, headers, _ = account
    now = datetime(2026, 12, 3, 1)
    created = []
    for index, text in enumerate(("alpha %_! /", "ALPHA beta", "中文想法")):
        monkeypatch.setattr(ideas, "utcnow", lambda: now + timedelta(seconds=index))
        created.append(create(client, headers, text))
    oldest = created[0]
    client.patch(
        BASE + "/" + oldest["id"] + "/pin",
        headers=headers,
        json={"pinned": True, "expected_revision": oldest["revision"]},
    )
    assert [row["id"] for row in listing(client, headers)["items"]] == [
        oldest["id"],
        created[2]["id"],
        created[1]["id"],
    ]
    assert listing(client, headers, q="alpha")["total"] == 2
    for q in ("%", "_", "!", "/"):
        result = listing(client, headers, q=q)
        assert result["total"] == 1 and result["items"][0]["id"] == oldest["id"]
    assert listing(client, headers, q="中文")["total"] == 1
    assert listing(client, headers, q="' OR 1=1 --")["total"] == 0
    first = listing(client, headers, page_size=1)
    second = listing(client, headers, page_size=1, page=2)
    assert first["total"] == second["total"] == 3
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert listing(client, headers, page=99)["items"] == []
    for params in ({"page": 0}, {"page_size": 101}, {"q": "x" * 101}):
        assert client.get(BASE, headers=headers, params=params).status_code == 422
    url = BASE + "/" + oldest["id"]
    assert (
        client.patch(
            url + "/pin",
            headers=headers,
            json={"pinned": "false", "expected_revision": oldest["revision"]},
        ).status_code
        == 422
    )
    assert client.delete(url, headers=headers).status_code == 422
