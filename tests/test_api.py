import pytest
from fastapi.testclient import TestClient

from ziqio_backend.app import app
from ziqio_backend.samples import sample_csv


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_names_the_model_and_what_it_was_trained_on(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["model"]["trained_on"].startswith("simulated")
    assert "simulated" in body["model"]["note"]


def test_samples_are_listed_and_marked_as_simulated(client):
    samples = client.get("/api/samples").json()
    assert {s["id"] for s in samples} == {"catalog", "single"}
    assert all("simulated" in s["name"] for s in samples)
    assert client.get("/api/samples/catalog/csv").text.startswith("song,artist,date,streams")
    assert client.get("/api/samples/nope/csv").status_code == 404


def test_analyzing_a_sample_returns_the_analysis_and_the_read(client):
    body = client.post("/api/analyze", json={"sample": "catalog"}).json()
    assert body["dataset"]["is_sample"] is True
    assert len(body["songs"]) == 6
    assert isinstance(body["read"], list) and all(isinstance(p, str) for p in body["read"])
    assert body["suggestions"]
    song = body["songs"][0]
    assert {"title", "money", "listeners", "social", "call", "spark"} <= set(song)


def test_a_question_about_an_analysis_is_answered(client):
    analysis = client.post("/api/analyze", json={"sample": "catalog"}).json()
    reply = client.post("/api/chat", json={"analysis_id": analysis["id"], "question": "which songs make money?"}).json()
    assert reply["intent"] == "money" and "Making money" in reply["answer"]


def test_pasted_csv_is_analyzed_as_the_users_own_data(client):
    body = client.post("/api/analyze", json={"data": sample_csv("single"), "name": "My single"}).json()
    assert body["dataset"]["name"] == "My single" and body["dataset"]["is_sample"] is False
    assert len(body["songs"]) == 1


def test_bad_requests_say_what_is_wrong(client):
    bad = client.post("/api/analyze", json={"data": "song,streams\nA,5\n"})
    assert bad.status_code == 422 and "No date column" in bad.json()["detail"]
    assert client.post("/api/analyze", json={}).status_code == 422
    assert client.post("/api/analyze", json={"sample": "nope"}).status_code == 404
    gone = client.post("/api/chat", json={"analysis_id": "missing", "question": "hi"})
    assert gone.status_code == 404 and "again" in gone.json()["detail"]


# ---------- songs from links ----------

SPOTIFY_LINK = "https://open.spotify.com/track/4PTG3Z6ehGkBFwjybzWkR8"


def test_a_pasted_link_returns_that_songs_real_numbers_and_never_a_sample(client, pages):
    body = client.post("/api/link", json={"url": SPOTIFY_LINK}).json()
    assert body["dataset"]["is_sample"] is False and body["dataset"]["kind"] == "link"
    assert body["dataset"]["name"] == "Never Gonna Give You Up by Rick Astley"
    assert body["songs"] == []  # none of the sample catalog's songs
    track = body["track"]
    assert [row["name"] for row in track["platforms"]][:4] == ["Spotify", "Apple Music", "YouTube", "YouTube Music"]
    assert track["platforms"][2]["streams"] == 1847094203
    assert body["read"][0].startswith("These are real numbers")
    assert body["suggestions"] == ["How many streams on each platform?", "How much money has it made?",
                                   "How can it earn more?", "How do I promote it?"]


def test_a_link_typed_into_the_chat_loads_that_song(client, pages):
    reply = client.post("/api/chat", json={"question": f"how is {SPOTIFY_LINK} doing?"}).json()
    assert reply["intent"] == "link" and reply["analysis"]["track"]["title"] == "Never Gonna Give You Up"
    follow = client.post("/api/chat", json={"analysis_id": reply["analysis"]["id"],
                                            "question": "how much money has it made?"}).json()
    assert follow["intent"] == "money" and "Estimates, not earnings" in follow["answer"]


def test_a_question_with_nothing_loaded_asks_for_a_link(client):
    reply = client.post("/api/chat", json={"question": "which songs make money?"}).json()
    assert reply["intent"] == "empty" and "Paste a song link" in reply["answer"]


def test_loaded_songs_are_listed_and_can_be_opened_again(client, pages):
    first = client.post("/api/link", json={"url": SPOTIFY_LINK}).json()
    listed = client.get("/api/tracks").json()
    assert [t["title"] for t in listed] == ["Never Gonna Give You Up"]  # pasted in several tests, kept once
    again = client.post(f"/api/tracks/{first['track']['track_id']}/open").json()
    assert again["track"]["title"] == "Never Gonna Give You Up"
    assert client.post("/api/tracks/9999/open").status_code == 404


def test_a_platform_can_be_corrected_by_pasting_its_link(client, pages):
    track_id = client.post("/api/link", json={"url": SPOTIFY_LINK}).json()["track"]["track_id"]
    body = client.post(f"/api/tracks/{track_id}/platform",
                       json={"url": "https://soundcloud.com/rick-astley-official/cry-for-help-reimagined-3"}).json()
    soundcloud = next(row for row in body["track"]["platforms"] if row["platform"] == "soundcloud")
    assert soundcloud["match_words"] == "Confirmed by you" and soundcloud["streams"] == 453


def test_exports_are_recognised_and_attached_to_the_loaded_song(client, pages):
    track_id = client.post("/api/link", json={"url": SPOTIFY_LINK}).json()["track"]["track_id"]
    report = "Sale Month,Store,Title,Earnings (USD)\n2026-10,Spotify,Never Gonna Give You Up,150.00\n"
    body = client.post("/api/import", json={"data": report, "track_id": track_id}).json()
    spotify = next(row for row in body["track"]["platforms"] if row["platform"] == "spotify")
    assert spotify["money"] == {"kind": "actual", "amount": 150.0, "period": "Oct 2026"}
    timeline = "date,listeners,streams,followers\n" + "".join(
        f"2026-11-{d:02d},{800 + d},{1200 + d},{5000 + d}\n" for d in range(1, 21))
    body = client.post("/api/import", json={"data": timeline, "track_id": track_id}).json()
    spotify = next(row for row in body["track"]["platforms"] if row["platform"] == "spotify")
    assert spotify["streams_kind"] == "export" and body["track"]["call_status"]["ready"] is True


def test_imports_that_cannot_be_used_say_why(client):
    unknown = client.post("/api/import", json={"data": "name,colour\nx,blue\n"})
    assert unknown.status_code == 422 and "don't recognise" in unknown.json()["detail"]
    report = "Sale Month,Store,Title,Earnings (USD)\n2026-10,Spotify,My Song,1.00\n"
    orphan = client.post("/api/import", json={"data": report})
    assert orphan.status_code == 422 and "Paste the song's link first" in orphan.json()["detail"]
    daily = client.post("/api/import", json={"data": "song,date,streams\nA,2026-11-01,5\n"}).json()
    assert daily["dataset"]["kind"] == "data" and daily["dataset"]["is_sample"] is False


def test_rates_can_be_read_and_changed(client, pages):
    track_id = client.post("/api/link", json={"url": SPOTIFY_LINK}).json()["track"]["track_id"]
    rates = {r["platform"]: r for r in client.get("/api/rates").json()}
    assert rates["spotify"]["low"] == 0.003 and rates["spotify"]["name"] == "Spotify"
    body = client.post("/api/rates", json={"rates": {"youtube": [0.001, 0.002]}, "track_id": track_id}).json()
    youtube = next(row for row in body["track"]["platforms"] if row["platform"] == "youtube")
    assert youtube["money"]["rate_low"] == 0.001
    assert client.post("/api/rates", json={"rates": {"youtube": [2, 3]}}).status_code == 422
    client.post("/api/rates", json={"rates": {"youtube": [0.0007, 0.002]}})  # back to the default for other tests


def test_links_that_cannot_be_read_say_so(client, pages, monkeypatch):
    album = client.post("/api/link", json={"url": "https://open.spotify.com/album/6eUW0wxWtzkFdaEFsTJto6"})
    assert album.status_code == 422 and "Spotify album link" in album.json()["detail"]

    from ziqio_backend import sources

    def down(url):
        raise sources.SourceError("open.spotify.com could not be reached (timed out).")
    monkeypatch.setattr("ziqio_backend.sources.http_get", down)
    unreachable = client.post("/api/link", json={"url": "https://open.spotify.com/track/0000000000000000000000"})
    assert unreachable.status_code == 502 and "could not be reached" in unreachable.json()["detail"]


def test_samples_are_marked_as_samples(client):
    body = client.post("/api/analyze", json={"sample": "catalog"}).json()
    assert body["dataset"]["kind"] == "sample" and body["dataset"]["is_sample"] is True
    assert "track" not in body


def test_a_loaded_song_can_be_removed_with_its_readings(client, pages):
    track_id = client.post("/api/link", json={"url": SPOTIFY_LINK}).json()["track"]["track_id"]
    assert client.delete(f"/api/tracks/{track_id}").json() == {"removed": track_id}
    assert client.get("/api/tracks").json() == []
    assert client.post(f"/api/tracks/{track_id}/open").status_code == 404
    assert client.delete(f"/api/tracks/{track_id}").status_code == 404
