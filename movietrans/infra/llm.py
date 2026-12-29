from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Callable


class LLMClient(ABC):
    @abstractmethod
    async def complete(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        raise NotImplementedError

    @abstractmethod
    async def complete_stream(
        self,
        messages: list[dict[str, str]],
        on_delta: Callable[[str], None] | None = None,
        **kwargs: Any,
    ) -> str:
        raise NotImplementedError


class NotConfiguredLLMClient(LLMClient):
    async def complete(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        raise RuntimeError("LLM provider adapter is not configured yet")

    async def complete_stream(
        self,
        messages: list[dict[str, str]],
        on_delta: Callable[[str], None] | None = None,
        **kwargs: Any,
    ) -> str:
        raise RuntimeError("LLM provider adapter is not configured yet")
