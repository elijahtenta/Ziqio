import pytest

from ziqio_ml.model import TakeoffModel
from ziqio_backend.analyze import analyze
from ziqio_backend.ingest import read_dataset
from ziqio_backend.samples import SAMPLES, sample_rows

MODEL = TakeoffModel.load()


def rows(title, days, streams=100, revenue=None, spend=None, listeners=None):
    out = []
    for i in range(days):
        row = {"song": title, "date": f"2026-03-{i + 1:02d}", "streams": streams}
        if revenue is not None:
            row["revenue"] = revenue
        if spend is not None:
            row["spend"] = spend
        if listeners is not None:
            row["listeners"] = listeners
        out.append(row)
    return out


def by_title(analysis):
    return {song["title"]: song for song in analysis["songs"]}


def test_money_status_follows_the_28_day_floor():
    data = rows("Earner", 28, revenue=5.0) + rows("Small", 28, revenue=1.0) + rows("None", 28, revenue=0.1)
    songs = by_title(analyze(read_dataset(data), MODEL))
    assert songs["Earner"]["money"]["revenue_28"] == 140.0 and songs["Earner"]["money"]["status"] == "earning"
    assert songs["Small"]["money"]["status"] == "small"
    assert songs["None"]["money"]["status"] == "not_earning"
    assert sum(s["money"]["share"] for s in songs.values()) == pytest.approx(1.0, abs=0.01)


def test_the_floor_can_be_changed_and_is_scaled_for_short_histories():
    songs = by_title(analyze(read_dataset(rows("A", 28, revenue=5.0)), MODEL, money_floor=500))
    assert songs["A"]["money"]["status"] == "small"
    # 14 days at $4 is $56: half the 28-day floor of $100, so it counts as earning.
    songs = by_title(analyze(read_dataset(rows("B", 14, revenue=4.0)), MODEL))
    assert songs["B"]["money"]["span_days"] == 14 and songs["B"]["money"]["status"] == "earning"


def test_spend_turns_the_money_read_into_profit_or_loss():
    data = rows("Up", 28, revenue=5.0, spend=1.0) + rows("Down", 28, revenue=1.0, spend=5.0)
    songs = by_title(analyze(read_dataset(data), MODEL))
    assert songs["Up"]["money"]["status"] == "profit" and songs["Up"]["money"]["net_28"] == 112.0
    assert songs["Down"]["money"]["status"] == "loss"


def test_no_revenue_column_means_no_money_claim():
    song = analyze(read_dataset(rows("A", 20)), MODEL)["songs"][0]
    assert song["money"]["status"] == "unknown" and not song["money"]["has_revenue"]


def test_a_short_history_gets_no_call_and_says_why():
    song = analyze(read_dataset(rows("New", 10)), MODEL)["songs"][0]
    assert song["call"] is None
    assert "at least 14 days" in song["no_call_reason"]


def test_listener_change_is_this_week_against_last():
    data = [{"song": "A", "date": f"2026-03-{i + 1:02d}", "streams": 100, "listeners": 100 if i < 7 else 150}
            for i in range(14)]
    li = analyze(read_dataset(data), MODEL)["songs"][0]["listeners"]
    assert (li["avg_7"], li["prev_avg_7"], li["change_pct"]) == (150.0, 100.0, 50.0)
    assert li["basis"] == "listeners"


def test_the_sample_catalog_gets_a_call_with_reasons_for_every_song():
    analysis = analyze(read_dataset(sample_rows("catalog")), MODEL, name=SAMPLES["catalog"]["name"], is_sample=True)
    assert analysis["dataset"]["is_sample"] and analysis["dataset"]["songs"] == 6
    assert "simulated" in analysis["model"]["note"]
    for song in analysis["songs"]:
        call = song["call"]
        assert call["label"] in ("take_off", "stagnate")
        assert 0.01 <= call["probability"] <= 0.99
        assert call["reasons"], song["title"]
        assert len(song["spark"]) <= 56
    labels = {song["call"]["label"] for song in analysis["songs"]}
    assert labels == {"take_off", "stagnate"}  # the sample shows both kinds of call
