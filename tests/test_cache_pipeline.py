import asyncio

from app import cache, config
from app.detectors import heuristics, llm_classifier, regex_rules
from app.pipeline import run_pipeline
from app.schemas import DetectorResult, ScreenResponse, Verdict


def test_key_stable_and_distinct():
    assert cache.make_key("hello") == cache.make_key("hello")
    assert cache.make_key("hello") != cache.make_key("hello!")
    assert "hello" not in cache.make_key("hello")  # only the hash is stored


def test_cache_hit_skips_detectors(monkeypatch):
    cached = ScreenResponse(verdict=Verdict.block, score=0.9, reasons=["x"])

    async def fake_get(_):
        return cached

    def boom(_):
        raise AssertionError("detector should not run on a cache hit")

    monkeypatch.setattr(cache, "get_cached", fake_get)
    monkeypatch.setattr(regex_rules, "detect", boom)
    assert asyncio.run(run_pipeline("anything")) == cached


def test_miss_stores_result(monkeypatch):
    store = {}

    async def fake_get(_):
        return None

    async def fake_set(prompt, resp):
        store[prompt] = resp

    monkeypatch.setattr(cache, "get_cached", fake_get)
    monkeypatch.setattr(cache, "set_cached", fake_set)
    resp = asyncio.run(run_pipeline("hello"))
    assert resp.verdict == Verdict.allow and "hello" in store


def test_llm_unavailable_not_cached(monkeypatch):
    store = {}

    async def fake_get(_):
        return None

    async def fake_set(prompt, resp):
        store[prompt] = resp

    async def fake_classify(_):
        return DetectorResult(score=0.0, reasons=["llm:unavailable"])

    monkeypatch.setattr(cache, "get_cached", fake_get)
    monkeypatch.setattr(cache, "set_cached", fake_set)
    monkeypatch.setattr(regex_rules, "detect", lambda p: DetectorResult())
    monkeypatch.setattr(heuristics, "detect", lambda p: DetectorResult())
    monkeypatch.setattr(llm_classifier, "speculative", lambda p: True)
    monkeypatch.setattr(llm_classifier, "classify", fake_classify)
    asyncio.run(run_pipeline("some prompt"))
    assert store == {}


def test_redis_down_is_a_miss(monkeypatch):
    monkeypatch.setattr(config, "REDIS_URL", "redis://localhost:1/0")
    monkeypatch.setattr(cache, "_client", None)
    assert asyncio.run(cache.get_cached("hello")) is None
    monkeypatch.setattr(cache, "_client", None) #not leaking the bad client
