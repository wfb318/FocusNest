from app.ai.providers.base import LLMProvider
from app.ai.providers.catalog import PROVIDERS
from app.ai.providers.compatible import CompatibleProvider
from app.ai.providers.deepseek import DeepSeekProvider
from app.core.exceptions import AppError


def get_provider(provider: str = "deepseek") -> LLMProvider:
    if provider not in PROVIDERS:
        raise AppError(422, 42250, "Unsupported AI provider")
    return DeepSeekProvider() if provider == "deepseek" else CompatibleProvider(provider)
