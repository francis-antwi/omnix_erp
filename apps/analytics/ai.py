"""AI provider adapters.

``LocalAIProvider`` is always available: it returns the deterministic answer
computed by the local statistical engine (services.local_answer). When an
OpenAI-compatible API key is configured (AI_PROVIDER=openai, AI_API_KEY, ...),
``OpenAICompatibleProvider`` calls the chat completions endpoint with the ERP
context embedded in the prompt and falls back to local answers on failure.

OpenAI-compatible providers also support function/tool calling so the assistant
can read and act on system data.
"""

import json
import logging
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from typing import Any, Callable

from django.conf import settings

logger = logging.getLogger(__name__)


class AIProviderError(Exception):
    """Raised when an external AI provider call fails."""


class AIProvider(ABC):
    """Interface every AI provider adapter implements."""

    name = "base"

    @abstractmethod
    def complete(self, prompt: str, system: str = "", context: dict | None = None) -> str:
        """Return an answer for the prompt."""

    @abstractmethod
    def summarize(self, text: str, instruction: str = "") -> str:
        """Return a short summary of a text block."""

    def complete_with_tools(
        self,
        prompt: str,
        system: str = "",
        context: dict | None = None,
        tools: list[dict] | None = None,
        tool_executor: Callable[[str, dict], dict] | None = None,
        max_rounds: int = 6,
    ) -> str:
        """Default: ignore tools and use complete()."""
        return self.complete(prompt, system=system, context=context)


class LocalAIProvider(AIProvider):
    """Deterministic provider backed by the local statistical/heuristic engine."""

    name = "local"

    def complete(self, prompt: str, system: str = "", context: dict | None = None) -> str:
        """Return the pre-computed local answer for the question."""
        context = context or {}
        if context.get("local_answer"):
            return context["local_answer"]
        return "I can answer questions about revenue, profit, expenses, cash, receivables, inventory, employees and tickets using your company data."

    def summarize(self, text: str, instruction: str = "") -> str:
        """Summarise by extracting the first informative lines and key figures."""
        lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
        if not lines:
            return "No content to summarise."
        key_lines = [line for line in lines if any(ch.isdigit() for ch in line)][:3]
        chosen = key_lines or lines[:3]
        return "Summary: " + " | ".join(line[:140] for line in chosen)


class OpenAICompatibleProvider(AIProvider):
    """Adapter for OpenAI-compatible chat completion APIs (OpenAI, Azure gateway, Groq, Ollama...)."""

    name = "openai-compatible"

    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None, timeout: int = 60):
        self.api_key = api_key or settings.AI_API_KEY
        self.base_url = (base_url or settings.AI_BASE_URL).rstrip("/")
        self.model = model or settings.AI_MODEL
        self.timeout = timeout

    def _post(self, body: dict) -> dict:
        if not self.api_key:
            raise AIProviderError("AI_API_KEY is not configured.")
        payload = json.dumps(body).encode()
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310 - operator configured URL
                data = json.loads(response.read().decode())
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
            raise AIProviderError(f"AI provider request failed: {exc}") from exc
        return data

    def _chat_once(self, messages: list[dict], max_tokens: int = 800, tools: list[dict] | None = None) -> dict:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        data = self._post(body)
        try:
            return data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("AI provider returned an unexpected response.") from exc

    def complete(self, prompt: str, system: str = "", context: dict | None = None) -> str:
        """Call the chat completions endpoint with ERP context in the system prompt."""
        context_text = ""
        if context:
            safe_context = {k: v for k, v in context.items() if k not in {"local_answer", "rows"} and not isinstance(v, (list, dict))}
            context_text = f"\n\nCompany context (JSON): {json.dumps(safe_context, default=str)}"
        messages = [
            {"role": "system", "content": (system or "You are the ERP assistant. Answer with concise, accurate business insights using only the provided context.") + context_text},
            {"role": "user", "content": prompt},
        ]
        try:
            msg = self._chat_once(messages)
            return (msg.get("content") or "").strip() or "No response."
        except AIProviderError as exc:
            raise

    def complete_with_tools(
        self,
        prompt: str,
        system: str = "",
        context: dict | None = None,
        tools: list[dict] | None = None,
        tool_executor: Callable[[str, dict], dict] | None = None,
        max_rounds: int = 6,
    ) -> str:
        """Run a tool-calling loop and return the final text answer."""
        context_text = ""
        if context:
            safe_context = {k: v for k, v in context.items() if k not in {"local_answer", "rows"} and not isinstance(v, (list, dict))}
            context_text = f"\n\nCompany context (JSON): {json.dumps(safe_context, default=str)}"
        system_msg = (system or "You are the Omnix ERP assistant. You can read and act on system data using the provided tools. Always confirm destructive actions before executing them. Answer concisely.") + context_text
        messages: list[dict] = [{"role": "system", "content": system_msg}, {"role": "user", "content": prompt}]
        for _ in range(max_rounds):
            msg = self._chat_once(messages, tools=tools)
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                return (msg.get("content") or "").strip() or "Done."
            messages.append(msg)
            for tc in tool_calls:
                fn = tc.get("function", {})
                name = fn.get("name")
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = {"error": "no executor"} if tool_executor is None else tool_executor(name, args)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id"),
                    "name": name,
                    "content": json.dumps(result, default=str),
                })
        return "Reached maximum tool rounds."

    def summarize(self, text: str, instruction: str = "") -> str:
        """Ask the model for a short summary."""
        messages = [
            {"role": "system", "content": instruction or "Summarise the following report in 3-5 short sentences."},
            {"role": "user", "content": text[:6000]},
        ]
        try:
            msg = self._chat_once(messages, max_tokens=300)
            return (msg.get("content") or "").strip() or "No summary."
        except AIProviderError:
            raise


def get_ai_provider() -> AIProvider:
    """Return the external provider when configured, otherwise the local engine."""
    provider = (getattr(settings, "AI_PROVIDER", "local") or "local").lower()
    if provider in {"openai", "openai-compatible", "external"} and getattr(settings, "AI_API_KEY", ""):
        return OpenAICompatibleProvider()
    return LocalAIProvider()
