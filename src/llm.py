"""The single place where the app talks to the LLM.

`chat_structured` sends a prompt to a local Ollama model, forces the reply into
a Pydantic schema, retries on invalid output and logs every attempt. Keeping
this in one function means every LLM call (question generation now, grading
later) is validated and logged the same way, which the evaluation depends on.
"""

import json
import time
from datetime import datetime, timezone
from functools import lru_cache
from typing import TypeVar

import ollama
from pydantic import BaseModel, ValidationError

from src import config

T = TypeVar("T", bound=BaseModel)


class LLMOutputError(RuntimeError):
    """Raised when a model gives no valid output within `config.MAX_RETRIES` attempts."""


@lru_cache(maxsize=None)
def supports_thinking(model: str) -> bool:
    """Return whether an Ollama model has a 'thinking' mode.

    Thinking models (such as Qwen 3.5) write long reasoning before answering,
    which makes each question much slower. For short structured outputs that
    is not worth it, so thinking is switched off for them. Asking Ollama for
    the model's capabilities avoids keeping a hand-written list up to date.
    """
    return "thinking" in (ollama.show(model).capabilities or [])


def _log_attempt(entry: dict) -> None:
    """Append one LLM attempt to the JSON Lines log used by the evaluation."""
    config.LLM_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with config.LLM_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def chat_structured(
    schema: type[T],
    system: str,
    user: str,
    *,
    purpose: str,
    temperature: float,
    model: str | None = None,
) -> tuple[T, int]:
    """Ask the model for output matching `schema` and return it parsed.

    Ollama's `format` option constrains the reply to the schema's JSON shape.
    Pydantic then checks the content rules that a JSON schema can't express,
    such as "exactly one blank". When either check fails, the call is retried
    up to `config.MAX_RETRIES` times.

    Returns the parsed object and the number of attempts used, so the model
    comparison can report how reliable each model is.

    `purpose` is a short label (e.g. "generate_question") stored in the log,
    so the log can be filtered per task.
    """
    model = model or config.MODEL
    extra = {"think": False} if supports_thinking(model) else {}
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]

    errors: list[str] = []
    for attempt in range(1, config.MAX_RETRIES + 1):
        start = time.perf_counter()
        raw: str | None = None
        parsed: T | None = None
        error: str | None = None
        try:
            response = ollama.chat(
                model=model,
                messages=messages,
                format=schema.model_json_schema(),
                options={"temperature": temperature},
                **extra,
            )
            raw = response.message.content
            parsed = schema.model_validate_json(raw)
        except ValidationError as exc:
            error = str(exc)
            errors.append(error)
        except ollama.ResponseError as exc:
            error = f"ResponseError: {exc}"
            # A 500 means the model's own output went wrong, e.g. "token repeat
            # limit reached" when it gets stuck repeating itself. That is bad
            # output like any other, so it is retried. Other statuses (such as
            # 404 for an unknown model) are setup errors and are raised.
            if exc.status_code != 500:
                raise
            errors.append(error)
        except Exception as exc:  # connection problems, ...
            error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            _log_attempt(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "purpose": purpose,
                    "model": model,
                    "attempt": attempt,
                    "duration_s": round(time.perf_counter() - start, 2),
                    "system": system,
                    "user": user,
                    "raw_output": raw,
                    "parsed": parsed.model_dump() if parsed else None,
                    "error": error,
                }
            )
        if parsed is not None:
            return parsed, attempt

    raise LLMOutputError(
        f"{model} gave no valid {schema.__name__} in {config.MAX_RETRIES} attempts. "
        f"Last error: {errors[-1]}"
    )
