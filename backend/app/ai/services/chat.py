import json
from datetime import timedelta, timezone
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.providers import get_provider
from app.core.config import get_settings
from app.core.content_crypto import ContentContext, get_content_crypto, invalid_ciphertext
from app.core.exceptions import AppError
from app.models.ai import AIConversation, AIMessage, AIModelConfig, AIRun
from app.models.user import User, utcnow
from app.repositories.focus import lock_user

SYSTEM = (
    "你是 FocusNest 的普通聊天助手。仅根据用户在本次聊天中提供的信息回答。"
    "当前未接入任何工作区工具，无法读取或修改站内任务、日记、笔记、灵感或文档。"
    "不要声称已经执行网站操作。"
    "回复面向阅读展示，可使用简洁的标题、列表、表格或代码块。"
    "不要把整段回答包在 markdown/md 代码围栏中，除非用户明确要求 Markdown 源码。"
)


def allowed(user: User) -> bool:
    # Routes require CurrentUser before reaching this feature-switch check.
    return get_settings().ai_enabled


def require_access(user: User):
    if not allowed(user):
        raise AppError(403, 40350, "AI is disabled for this installation")


def seal(row, kind: str, body: dict):
    row.revision = str(uuid4())
    row.encrypted_payload = get_content_crypto().encrypt(
        json.dumps(body, ensure_ascii=False).encode(),
        ContentContext(row.user_id, kind, row.id, "payload", row.revision),
    )


def unseal(row, kind: str) -> dict:
    raw = get_content_crypto().decrypt(
        row.encrypted_payload,
        ContentContext(row.user_id, kind, row.id, "payload", row.revision),
    )
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except (ValueError, UnicodeError):
        raise invalid_ciphertext() from None


def iso(value):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None


def owned(db, cls, user, item_id):
    row = db.scalar(select(cls).where(cls.id == str(item_id), cls.user_id == user.id))
    if row is None:
        raise AppError(404, 40450, "AI resource not found")
    return row


def version(row, expected):
    if row.revision != str(expected):
        raise AppError(409, 40950, "AI resource changed; reload before retrying")


def expire_runs(db, user):
    for run in db.scalars(
        select(AIRun).where(
            AIRun.user_id == user.id, AIRun.status == "pending", AIRun.lease_until <= utcnow()
        )
    ):
        run.status = "unknown"
        run.error_code = 50450
        run.active_user_id = None
        run.finished_at = utcnow()


def idle(db, user):
    expire_runs(db, user)
    db.flush()
    if db.scalar(select(AIRun.id).where(AIRun.active_user_id == user.id)):
        raise AppError(409, 40951, "An AI request is already running; refresh to check it")


def model_read(row):
    data = unseal(row, "ai_model")
    return {
        **{k: data[k] for k in ("name", "provider", "base_url", "model")},
        "id": row.id,
        "revision": row.revision,
        "key_configured": True,
    }


def list_models(db, user):
    return [
        model_read(row)
        for row in db.scalars(
            select(AIModelConfig)
            .where(AIModelConfig.user_id == user.id)
            .order_by(AIModelConfig.created_at, AIModelConfig.id)
        )
    ]


def save_model(db, user, payload, item_id=None):
    lock_user(db, user.id)
    idle(db, user)
    if item_id:
        row = owned(db, AIModelConfig, user, item_id)
        version(row, payload.expected_revision)
        body = unseal(row, "ai_model")
        if (body["provider"], body["base_url"]) != (payload.provider, payload.base_url):
            raise AppError(409, 40953, "Create a new configuration to change provider or endpoint")
    else:
        if (
            db.scalar(
                select(func.count())
                .select_from(AIModelConfig)
                .where(AIModelConfig.user_id == user.id)
            )
            >= 20
        ):
            raise AppError(422, 42250, "At most 20 model configurations")
        row = AIModelConfig(id=str(uuid4()), user_id=user.id)
        body = {}
        db.add(row)
    body.update(payload.model_dump(exclude={"api_key", "expected_revision"}))
    if payload.api_key is not None:
        body["api_key"] = payload.api_key.get_secret_value()
    seal(row, "ai_model", body)
    row.updated_at = utcnow()
    db.flush()
    result = model_read(row)
    db.commit()
    return result


def delete_model(db, user, item_id, expected):
    lock_user(db, user.id)
    idle(db, user)
    row = owned(db, AIModelConfig, user, item_id)
    version(row, expected)
    # Keep every historical message, but force a deliberate model selection next time.
    for conv in db.scalars(
        select(AIConversation).where(
            AIConversation.user_id == user.id, AIConversation.config_id == row.id
        )
    ):
        title = unseal(conv, "ai_conversation")
        conv.config_id = None
        seal(conv, "ai_conversation", title)
        conv.updated_at = utcnow()
    db.delete(row)
    db.commit()


def conversation_read(row):
    return {
        "id": row.id,
        "title": unseal(row, "ai_conversation")["title"],
        "config_id": row.config_id,
        "revision": row.revision,
        "created_at": iso(row.created_at),
        "updated_at": iso(row.updated_at),
    }


