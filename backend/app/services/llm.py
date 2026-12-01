"""Gemini client.

The key lives here, server-side, and nowhere else. The old frontend gated its
LLM calls on a VITE_ prefixed variable, which meant the feature only worked if
the key was compiled into the browser bundle — so the secure configuration and
the working configuration were mutually exclusive. The browser now asks the
server whether AI is available; it never holds a key.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)

BASE = "https://generativelanguage.googleapis.com/v1beta"

# Worth trying again: the model is there, the key is fine, the service is busy.
# A free-tier flash model answers 503 "currently experiencing high demand" often
# enough that a single attempt is a coin toss at a busy hour — and the failure
# is invisible in the UI, because the assistant degrades politely to records
# only. Retrying is the difference between a demo that works and one that
# quietly stops using its model halfway through.
#
# 404 is deliberately absent: a retired model name never recovers, and retrying
# it just makes the wrong answer slower.
TRANSIENT_STATUSES = frozenset({429, 500, 502, 503, 504})

# Two extra attempts, ~0.6s then ~1.8s. Long enough to clear a spike, short
# enough that a person waiting on an answer does not give up first.
RETRY_DELAYS = (0.6, 1.8)

# Requested explicitly rather than taking the model's default, so a model
# change cannot silently alter the vector width and invalidate every stored
# embedding against the ones written before it.
EMBED_DIMENSIONS = 768


def _api_error(what: str, resp: "httpx.Response") -> str:
    """Include what the API actually said.

    A bare "returned status 404" sends you looking at your key when the real
    problem is a retired model name. Google's body says which it is.
    """
    detail = ""
    try:
        body = resp.json()
        detail = body.get("error", {}).get("message") or str(body)[:300]
    except Exception:
        detail = (resp.text or "")[:300]
    hint = ""
    if resp.status_code == 404:
        hint = (
            " A 404 here usually means the configured model name no longer "
            "exists — check GEMINI_MODEL and GEMINI_EMBED_MODEL against "
            "https://ai.google.dev/gemini-api/docs/models"
        )
    elif resp.status_code in (401, 403):
        hint = " Check GEMINI_API_KEY."
    return f"{what} returned status {resp.status_code}. {detail}{hint}"


def _auth_headers() -> dict[str, str]:
    """Authenticate with the documented header rather than a query parameter.

    Google's REST documentation uses `x-goog-api-key`. The older `?key=` form
    still works for legacy `AIza...` keys, but AI Studio now issues keys
    prefixed `AQ.` — a different credential type — and those are reported to
    return 401 through the query-parameter path. The header works for both, so
    there is no reason to keep the older form.

    It also keeps the key out of the request URL, which matters because URLs
    end up in proxy logs and error traces in a way that headers do not.
    """
    return {"x-goog-api-key": settings.GEMINI_API_KEY}


class LLMUnavailable(RuntimeError):
    """Raised when no key is configured or the upstream call fails.

    `busy` is True when every model that was asked was only busy or slow. That
    is a different thing to tell a person than "it is broken": asking again in
    a minute is likely to work, and nothing needs fixing.
    """

    def __init__(self, message: str, *, busy: bool = False):
        super().__init__(message)
        self.busy = busy


@dataclass
class Generation:
    """An answer, and which model wrote it."""

    text: str
    model: str
    # The models asked before this one, with what each said instead of
    # answering. Empty when the configured model answered.
    passed_over: list[tuple[str, str]] = field(default_factory=list)


def model_chain() -> list[str]:
    """The configured model, then the ones to ask if it does not answer."""
    names = [settings.GEMINI_MODEL, *settings.gemini_fallback_models]
    return list(dict.fromkeys(name for name in names if name))


async def _ask(
    client: "httpx.AsyncClient",
    model: str,
    body: dict[str, Any],
    *,
    tries: int,
    timeout: float,
) -> tuple["httpx.Response | None", str | None]:
    """Put one request to one model, trying again while it is merely busy.

    Returns the last response, or (None, why) if the request never got one.
    """
    url = f"{BASE}/models/{model}:generateContent"
    resp: httpx.Response | None = None
    for attempt in range(tries):
        final = attempt == tries - 1
        try:
            resp = await client.post(url, headers=_auth_headers(), json=body, timeout=timeout)
        except httpx.HTTPError as exc:
            # A transport failure is as transient as a 503, and worth the same
            # retry — but the last one has to surface.
            if final:
                log.warning("Gemini request to %s failed: %s", model, exc)
                slow = isinstance(exc, httpx.TimeoutException)
                return None, (
                    f"{model} did not answer within {timeout:.0f} seconds."
                    if slow
                    else f"Could not reach the language model ({model})."
                )
            await asyncio.sleep(RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)])
            continue

        if resp.status_code not in TRANSIENT_STATUSES or final:
            break
        delay = RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)]
        log.info("Gemini (%s) returned %s, retrying in %ss", model, resp.status_code, delay)
        await asyncio.sleep(delay)
    return resp, None


def _text_of(resp: "httpx.Response") -> str:
    candidates = resp.json().get("candidates") or []
    if not candidates:
        return ""
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts).strip()


async def generate_detailed(
    prompt: str,
    system: str | None = None,
    *,
    json_schema: dict[str, Any] | None = None,
    temperature: float = 0.2,
    timeout: float = 45.0,
    patience: float | None = None,
    models: list[str] | None = None,
) -> Generation:
    """Ask the configured model, and the fallbacks after it if it does not answer.

    The reason for the fallbacks is what the configured model was measured
    doing on 9 October 2026: three calls in six came back 503 "currently
    experiencing high demand", each after 12 to 25 seconds, and the three that
    succeeded took 21 to 37. Retrying that model is asking the same saturated
    pool again. A lighter model on the same key answered in about a second,
    every time. Which model is saturated moves around from week to week — the
    one that is the problem today was the only healthy one a month ago — so
    the answer is a chain, not a different default.

    With somewhere else to go, a busy model is asked once and the question
    moves on; with nowhere else to go it is retried as before. A model that is
    gone (404) is skipped in the same way, and the error from the configured
    model is the one reported, so a retired name still surfaces.

    `patience` is how long the configured model gets before the next one is
    asked, for a caller with a person waiting. Without it every model gets the
    full `timeout`, which is what a long extraction needs.

    A wrong key is not retried and not passed down the chain: it is the same
    key for every model.
    """
    if not settings.ai_enabled:
        raise LLMUnavailable("GEMINI_API_KEY is not configured on the server.")

    body: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if json_schema:
        body["generationConfig"]["responseMimeType"] = "application/json"
        body["generationConfig"]["responseSchema"] = json_schema

    chain = models if models is not None else model_chain()
    alone = len(chain) == 1
    passed_over: list[tuple[str, str]] = []
    only_busy = True

    async with httpx.AsyncClient(timeout=timeout) as client:
        for position, model in enumerate(chain):
            first = position == 0
            if alone:
                tries, wait = len(RETRY_DELAYS) + 1, timeout
            elif first:
                tries, wait = 1, patience or timeout
            else:
                tries, wait = 2, (patience * 2 if patience else timeout)

            resp, unreachable = await _ask(client, model, body, tries=tries, timeout=wait)

            if resp is None:
                problem = unreachable or f"Could not reach the language model ({model})."
            elif resp.status_code == 200:
                text = _text_of(resp)
                if text:
                    return Generation(text=text, model=model, passed_over=passed_over)
                problem = f"The language model ({model}) returned an empty answer."
                only_busy = False
            else:
                problem = _api_error(f"The language model ({model})", resp)
                log.warning("Gemini (%s) returned %s: %s", model, resp.status_code, resp.text[:500])
                if resp.status_code in (401, 403):
                    raise LLMUnavailable(problem)
                if resp.status_code == 404:
                    only_busy = False
                elif resp.status_code not in TRANSIENT_STATUSES:
                    # The request itself was refused. Another model would be
                    # sent the same one.
                    raise LLMUnavailable(problem)

            passed_over.append((model, problem))

    detail = passed_over[0][1]
    if len(passed_over) > 1:
        others = ", ".join(name for name, _ in passed_over[1:])
        detail += f" The fallback ({others}) did not answer either."
    raise LLMUnavailable(detail, busy=only_busy)


async def generate(
    prompt: str,
    system: str | None = None,
    *,
    json_schema: dict[str, Any] | None = None,
    temperature: float = 0.2,
    timeout: float = 45.0,
    patience: float | None = None,
) -> str:
    """The answer alone, for callers that do not need to know who wrote it."""
    generation = await generate_detailed(
        prompt, system, json_schema=json_schema, temperature=temperature,
        timeout=timeout, patience=patience,
    )
    return generation.text


async def generate_json(
    prompt: str, schema: dict[str, Any], system: str | None = None
) -> Any:
    raw = await generate(prompt, system, json_schema=schema, temperature=0.1)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        log.warning("Gemini returned unparseable JSON: %s", raw[:500])
        raise LLMUnavailable("The language model returned malformed data.") from exc


async def _post_while_busy(
    client: "httpx.AsyncClient", url: str, payload: dict[str, Any]
) -> "httpx.Response":
    """POST, trying again while the service is merely busy.

    The embedding call had no retry at all. Its failure is quieter than the
    generation one: retrieval falls back to keyword routing without a word, so
    a single 503 made that one answer worse and nobody could tell why.
    """
    for attempt in range(len(RETRY_DELAYS) + 1):
        final = attempt == len(RETRY_DELAYS)
        try:
            resp = await client.post(url, headers=_auth_headers(), json=payload)
        except httpx.HTTPError as exc:
            if final:
                log.warning("Embedding request failed: %s", exc)
                raise LLMUnavailable("Could not reach the embedding service.", busy=True) from exc
            await asyncio.sleep(RETRY_DELAYS[attempt])
            continue
        if resp.status_code not in TRANSIENT_STATUSES or final:
            return resp
        await asyncio.sleep(RETRY_DELAYS[attempt])
    raise AssertionError("unreachable")  # the loop returns or raises on its last pass


async def embed(texts: list[str], timeout: float = 60.0) -> list[list[float]]:
    """Embed a batch of texts for the retrieval index.

    Two calls, not one, because Google retires embedding endpoints faster than
    it retires generation ones. `batchEmbedContents` is tried first — one round
    trip for the whole batch — and if the model does not offer it, each text is
    embedded individually through `embedContent`. Slower, but it keeps working
    through an API change instead of failing the whole index build.

    That fallback exists because `text-embedding-004` was the default here until
    it started returning 404: it has been retired in favour of
    `gemini-embedding-001` and `gemini-embedding-2`.

    There is no second model to fall back to here, unlike generation: a vector
    from a different model cannot be compared with the stored ones.
    """
    if not settings.ai_enabled:
        raise LLMUnavailable("GEMINI_API_KEY is not configured on the server.")
    if not texts:
        return []

    model = f"models/{settings.GEMINI_EMBED_MODEL}"

    # 768 rather than the 3072 default: cosine similarity over a hundred chunks
    # is unaffected by the extra dimensions, and each vector is stored as JSON,
    # so four times the floats is four times the database row for nothing.
    config = {"outputDimensionality": EMBED_DIMENSIONS}

    async with httpx.AsyncClient(timeout=timeout) as client:
        batch_body = {
            "requests": [
                {"model": model, "content": {"parts": [{"text": t}]}, **config}
                for t in texts
            ]
        }
        resp = await _post_while_busy(client, f"{BASE}/{model}:batchEmbedContents", batch_body)

        if resp.status_code == 200:
            values = [e["values"] for e in resp.json().get("embeddings", [])]
            if len(values) == len(texts):
                return values
            raise LLMUnavailable(
                f"Asked for {len(texts)} embeddings and got {len(values)} back."
            )

        # 404 means this model has no batch endpoint; anything else is a real
        # failure worth reporting rather than retrying a slower way.
        if resp.status_code != 404:
            raise LLMUnavailable(
                _api_error("Embedding request", resp),
                busy=resp.status_code in TRANSIENT_STATUSES,
            )

        out: list[list[float]] = []
        for text in texts:
            single = await _post_while_busy(
                client,
                f"{BASE}/{model}:embedContent",
                {"model": model, "content": {"parts": [{"text": text}]}, **config},
            )
            if single.status_code != 200:
                raise LLMUnavailable(
                    _api_error("Embedding request", single),
                    busy=single.status_code in TRANSIENT_STATUSES,
                )
            out.append(single.json()["embedding"]["values"])
        return out
