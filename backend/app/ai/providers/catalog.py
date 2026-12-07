"""Explicit official destinations; user supplied URLs never broaden network access."""

import re
from urllib.parse import urlsplit

PROVIDERS = ("deepseek", "qwen", "moonshot", "zhipu")
ENDPOINTS = {
    "deepseek": {"https://api.deepseek.com", "https://api.deepseek.com/v1"},
    "qwen": {
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    },
    "moonshot": {"https://api.moonshot.cn/v1"},
    "zhipu": {"https://open.bigmodel.cn/api/paas/v4"},
}
WORKSPACE = re.compile(
    r"[a-zA-Z0-9_-]{1,80}\."
    r"(?:cn-beijing|cn-hongkong|ap-southeast-1|us-east-1|eu-central-1|ap-northeast-1)"
    r"\.maas\.aliyuncs\.com\Z"
)


def validate_endpoint(provider: str, value: str) -> str:
    value = value.rstrip("/")
    if value in ENDPOINTS.get(provider, set()):
        return value
    if provider == "qwen":
        parts = urlsplit(value)
        if (
            parts.scheme == "https"
            and parts.hostname
            and WORKSPACE.fullmatch(parts.hostname)
            and parts.netloc == parts.hostname
            and parts.path == "/compatible-mode/v1"
            and not parts.query
            and not parts.fragment
        ):
            return value
    raise ValueError("Only the selected provider's official HTTPS endpoints are enabled")
