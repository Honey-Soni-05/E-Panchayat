"""What happens when the language model does not answer.

A free-tier flash model answers 503 "currently experiencing high demand" often
enough that one attempt is a coin toss at a busy hour, and the failure is close
to invisible: the assistant degrades politely to records-only and says so in
small text. During a live demo that reads as "the AI stopped working".

Three distinctions these tests protect:

  * **Busy and gone.** A 503 is worth another try; a 404 from a retired model
    name never recovers, and retrying it only makes the wrong answer slower.
  * **Trying again and trying elsewhere.** The configured model was measured
    taking 12 to 25 seconds to say it was busy. Asking it again is asking the
    same saturated pool. When a second model is configured the question goes
    there instead, and the first is retried only when there is nowhere else.
  * **Busy and broken, in what the reader is told.** "Ask again in a minute" and
    "someone has to fix the configuration" are different messages.
"""

import asyncio

import httpx
import pytest

from app.core.config import settings
from app.services import llm


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = str(self._payload)

    def json(self):
        return self._payload


_OK = {"candidates": [{"content": {"parts": [{"text": "an answer"}]}}]}
_EMPTY = {"candidates": [{"content": {"parts": [{"text": "  "}]}}]}
_BUSY = {"error": {"code": 503, "message": "This model is currently experiencing high demand."}}
_RETIRED = {"error": {"code": 404, "message": "This model is no longer available to new users."}}
_BAD_KEY = {"error": {"code": 403, "message": "API key not valid"}}

PRIMARY, SECOND, THIRD = "model-configured", "model-second", "model-third"


def _use_models(monkeypatch, *fallbacks: str) -> None:
    monkeypatch.setattr(settings, "GEMINI_MODEL", PRIMARY)
    monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODELS", ",".join(fallbacks))


@pytest.fixture
def instant_retries(monkeypatch):
    """Keep the retry logic, drop the waiting. No fallback unless a test asks:
    what a model does on its own is the first thing to pin down."""
    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(llm.asyncio, "sleep", no_sleep)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key-not-used")
    _use_models(monkeypatch)


def _client_returning(*responses):
    """An httpx.AsyncClient stand-in that hands back the given responses in
    order, and records each call: which model it went to and how long it was
    willing to wait."""
    calls = {"count": 0, "models": [], "timeouts": []}
    queue = list(responses)

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, *args, **kwargs):
            calls["count"] += 1
            calls["models"].append(url.split("/models/")[-1].split(":")[0])
            calls["timeouts"].append(kwargs.get("timeout"))
            nxt = queue.pop(0) if queue else responses[-1]
            if isinstance(nxt, Exception):
                raise nxt
            return nxt

    return _Client, calls


def _patch_client(monkeypatch, *responses):
    client_cls, calls = _client_returning(*responses)
    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **kw: client_cls())
    return calls


# ── One model, nothing behind it ─────────────────────────────────────────────

def test_a_busy_model_is_retried_and_the_answer_still_arrives(monkeypatch, instant_retries):
    calls = _patch_client(monkeypatch, _FakeResponse(503, _BUSY), _FakeResponse(200, _OK))

    answer = asyncio.run(llm.generate("a question"))

    assert answer == "an answer"
    assert calls["models"] == [PRIMARY, PRIMARY], "the 503 was not retried"


def test_retries_are_bounded(monkeypatch, instant_retries):
    """A service that is down stays down. Three attempts, then give up and let
    the assistant fall back to the records."""
    calls = _patch_client(monkeypatch, _FakeResponse(503, _BUSY))

    with pytest.raises(llm.LLMUnavailable) as raised:
        asyncio.run(llm.generate("a question"))

    assert calls["count"] == len(llm.RETRY_DELAYS) + 1
    assert raised.value.busy is True


def test_a_retired_model_is_not_retried(monkeypatch, instant_retries):
    """404 means the name is gone, not busy. Retrying only makes the wrong
    answer slower, and the error text is what tells you to repin."""
    calls = _patch_client(monkeypatch, _FakeResponse(404, _RETIRED))

    with pytest.raises(llm.LLMUnavailable) as raised:
        asyncio.run(llm.generate("a question"))

    assert calls["count"] == 1, "a retired model name was retried"
    assert "GEMINI_MODEL" in str(raised.value), "the error does not say how to fix it"
    assert raised.value.busy is False, "gone was reported as busy"


