"""Model wrapper. One function, `complete_json`, any provider from config."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import replace
from typing import Any

import requests

from .config import Settings

log = logging.getLogger(__name__)


class ModelError(RuntimeError):
    """The model could not be reached or returned unusable output."""


# Token use since the last reset_usage(): the pipeline reads it per stage.
usage: dict[str, int] = {"calls": 0, "input": 0, "output": 0, "thinking": 0}
models_used: set[str] = set()


def reset_usage() -> None:
    usage.update(calls=0, input=0, output=0, thinking=0)
    models_used.clear()


def record_usage(model: str, input_tokens: int, output_tokens: int, thinking_tokens: int) -> None:
    usage["calls"] += 1
    usage["input"] += input_tokens
    usage["output"] += output_tokens
    usage["thinking"] += thinking_tokens
    models_used.add(model)


def strip_fences(text: str) -> str:
    text = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.S)
    if m:
        return m.group(1).strip()
    # Some models add a sentence before the JSON. Keep the outermost object.
    start, end = text.find("{"), text.rfind("}")
    if start > 0 and end > start:
        return text[start : end + 1]
    return text


def _gemini(prompt: str, s: Settings) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=s.gemini_api_key)
    thinking = None
    # Hidden "thinking" tokens count against the quota. Tagging and writing from given facts need little.
    if s.thinking_level and s.model.startswith("gemini-3"):
        thinking = types.ThinkingConfig(thinking_level=s.thinking_level)
    resp = client.models.generate_content(
        model=s.model,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.2, response_mime_type="application/json", thinking_config=thinking
        ),
    )
    u = resp.usage_metadata
    if u is not None:
        record_usage(s.model, u.prompt_token_count or 0, u.candidates_token_count or 0,
                     u.thoughts_token_count or 0)
    if not resp.text:
        raise ModelError("Gemini returned an empty response.")
    return resp.text


def _ollama(prompt: str, s: Settings) -> str:
    r = requests.post(
        f"{s.ollama_url.rstrip('/')}/api/chat",
        json={
            "model": s.model,
            "messages": [{"role": "user", "content": prompt}],
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.2, "num_ctx": 32768},
        },
        timeout=600,
    )
    r.raise_for_status()
    body = r.json()
    record_usage(s.model, body.get("prompt_eval_count", 0), body.get("eval_count", 0), 0)
    return body["message"]["content"]


class QuotaExhausted(ModelError):
    """The key has used up its quota for this model. Waiting a few seconds will not help."""


class ModelBusy(ModelError):
    """The model stayed overloaded (503) or rate-limited through every retry."""


# model name -> time it was out of quota or overloaded. Skipped for a while so each call does not hit it again.
_exhausted: dict[str, float] = {}
EXHAUSTED_SKIP_S = 15 * 60
BUSY_SKIP_S = 2 * 60
_busy: dict[str, float] = {}
# Busy (503) and rate-limit spikes usually clear within a minute. After these, try the next model.
RETRY_WAITS_S = (5, 15, 30)
BUSY_WORDS = ("429", "rate", "503", "unavailable", "overloaded", "high demand")


def _is_quota_exhausted(msg: str) -> bool:
    return "exceeded your current quota" in msg or ("resource_exhausted" in msg and "quota" in msg)


def _call_with_retry(call, prompt: str, s: Settings) -> str:
    last: Exception | None = None
    for attempt in range(len(RETRY_WAITS_S) + 1):
        try:
            return call(prompt, s)
        except ModelError:
            raise
        except Exception as e:  # provider SDKs raise many types
            last = e
            msg = str(e).lower()
            if _is_quota_exhausted(msg):
                raise QuotaExhausted(f"{s.model} quota exhausted: {e}") from e
            retryable = any(k in msg for k in (*BUSY_WORDS, "timeout", "500", "connection"))
            if not retryable or attempt == len(RETRY_WAITS_S):
                break
            wait = RETRY_WAITS_S[attempt]
            log.warning("Model call failed (%s). Retrying in %ss.", e, wait)
            time.sleep(wait)
    if last is not None and any(k in str(last).lower() for k in BUSY_WORDS):
        raise ModelBusy(f"{s.model} is overloaded: {last}") from last
    raise ModelError(f"{s.model_provider} call failed: {last}") from last


def model_chain(s: Settings) -> list[str]:
    """MODEL first, then each FALLBACK_MODEL (comma-separated), without repeats."""
    chain = [s.model] + [m.strip() for m in s.fallback_model.split(",") if m.strip()]
    return list(dict.fromkeys(chain))


def complete(prompt: str, s: Settings) -> str:
    """Raw model text. Retries busy errors, then moves to the next model; also moves on when quota runs out."""
    call = {"gemini": _gemini, "ollama": _ollama}.get(s.model_provider)
    if call is None:
        raise ModelError(f"Unknown MODEL_PROVIDER '{s.model_provider}'.")
    chain = model_chain(s)
    now = time.time()
    # Skip models known to be out of quota or overloaded, unless that leaves nothing to try.
    ready = [m for m in chain if now - _exhausted.get(m, -1e9) >= EXHAUSTED_SKIP_S
             and now - _busy.get(m, -1e9) >= BUSY_SKIP_S] or chain
    problems: list[str] = []
    for i, model in enumerate(ready):
        try:
            return _call_with_retry(call, prompt, replace(s, model=model))
        except QuotaExhausted:
            _exhausted[model] = time.time()
            problems.append(f"{model}: out of quota")
        except ModelBusy:
            _busy[model] = time.time()
            problems.append(f"{model}: overloaded")
        if i + 1 < len(ready):
            log.warning("%s. Trying %s.", problems[-1], ready[i + 1])
    hint = ("Set FALLBACK_MODEL in .env to add another model." if len(chain) == 1 else
            "Google's servers are busy or your daily quota is used up: try again in a few minutes, "
            "use another API key, or set MODEL_PROVIDER=ollama.")
    raise ModelError(f"No model available ({'; '.join(problems)}). {hint}")


def complete_json(prompt: str, s: Settings) -> Any:
    """Parsed JSON from the model. One retry with the parse error appended."""
    text = complete(prompt, s)
    try:
        return json.loads(strip_fences(text))
    except json.JSONDecodeError as e:
        retry = (f"{prompt}\n\nYour last answer was not valid JSON ({e}). "
                 "Return valid JSON only. No prose, no code fences.")
        text = complete(retry, s)
        try:
            return json.loads(strip_fences(text))
        except json.JSONDecodeError as e2:
            raise ModelError(f"Model returned invalid JSON twice: {e2}") from e2
