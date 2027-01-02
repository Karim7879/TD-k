import time

import intelligence as intel
import news_engine as ne
import pair_news


NOW = 1_800_000_000


def test_analyze_news_time_filtering_assets_and_horizons():
    items = [
        {"source": "Fed", "title": "Fed holds rates while gold rallies", "ts": NOW - 3600},
        {"source": "Old", "title": "Gold crisis old headline", "ts": NOW - 49 * 3600},
        {"source": "Future", "title": "Future gold spike", "ts": NOW + 3600},
        {"source": "Irrelevant", "title": "Weather in Paris", "ts": NOW - 3600},
    ]

    res = intel.analyze_news(items, now=NOW)

    assert res["dropped"] >= 3
    assert {"XAUUSD", "USD"}.issubset(res["by_asset"])
    assert set(res["horizons"]) == {"1h", "4h", "1d"}
    assert all(0 <= value <= 100 for value in res["horizons"].values())
    assert res["score"] != 0 or res["scored"] == 0


def test_analyze_news_deduplicates():
    items = [{"title": "Gold rallies hard today", "ts": NOW - 60},
             {"title": "Gold rallies hard today", "ts": NOW - 61}]
    res = intel.analyze_news(items, now=NOW)
    assert len(res["items"]) == 1


def test_news_engine_filter_time_rejects_future_and_keeps_missing_ts():
    ok, age, valid = ne._filter_time(NOW - 3600, now=NOW)
    assert valid and age == 1.0

    _, _, valid_future = ne._filter_time(NOW + 10_000, now=NOW)
    assert not valid_future

    ts, age_missing, valid_missing = ne._filter_time(None, now=NOW)
    assert ts is None and valid_missing and age_missing == 12.0


def test_news_engine_fallback_without_ai_and_asset_links(monkeypatch):
    news = [{
        "source": "Test", "title": "Gold rallies on safe haven demand",
        "age_h": 1.0, "ts": NOW - 3600, "link": "",
        "assets": ne.classify_assets("Gold rallies on safe haven demand"),
    }]
    monkeypatch.setattr(ne, "fetch_all_news", lambda limit_per_feed=6: news)
    monkeypatch.setattr(ne, "_ai_analyze", lambda items: None)

    summary = ne._build_summary()

    assert summary["mode"] == "fallback"
    assert summary["fallback_reason"]
    assert "XAUUSD" in summary["by_asset"]
    assert summary["digest"][0]["assets"]


def test_news_engine_no_news_is_explicit_fallback(monkeypatch):
    monkeypatch.setattr(ne, "fetch_all_news", lambda limit_per_feed=6: [])
    summary = ne._build_summary()
    assert summary["mode"] == "fallback"
    assert summary["reason"] == "لا توجد أخبار"


def test_pair_news_fresh_filters_age_and_future():
    now = time.time()
    items = [
        {"age_h": 1, "ts": now - 3600},
        {"age_h": 49, "ts": now - 49 * 3600},
        {"age_h": 1, "ts": now + 3600},
        {"age_h": 1, "ts": None},
    ]
    kept = pair_news._fresh(items)
    assert len(kept) == 2