def test_a_bad_key_is_not_retried(monkeypatch, instant_retries):
    """403 is a configuration error. Retrying it wastes a demo's time."""
    calls = _patch_client(monkeypatch, _FakeResponse(403, _BAD_KEY))

    with pytest.raises(llm.LLMUnavailable) as raised:
        asyncio.run(llm.generate("a question"))

    assert calls["count"] == 1
    assert "GEMINI_API_KEY" in str(raised.value)
    assert raised.value.busy is False


def test_a_dropped_connection_is_retried(monkeypatch, instant_retries):
    """A transport failure is as transient as a 503."""
    calls = _patch_client(
        monkeypatch, httpx.ConnectError("connection reset"), _FakeResponse(200, _OK)
    )

    assert asyncio.run(llm.generate("a question")) == "an answer"
    assert calls["count"] == 2


# ── A second model to ask ────────────────────────────────────────────────────

def test_a_busy_model_is_passed_over_for_the_next_one(monkeypatch, instant_retries):
    """Asked once, not three times: it took the real one up to 25 seconds to
    say it was busy, and the next model answers in one."""
    _use_models(monkeypatch, SECOND)
    calls = _patch_client(monkeypatch, _FakeResponse(503, _BUSY), _FakeResponse(200, _OK))

    written = asyncio.run(llm.generate_detailed("a question"))

    assert calls["models"] == [PRIMARY, SECOND]
    assert (written.text, written.model) == ("an answer", SECOND)
    assert [name for name, _ in written.passed_over] == [PRIMARY]
    assert "503" in written.passed_over[0][1]


def test_the_configured_model_is_the_one_that_answers_when_it_can(monkeypatch, instant_retries):
    _use_models(monkeypatch, SECOND, THIRD)
    calls = _patch_client(monkeypatch, _FakeResponse(200, _OK))

    written = asyncio.run(llm.generate_detailed("a question"))

    assert calls["models"] == [PRIMARY]
    assert (written.model, written.passed_over) == (PRIMARY, [])


def test_a_retired_model_is_skipped_and_the_next_one_answers(monkeypatch, instant_retries):
    _use_models(monkeypatch, SECOND)
    calls = _patch_client(monkeypatch, _FakeResponse(404, _RETIRED), _FakeResponse(200, _OK))

    assert asyncio.run(llm.generate_detailed("a question")).model == SECOND
    assert calls["models"] == [PRIMARY, SECOND]


def test_a_retired_fallback_does_not_stop_the_one_after_it(monkeypatch, instant_retries):
    """A pinned fallback name is exactly what gets retired. The alias after it
    is there for that day."""
    _use_models(monkeypatch, SECOND, THIRD)
    calls = _patch_client(
        monkeypatch,
        _FakeResponse(503, _BUSY), _FakeResponse(404, _RETIRED), _FakeResponse(200, _OK),
    )

    assert asyncio.run(llm.generate_detailed("a question")).model == THIRD
    assert calls["models"] == [PRIMARY, SECOND, THIRD]


def test_a_model_that_answers_with_nothing_is_passed_over_too(monkeypatch, instant_retries):
    _use_models(monkeypatch, SECOND)
    calls = _patch_client(monkeypatch, _FakeResponse(200, _EMPTY), _FakeResponse(200, _OK))

    assert asyncio.run(llm.generate_detailed("a question")).model == SECOND
    assert calls["count"] == 2


def test_when_every_model_is_busy_it_stops_and_says_busy(monkeypatch, instant_retries):
    """One try of the configured model, two of each fallback, and no more: the
    person asking is still waiting."""
    _use_models(monkeypatch, SECOND, THIRD)
    calls = _patch_client(monkeypatch, _FakeResponse(503, _BUSY))

    with pytest.raises(llm.LLMUnavailable) as raised:
        asyncio.run(llm.generate("a question"))

    assert calls["models"] == [PRIMARY, SECOND, SECOND, THIRD, THIRD]
    assert raised.value.busy is True
    # The configured model's own failure is what is reported.
    assert PRIMARY in str(raised.value) and "503" in str(raised.value)
    assert "did not answer either" in str(raised.value)


def test_when_every_model_is_gone_the_error_still_says_how_to_fix_it(monkeypatch, instant_retries):
    _use_models(monkeypatch, SECOND)
    _patch_client(monkeypatch, _FakeResponse(404, _RETIRED))

    with pytest.raises(llm.LLMUnavailable) as raised:
        asyncio.run(llm.generate("a question"))

    assert "GEMINI_MODEL" in str(raised.value)
    assert raised.value.busy is False


