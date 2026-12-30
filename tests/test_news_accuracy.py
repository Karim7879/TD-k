import pair_news
from accuracy import summarize

def news(**impacts):
    return [{"impacts": impacts}]

def test_pair_direction():
    assert pair_news.pair_score(news(EUR=1), "EURUSD")[0] > 0
    assert pair_news.pair_score(news(USD=1), "EURUSD")[0] < 0
    assert pair_news.pair_score(news(USD=1), "USDJPY")[0] > 0
    assert pair_news.pair_score(news(JPY=1), "USDJPY")[0] < 0

def test_unrelated_news_ignored():
    assert pair_news.pair_score(news(JPY=1), "GBPUSD") == (0.0, [])

def test_ai_outage_is_neutral(monkeypatch):
    monkeypatch.setattr(pair_news, "_rated_news", lambda: None)
    assert pair_news.get_pair_news("EURUSD")["avg"] == 0

def test_accuracy():
    base = {"entry": 100, "stop_loss": 99}
    r = summarize([{**base, "state": "tp2_hit", "final_pnl_pct": 2},
                   {**base, "state": "sl_hit", "final_pnl_pct": -1},
                   {**base, "state": "cancelled"}])
    assert (r["الصفقات"], r["نسبة النجاح %"], r["متوسط R"]) == (2, 50.0, 0.5)
