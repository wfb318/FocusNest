from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Reply:
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    length_limited: bool = False


class LLMProvider(Protocol):
    def complete(self, config: dict, messages: list[dict], *, test: bool = False) -> Reply: ...