def test_a_bad_key_is_not_taken_down_the_chain(monkeypatch, instant_retries):
    """It is the same key for every model."""
    _use_models(monkeypatch, SECOND, THIRD)
    calls = _patch_client(monkeypatch, _FakeResponse(403, _BAD_KEY))

    with pytest.raises(llm.LLMUnavailable) as raised:
        asyncio.run(llm.generate("a question"))

    assert calls["models"] == [PRIMARY]
    assert "GEMINI_API_KEY" in str(raised.value)


def test_a_refused_request_is_not_taken_down_the_chain(monkeypatch, instant_retries):
    """A 400 is about the request, and the next model would be sent the same one."""
    _use_models(monkeypatch, SECOND)
    calls = _patch_client(
        monkeypatch, _FakeResponse(400, {"error": {"code": 400, "message": "Invalid JSON schema"}})
    )

    with pytest.raises(llm.LLMUnavailable):
        asyncio.run(llm.generate("a question"))

    assert calls["models"] == [PRIMARY]


def test_someone_waiting_is_not_kept_waiting_on_a_slow_model(monkeypatch, instant_retries):
    """With patience given, the configured model gets that long and the
    question moves on. Without it, every model gets the full timeout, which is
    what a long extraction needs."""
    _use_models(monkeypatch, SECOND)
    calls = _patch_client(
        monkeypatch, httpx.ReadTimeout("still thinking"), _FakeResponse(200, _OK)
    )

    written = asyncio.run(llm.generate_detailed("a question", patience=10.0, timeout=45.0))

    assert written.model == SECOND
    assert calls["timeouts"] == [10.0, 20.0]
    assert "did not answer within 10 seconds" in written.passed_over[0][1]

    calls = _patch_client(monkeypatch, _FakeResponse(503, _BUSY), _FakeResponse(200, _OK))
    asyncio.run(llm.generate_detailed("a long extraction", timeout=45.0))
    assert calls["timeouts"] == [45.0, 45.0]


def test_the_same_model_named_twice_is_asked_once(monkeypatch, instant_retries):
    _use_models(monkeypatch, PRIMARY, SECOND, SECOND)

    assert llm.model_chain() == [PRIMARY, SECOND]


def test_the_shipped_settings_name_a_fallback():
    """The default is the point: a deployment that sets nothing still has
    somewhere to go when the configured model is saturated."""
    from app.core.config import Settings

    shipped = Settings.model_fields["GEMINI_FALLBACK_MODELS"].default
    names = [name.strip() for name in shipped.split(",") if name.strip()]
    assert names, "no fallback model is configured by default"
    assert Settings.model_fields["GEMINI_MODEL"].default not in names


# ── Embedding ────────────────────────────────────────────────────────────────

def test_a_busy_embedding_service_is_retried(monkeypatch, instant_retries):
    """It had no retry at all, and its failure is quieter than the model's:
    retrieval drops to keyword routing without a word."""
    vectors = {"embeddings": [{"values": [0.1, 0.2]}]}
    calls = _patch_client(monkeypatch, _FakeResponse(503, _BUSY), _FakeResponse(200, vectors))

    assert asyncio.run(llm.embed(["a question"])) == [[0.1, 0.2]]
    assert calls["count"] == 2


def test_embedding_retries_are_bounded_and_reported_as_busy(monkeypatch, instant_retries):
    calls = _patch_client(monkeypatch, _FakeResponse(503, _BUSY))

    with pytest.raises(llm.LLMUnavailable) as raised:
        asyncio.run(llm.embed(["a question"]))

    assert calls["count"] == len(llm.RETRY_DELAYS) + 1
    assert raised.value.busy is True


# ── The model check ──────────────────────────────────────────────────────────

def test_the_model_check_reports_a_retired_model_rather_than_hiding_it(
    client, officer, monkeypatch, instant_retries
):
    """The failure this endpoint exists for. /health said aiEnabled: true for
    days while every generation 404'd, because a key was configured and that is
    all it checks."""
    _patch_client(monkeypatch, _FakeResponse(404, _RETIRED))

    body = client.get("/api/v1/assistant/model-check", headers=officer).json()
    assert body["ok"] is False
    assert "GEMINI_MODEL" in body["detail"], "the fix is not in the message"
    assert body["answering"] is False


