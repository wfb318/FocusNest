"""Bounded, non-streaming DeepSeek adapter. No automatic retries or tool execution."""

import json
import time

import httpx

from app.ai.providers.base import Reply
from app.ai.providers.catalog import validate_endpoint
from app.core.exceptions import AppError


class DeepSeekProvider:
    provider = "deepseek"

    def options(self, config: dict) -> dict:
        return {"thinking": {"type": "disabled"}}

    def complete(self, config: dict, messages: list[dict], *, test: bool = False) -> Reply:
        try:
            endpoint = validate_endpoint(self.provider, config["base_url"])
        except ValueError:
            raise AppError(422, 42250, "Unsupported AI endpoint") from None
        try:
            started = time.monotonic()
            with (
                httpx.Client(
                    timeout=httpx.Timeout(40, connect=5), trust_env=False, follow_redirects=False
                ) as client,
                client.stream(
                    "POST",
                    endpoint + "/chat/completions",
                    headers={"Authorization": "Bearer " + config["api_key"]},
                    json={
                        "model": config["model"],
                        "messages": messages,
                        "stream": False,
                        **self.options(config),
                        "max_tokens": 16 if test else 2048,
                    },
                ) as response,
            ):
                codes = {401: 50251, 402: 50252, 429: 50253}
                if response.status_code != 200:
                    raise AppError(502, codes.get(response.status_code, 50250), "AI request failed")
                raw = bytearray()
                for chunk in response.iter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 256 * 1024 or time.monotonic() - started > 65:
                        raise AppError(502, 50250, "AI response exceeded limit")
            data = json.loads(raw)
            choice = data["choices"][0]
            content = choice["message"]["content"]
            # Tools and reasoning fields are neither executed nor stored as answers.
            if choice["message"].get("tool_calls"):
                raise ValueError()
            if not isinstance(content, str) or not content.strip():
                # A short connection probe may spend its tiny budget in reasoning.
                # HTTP 200 plus a valid reasoning response confirms acceptance, not answer quality.
                reasoning = choice["message"].get("reasoning_content")
                if test and isinstance(reasoning, str) and reasoning.strip():
                    content = "Connection accepted"
                else:
                    raise AppError(502, 50254, "The model returned no answer text")
            if len(content) > 24000:
                raise ValueError()
            usage = data.get("usage") or {}
            model = data.get("model", config["model"])
            if not isinstance(model, str) or len(model) > 100:
                raise ValueError()
            counts = [usage.get(key, 0) for key in ("prompt_tokens", "completion_tokens")]
            if any(type(n) is not int or not 0 <= n <= 10_000_000 for n in counts):
                raise ValueError()
            return Reply(content, model, *counts, choice.get("finish_reason") == "length")
        except httpx.TimeoutException:
            raise AppError(504, 50450, "AI response timed out; it may have been billed") from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            raise AppError(502, 50250, "AI response was unavailable or invalid") from None
