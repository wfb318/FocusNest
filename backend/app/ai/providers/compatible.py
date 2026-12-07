"""Official OpenAI-compatible Chat Completions adapters with provider-specific options."""

from app.ai.providers.deepseek import DeepSeekProvider


class CompatibleProvider(DeepSeekProvider):
    def __init__(self, provider: str):
        self.provider = provider

    def options(self, config: dict) -> dict:
        if self.provider == "qwen" and config["model"].startswith("qwen"):
            return {"enable_thinking": False}
        if self.provider == "moonshot" and config["model"].startswith("kimi-k3.1"):
            return {"reasoning_effort": "low"}
        return {}