def test_the_model_check_does_not_let_a_fallback_answer_for_the_configured_model(
    client, officer, monkeypatch, instant_retries
):
    """A chain that quietly answered for it would hide exactly what this
    endpoint was written to show. The two are reported separately."""
    _use_models(monkeypatch, SECOND)
    calls = _patch_client(
        monkeypatch,
        # The configured model, asked alone, is retried as a lone model is.
        _FakeResponse(503, _BUSY), _FakeResponse(503, _BUSY), _FakeResponse(503, _BUSY),
        _FakeResponse(200, _OK),
    )

    body = client.get("/api/v1/assistant/model-check", headers=officer).json()

    assert (body["ok"], body["model"], body["busy"]) == (False, PRIMARY, True)
    assert body["fallback"] == {"ok": True, "model": SECOND}
    assert body["answering"] is True
    assert calls["models"] == [PRIMARY, PRIMARY, PRIMARY, SECOND]


def test_the_model_check_confirms_a_working_model(
    client, officer, monkeypatch, instant_retries
):
    _patch_client(monkeypatch, _FakeResponse(200, _OK))

    body = client.get("/api/v1/assistant/model-check", headers=officer).json()
    assert body["ok"] is True
    assert body["model"]
    assert body["fallback"] is None and body["answering"] is True


def test_the_model_check_says_so_when_no_key_is_set(client, officer, monkeypatch):
    """Distinguished from a broken model, because the remedies differ."""
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    body = client.get("/api/v1/assistant/model-check", headers=officer).json()
    assert body["ok"] is False
    assert "GEMINI_API_KEY" in body["detail"]


def test_the_model_check_is_not_public(client):
    """It spends quota and names the configured model."""
    assert client.get("/api/v1/assistant/model-check").status_code == 401


def test_no_key_configured_never_calls_out(monkeypatch):
    """The one case that must not reach the network at all."""
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    def explode(**kw):  # pragma: no cover - reaching this is the failure
        raise AssertionError("called the API with no key configured")

    monkeypatch.setattr(llm.httpx, "AsyncClient", explode)

    with pytest.raises(llm.LLMUnavailable):
        asyncio.run(llm.generate("a question"))


# ── What the person asking is told ───────────────────────────────────────────

VILLAGE_QUESTION = {"query": "Which development works are in progress?", "language": "en"}


def _ask(client, headers):
    resp = client.post("/api/v1/assistant/ask", headers=headers, json=VILLAGE_QUESTION)
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture
def keyword_retrieval(monkeypatch):
    """Take the embedding call out of the picture, so the only request these
    tests see is the one that writes the answer."""
    from app.services import retrieval

    async def no_vectors(_texts, **_kw):
        raise llm.LLMUnavailable("embedding switched off for this test")

    monkeypatch.setattr(retrieval, "embed", no_vectors)


def test_an_answer_written_by_the_fallback_says_which_model_wrote_it(
    client, officer, monkeypatch, instant_retries, keyword_retrieval
):
    _use_models(monkeypatch, SECOND)
    calls = _patch_client(monkeypatch, _FakeResponse(503, _BUSY), _FakeResponse(200, _OK))

    body = _ask(client, officer)

    assert (body["mode"], body["answer"], body["model"]) == ("llm", "an answer", SECOND)
    assert body["busy"] is False
    # The person waiting is why the configured model was only given so long.
    assert calls["timeouts"][0] == 10.0


def test_a_busy_service_is_reported_as_busy_and_the_records_still_arrive(
    client, officer, monkeypatch, instant_retries, keyword_retrieval
):
    _use_models(monkeypatch, SECOND)
    _patch_client(monkeypatch, _FakeResponse(503, _BUSY))

    body = _ask(client, officer)

    assert (body["mode"], body["busy"], body["model"]) == ("unavailable", True, None)
    assert "Here is what the Panchayat records show" in body["answer"]
    assert "too busy" in body["answer"] and "ask again in a minute" in body["answer"]


def test_a_broken_configuration_is_not_reported_as_busy(
    client, officer, monkeypatch, instant_retries, keyword_retrieval
):
    """Telling someone to ask again in a minute, when the model name has been
    retired, sends them round in circles."""
    _patch_client(monkeypatch, _FakeResponse(404, _RETIRED))

    body = _ask(client, officer)

    assert (body["mode"], body["busy"]) == ("unavailable", False)
    assert "could not be reached" in body["answer"]
    assert "ask again in a minute" not in body["answer"]