def list_conversations(db, user, page=1):
    condition = AIConversation.user_id == user.id
    total = db.scalar(select(func.count()).select_from(AIConversation).where(condition))
    rows = db.scalars(
        select(AIConversation)
        .where(condition)
        .order_by(AIConversation.updated_at.desc(), AIConversation.id.desc())
        .offset((page - 1) * 30)
        .limit(30)
    )
    return {"items": [conversation_read(row) for row in rows], "total": total}


def save_conversation(db, user, payload, item_id=None):
    lock_user(db, user.id)
    idle(db, user)
    config = owned(db, AIModelConfig, user, payload.config_id)
    config_body = unseal(config, "ai_model")
    destination = {k: config_body[k] for k in ("provider", "base_url")}
    if item_id:
        row = owned(db, AIConversation, user, item_id)
        version(row, payload.expected_revision)
        previous = unseal(row, "ai_conversation").get("destination")
        if previous is None and row.config_id:
            old = owned(db, AIModelConfig, user, row.config_id)
            old_body = unseal(old, "ai_model")
            previous = {k: old_body[k] for k in ("provider", "base_url")}
        if row.next_sequence > 1 and previous != destination:
            if (
                not payload.confirm_context_transfer
                or str(payload.expected_config_revision) != config.revision
            ):
                raise AppError(
                    409, 40952, "Confirm transfer of selected chat context to new provider"
                )
    else:
        if (
            db.scalar(
                select(func.count())
                .select_from(AIConversation)
                .where(AIConversation.user_id == user.id)
            )
            >= 200
        ):
            raise AppError(422, 42250, "At most 200 conversations")
        row = AIConversation(id=str(uuid4()), user_id=user.id)
        db.add(row)
    row.config_id = config.id
    seal(row, "ai_conversation", {"title": payload.title, "destination": destination})
    row.updated_at = utcnow()
    db.flush()
    result = conversation_read(row)
    db.commit()
    return result


def delete_conversation(db, user, item_id, expected):
    lock_user(db, user.id)
    idle(db, user)
    row = owned(db, AIConversation, user, item_id)
    version(row, expected)
    db.delete(row)
    db.commit()


def message_read(row, run):
    return {
        **unseal(row, "ai_message"),
        "id": row.id,
        "role": row.role,
        "sequence": row.sequence,
        "created_at": iso(row.created_at),
        "run_id": row.run_id,
        "status": run.status,
        "error_code": run.error_code,
        "context_truncated": run.context_truncated,
    }


def detail(db, user, item_id, before=None):
    lock_user(db, user.id)
    expire_runs(db, user)
    conv = owned(db, AIConversation, user, item_id)
    condition = [AIMessage.conversation_id == conv.id, AIMessage.user_id == user.id]
    if before is not None:
        condition.append(AIMessage.sequence < before)
    rows = list(
        db.execute(
            select(AIMessage, AIRun)
            .join(AIRun, AIMessage.run_id == AIRun.id)
            .where(*condition)
            .order_by(AIMessage.sequence.desc())
            .limit(51)
        )
    )
    result = {
        "conversation": conversation_read(conv),
        "messages": [message_read(row, run) for row, run in reversed(rows[:50])],
        "has_older": len(rows) > 50,
    }
    db.commit()
    return result


def context(db, user, conv):
    rows = list(
        db.execute(
            select(AIMessage, AIRun)
            .join(AIRun, AIMessage.run_id == AIRun.id)
            .where(
                AIMessage.conversation_id == conv.id,
                AIMessage.user_id == user.id,
                AIRun.status == "completed",
            )
            .order_by(AIMessage.sequence.desc())
            .limit(42)
        )
    )
    pairs, size = [], 0
    for i in range(0, len(rows) - 1, 2):
        assistant, question = rows[i][0], rows[i + 1][0]
        if assistant.role != "assistant" or question.role != "user":
            raise AppError(409, 40950, "Conversation history requires reload")
        a, q = unseal(assistant, "ai_message"), unseal(question, "ai_message")
        length = len(a["content"]) + len(q["content"])
        if size + length > 12000 or len(pairs) >= 10:
            break
        pairs.append(
            [
                {"role": "user", "content": q["content"]},
                {"role": "assistant", "content": a["content"]},
            ]
        )
        size += length
    truncated = len(rows) > 2 * len(pairs)
    return [{"role": "system", "content": SYSTEM}] + [
        message for pair in reversed(pairs) for message in pair
    ], truncated


