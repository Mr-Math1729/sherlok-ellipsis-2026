"""OpenAI-compatible API client with SDK + httpx fallback."""

from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx

from .config import SherlockConfig


class OpenAICompatClient:
    """Minimal, reliable OpenAI-compatible chat completions client.

    Works with OpenAI, Gemini OpenAI-compat, DeepSeek, OpenRouter, Groq,
    Together, vLLM, or Ollama by setting OPENAI_BASE_URL, OPENAI_API_KEY,
    and OPENAI_MODEL.
    """

    def __init__(self, config: SherlockConfig) -> None:
        self.config = config
        if not config.api_key:
            raise ValueError(
                "OPENAI_API_KEY is not set. Export OPENAI_API_KEY (and optionally "
                "OPENAI_BASE_URL / OPENAI_MODEL) or add them to .env."
            )
        self._sdk_client: Any = None
        self._json_mode_supported: bool = True
        try:
            from openai import OpenAI  # type: ignore

            self._sdk_client = OpenAI(
                api_key=config.api_key,
                base_url=config.base_url,
                timeout=config.request_timeout,
            )
        except ImportError:
            self._sdk_client = None

    def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = False,
        temperature: float | None = None,
    ) -> str:
        """Send a chat completion request with retries."""
        temp = self.config.temperature if temperature is None else temperature
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        last_err: Exception | None = None
        active_json_mode = json_mode and self._json_mode_supported
        for attempt in range(1, self.config.max_retries + 1):
            t0 = time.monotonic()
            print(
                f"    -> LLM call ({self.config.model}, attempt {attempt}/{self.config.max_retries}, "
                f"prompt={len(user_prompt)} chars, json_mode={active_json_mode})...",
                flush=True,
            )
            try:
                if self._sdk_client is not None:
                    kwargs: dict[str, Any] = {
                        "model": self.config.model,
                        "messages": messages,
                        "temperature": temp,
                        "max_tokens": self.config.max_tokens,
                    }
                    if active_json_mode:
                        kwargs["response_format"] = {"type": "json_object"}
                    resp = self._sdk_client.chat.completions.create(**kwargs)
                    content = resp.choices[0].message.content or ""
                    print(f"    <- LLM done in {time.monotonic() - t0:.1f}s ({len(content)} chars)", flush=True)
                    return content

                payload: dict[str, Any] = {
                    "model": self.config.model,
                    "messages": messages,
                    "temperature": temp,
                    "max_tokens": self.config.max_tokens,
                }
                if active_json_mode:
                    payload["response_format"] = {"type": "json_object"}

                headers = {
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Content-Type": "application/json",
                }
                with httpx.Client(timeout=self.config.request_timeout) as client:
                    r = client.post(
                        f"{self.config.base_url}/chat/completions",
                        headers=headers,
                        json=payload,
                    )
                    r.raise_for_status()
                    data = r.json()
                    content = data["choices"][0]["message"]["content"] or ""
                    print(f"    <- LLM done in {time.monotonic() - t0:.1f}s ({len(content)} chars)", flush=True)
                    return content
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                err_str = str(exc).lower()
                print(
                    f"    !! LLM error after {time.monotonic() - t0:.1f}s: {exc}",
                    flush=True,
                )
                # Local servers like LM Studio / llama.cpp often reject response_format={"type": "json_object"}.
                if active_json_mode and ("400" in err_str or "response_format" in err_str or "json_object" in err_str):
                    self._json_mode_supported = False
                    active_json_mode = False
                    continue
                if attempt < self.config.max_retries:
                    time.sleep(2**attempt)

        raise RuntimeError(f"LLM request failed after {self.config.max_retries} attempts: {last_err}")

    def chat_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Request JSON output and parse it robustly, retrying on malformed/truncated JSON."""
        last_err: Exception | None = None
        last_raw: str = ""
        use_json_mode = self._json_mode_supported
        for attempt in range(1, self.config.max_retries + 1):
            temp = min(0.5, self.config.temperature + 0.15 * (attempt - 1))
            raw = self.chat(system_prompt, user_prompt, json_mode=use_json_mode, temperature=temp)
            last_raw = raw
            if not raw.strip():
                # Some OpenAI-compatible routers (e.g. openrouter/free) return 0 chars with json_mode=True.
                use_json_mode = False
            try:
                return _parse_json_lenient(raw)
            except json.JSONDecodeError as exc:
                last_err = exc
                snippet = raw[max(0, exc.pos - 40) : exc.pos + 40].replace("\n", "\\n")
                print(
                    f"    !! JSON parse failed (attempt {attempt}/{self.config.max_retries}): {exc} | near: {snippet!r}",
                    flush=True,
                )
                if attempt < self.config.max_retries:
                    time.sleep(2**attempt)

        # Final fallback: ask the model to repair its last malformed JSON
        if last_raw.strip():
            print("    -> Attempting JSON self-repair...", flush=True)
            repaired = self.chat(
                "You fix malformed JSON. Return ONLY valid, complete JSON with no commentary.",
                f"Fix the JSON syntax error ({last_err}) and return valid JSON:\n\n{last_raw}",
                json_mode=False,
                temperature=0.0,
            )
            try:
                return _parse_json_lenient(repaired)
            except json.JSONDecodeError as exc:
                last_err = exc

        raise RuntimeError(f"Failed to parse valid JSON from LLM after {self.config.max_retries} attempts: {last_err}")


def _close_truncated_json(text: str) -> str:
    """Best-effort deterministic repair for JSON truncated at the end of output."""
    stack: list[str] = []
    in_str = False
    escape = False
    for ch in text:
        if escape:
            escape = False
            continue
        if ch == "\\" and in_str:
            escape = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]" and stack and stack[-1] == ch:
            stack.pop()

    repaired = text.rstrip()
    if in_str:
        repaired += '"'
    repaired = re.sub(r"[,:]\s*$", "", repaired)
    repaired = re.sub(r",\s*([}\]])", r"\1", repaired)
    repaired += "".join(reversed(stack))
    return repaired


def _parse_json_lenient(text: str) -> dict[str, Any]:
    """Extract and parse a JSON object even if wrapped in <think> tags or markdown fences."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    # Remove trailing commas before } or ]
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    for attempt_str in (cleaned,):
        try:
            parsed = json.loads(attempt_str)
            return parsed if isinstance(parsed, dict) else {"data": parsed}
        except json.JSONDecodeError:
            pass

    match = re.search(r"\{.*", cleaned, re.DOTALL)
    if match:
        candidate = re.sub(r",\s*([}\]])", r"\1", match.group(0))
        for attempt_str in (candidate, _close_truncated_json(candidate)):
            try:
                parsed = json.loads(attempt_str)
                return parsed if isinstance(parsed, dict) else {"data": parsed}
            except json.JSONDecodeError:
                pass

    # Final attempt: raise the original error so caller logs the exact position
    parsed = json.loads(cleaned)
    return parsed if isinstance(parsed, dict) else {"data": parsed}