def reserve(db, user, request_id, kind, config, conv=None):
    now = utcnow()
    idle(db, user)
    if (
        db.scalar(
            select(func.count())
            .select_from(AIRun)
            .where(AIRun.user_id == user.id, AIRun.created_at > now - timedelta(minutes=1))
        )
        >= 6
    ):
        raise AppError(429, 42950, "At most 6 AI calls per minute")
    if (
        db.scalar(
            select(func.count())
            .select_from(AIRun)
            .where(AIRun.user_id == user.id, AIRun.created_at > now - timedelta(hours=24))
        )
        >= 200
    ):
        raise AppError(429, 42950, "At most 200 AI calls per rolling day")
    run = AIRun(
        id=str(request_id),
        user_id=user.id,
        kind=kind,
        config_id=config.id,
        config_revision=config.revision,
        status="pending",
        active_user_id=user.id,
        conversation_id=conv.id if conv else None,
        created_at=now,
        lease_until=now + timedelta(minutes=3),
    )
    db.add(run)
    return run


def run_result(run):
    return {
        "request_id": run.id,
        "status": run.status,
        "error_code": run.error_code,
        "context_truncated": run.context_truncated,
        "prompt_tokens": run.prompt_tokens,
        "completion_tokens": run.completion_tokens,
    }


def request_status(db, user, request_id):
    lock_user(db, user.id)
    expire_runs(db, user)
    run = owned(db, AIRun, user, request_id)
    result = run_result(run)
    db.commit()
    return result


def execute(db, user, run_id, config, messages, question_id=None):
    # No database lock or transaction is held during the external network call.
    user_id = user.id
    failure, reply = None, None
    try:
        reply = get_provider(config["provider"]).complete(
            config, messages, test=question_id is None
        )
    except AppError as exc:
        failure = exc.code
    except Exception:
        # Never expose upstream errors which might include credentials or prompts.
        failure = 50250
    db.expire_all()
    lock_user(db, user_id)
    run = owned(db, AIRun, user, run_id)
    if run.status != "pending":
        result = run_result(run)
        db.commit()
        return result
    if run.lease_until <= utcnow():
        failure = 50450
    run.active_user_id = None
    run.finished_at = utcnow()
    run.status = "failed" if failure else "completed"
    run.error_code = failure
    if reply and not failure:
        run.prompt_tokens, run.completion_tokens = reply.prompt_tokens, reply.completion_tokens
        if question_id:
            question = owned(db, AIMessage, user, question_id)
            answer = AIMessage(
                id=str(uuid4()),
                user_id=user_id,
                conversation_id=question.conversation_id,
                run_id=run.id,
                sequence=question.sequence + 1,
                role="assistant",
            )
            seal(
                answer,
                "ai_message",
                {
                    "content": reply.content,
                    "model": reply.model,
                    "config_name": config["name"],
                    "provider": config["provider"],
                    "length_limited": reply.length_limited,
                },
            )
            db.add(answer)
    result = run_result(run)
    db.commit()
    return result


def send(db: Session, user: User, item_id, payload):
    lock_user(db, user.id)
    conv = owned(db, AIConversation, user, item_id)
    old = db.get(AIRun, str(payload.request_id))
    if old:
        if old.user_id != user.id or old.conversation_id != conv.id or old.kind != "chat":
            raise AppError(409, 40950, "Request identifier already used")
        previous = db.scalar(
            select(AIMessage).where(AIMessage.run_id == old.id, AIMessage.role == "user")
        )
        if previous is None or unseal(previous, "ai_message")["content"] != payload.content:
            raise AppError(409, 40950, "Request parameters changed")
        expire_runs(db, user)
        result = run_result(old)
        db.commit()
        return result
    version(conv, payload.expected_revision)
    config_row = owned(db, AIModelConfig, user, conv.config_id)
    config = unseal(config_row, "ai_model")
    if conv.next_sequence > 1000:
        raise AppError(422, 42250, "Conversation is full; create a new chat")
    messages, truncated = context(db, user, conv)
    messages.append({"role": "user", "content": payload.content})
    run = reserve(db, user, payload.request_id, "chat", config_row, conv)
    run.context_truncated = truncated
    db.flush()
    question = AIMessage(
        id=str(uuid4()),
        user_id=user.id,
        conversation_id=conv.id,
        run_id=run.id,
        sequence=conv.next_sequence,
        role="user",
    )
    seal(question, "ai_message", {"content": payload.content})
    db.add(question)
    title = unseal(conv, "ai_conversation")
    seal(conv, "ai_conversation", title)
    conv.next_sequence += 2
    conv.updated_at = utcnow()
    run_id, question_id = run.id, question.id
    db.commit()
    return execute(db, user, run_id, config, messages, question_id)


def test_connection(db, user, config_id, payload):
    lock_user(db, user.id)
    row = owned(db, AIModelConfig, user, config_id)
    old = db.get(AIRun, str(payload.request_id))
    if old:
        if (
            old.user_id != user.id
            or old.kind != "test"
            or old.config_id != row.id
            or old.config_revision != str(payload.expected_revision)
        ):
            raise AppError(409, 40950, "Request identifier already used")
        expire_runs(db, user)
        result = run_result(old)
        db.commit()
        return result
    version(row, payload.expected_revision)
    config = unseal(row, "ai_model")
    run = reserve(db, user, payload.request_id, "test", row)
    run_id = run.id
    db.commit()
    return execute(db, user, run_id, config, [{"role": "user", "content": "Reply OK."}])
