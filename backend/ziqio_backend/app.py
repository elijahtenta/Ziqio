"""Ziqio's backend service.

A song is loaded from its link:
    POST /api/link                   identify the song, find it on the other platforms, read its numbers
    GET  /api/tracks                 the songs loaded so far
    POST /api/tracks/{id}/open       open one again (reads its counters afresh if the last reading is old)
    DELETE /api/tracks/{id}          forget a song, with its readings and imported exports
    POST /api/tracks/{id}/platform   say which page is this song on a platform, by pasting that page's link
    POST /api/import                 the user's own exports: Spotify for Artists, a royalty report, or daily rows
    GET  /api/rates, POST /api/rates the per-stream ranges used for money estimates

    POST /api/chat                   ask about what is loaded; a link in the question loads that song
    GET  /api/health                 is the service up, and what model is loaded
    GET  /api/samples                built-in sample datasets (simulated, and labelled so)
    POST /api/analyze                analyze a sample, or daily rows

While it runs, the service reads every loaded song's public counters again every few hours, which
is what turns running totals into plays per day.

Run:  uvicorn ziqio_backend.app:app --host 127.0.0.1 --port 8787
"""
from __future__ import annotations

import asyncio
import logging
import os
from collections import OrderedDict
from contextlib import asynccontextmanager, suppress
from datetime import timedelta

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from ziqio_ml.model import TakeoffModel

from . import imports, language, sources, thread, track_language, track_view, tracks, understand
from .analyze import DEFAULT_MONEY_FLOOR, MODEL_NOTE, analyze
from .ingest import DataError, read_dataset
from .links import LinkError, find_link
from .samples import SAMPLES, sample_csv, sample_rows
from .tracking import Store, now_local

KEEP = 32  # analyses remembered for follow-up questions
REFRESH_HOURS = 3  # how often every loaded song's counters are read again
FRESH_FOR = timedelta(minutes=15)  # a reading newer than this is not taken again when a song is opened

log = logging.getLogger("ziqio")
state: dict = {"model": None, "store": None, "analyses": OrderedDict()}


def refresh_all() -> None:
    store: Store = state["store"]
    for track in store.list_tracks():
        for problem in tracks.refresh(store, track["id"], now_local()):
            log.warning("refresh of %s: %s", track["title"], problem)


async def _refresh_forever() -> None:
    while True:
        try:
            await asyncio.to_thread(refresh_all)
        except Exception:  # a failed round must not stop the next one
            log.exception("refreshing the loaded songs failed")
        await asyncio.sleep(REFRESH_HOURS * 3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["model"] = TakeoffModel.load()
    state["store"] = Store()
    state["analyses"] = OrderedDict()
    task = asyncio.create_task(_refresh_forever()) if os.environ.get("ZIQIO_REFRESH", "1") != "0" else None
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    state["store"].close()


app = FastAPI(title="Ziqio", lifespan=lifespan)


class AnalyzeRequest(BaseModel):
    sample: str | None = None  # id of a built-in sample
    data: str | list | dict | None = None  # CSV text, JSON text, or daily rows
    name: str | None = None
    money_floor: float = Field(DEFAULT_MONEY_FLOOR, gt=0)


class LinkRequest(BaseModel):
    url: str


class ImportRequest(BaseModel):
    data: str
    track_id: int | None = None  # the loaded song the export belongs to
    name: str | None = None


class RatesRequest(BaseModel):
    rates: dict[str, list[float]]
    track_id: int | None = None


class ChatRequest(BaseModel):
    question: str
    analysis_id: str | None = None
    # What the last answer was about, so a follow-up question can lean on it.
    last_intent: str | None = None
    last_songs: list[str] = []
    asked: list[str] = []  # subjects already answered in this conversation


def _remember(result: dict) -> dict:
    analyses = state["analyses"]
    analyses[result["id"]] = result
    while len(analyses) > KEEP:
        analyses.popitem(last=False)
    return result


def _track_result(track_id: int, problems: list[str] | None = None) -> dict:
    result = track_view.build(state["store"], track_id, state["model"], now_local(), problems)
    result["read"] = track_language.opening_read(result)
    result["suggestions"] = track_language.SUGGESTIONS
    return _remember(result)


def _data_result(rows, name: str, is_sample: bool, money_floor: float = DEFAULT_MONEY_FLOOR) -> dict:
    try:
        dataset = read_dataset(rows)
    except DataError as err:
        raise HTTPException(422, str(err)) from err
    result = analyze(dataset, state["model"], name=name, is_sample=is_sample, money_floor=money_floor)
    result["dataset"]["kind"] = "sample" if is_sample else "data"
    result["read"] = language.opening_read(result)
    result["suggestions"] = language.SUGGESTIONS
    return _remember(result)


def _load_link(url: str) -> dict:
    try:
        track_id, problems = tracks.add_link(state["store"], url, now_local())
    except LinkError as err:
        raise HTTPException(422, str(err)) from err
    except sources.SourceError as err:
        raise HTTPException(502, f"I could not read that link's page. {err}") from err
    return _track_result(track_id, problems)


def _need_track(track_id: int) -> dict:
    track = state["store"].get_track(track_id)
    if track is None:
        raise HTTPException(404, "That song is not loaded any more. Paste its link again.")
    return track


@app.get("/api/health")
def health():
    metrics = state["model"].metrics
    return {"status": "ok", "tracked_songs": len(state["store"].list_tracks()),
            "model": {"note": MODEL_NOTE, **{k: metrics.get(k) for k in
            ("trained_on", "trained_at", "accuracy", "roc_auc", "songs_train", "songs_test", "label")}},
            "question_model": understand.info()}


# ---------- a song from its link ----------

@app.post("/api/link")
def load_link(request: LinkRequest):
    return _load_link(request.url)


@app.get("/api/tracks")
def list_tracks():
    now = now_local()
    out = []
    for t in state["store"].list_tracks():
        checked = track_view.when_words(now.fromisoformat(t["last_checked"]), now) if t["last_checked"] else ""
        out.append({"track_id": t["id"], "title": t["title"], "artist": t["artist"] or "",
                    "service_name": tracks.PLATFORM_NAMES.get(t["service"], t["service"]), "checked_words": checked})
    return out


@app.post("/api/tracks/{track_id}/open")
def open_track(track_id: int):
    _need_track(track_id)
    store: Store = state["store"]
    now = now_local()
    newest = max((when for _, when in store.latest(track_id).values()), default=None)
    problems = tracks.refresh(store, track_id, now) if newest is None or now - newest > FRESH_FOR else []
    store.touch(track_id, now)
    return _track_result(track_id, problems)


@app.delete("/api/tracks/{track_id}")
def remove_track(track_id: int):
    _need_track(track_id)
    state["store"].remove_track(track_id)
    return {"removed": track_id}


@app.post("/api/tracks/{track_id}/platform")
def set_platform(track_id: int, request: LinkRequest):
    _need_track(track_id)
    try:
        tracks.set_platform_link(state["store"], track_id, request.url, now_local())
    except LinkError as err:
        raise HTTPException(422, str(err)) from err
    except sources.SourceError as err:
        raise HTTPException(502, f"I could not read that link's page. {err}") from err
    return _track_result(track_id)


@app.post("/api/import")
def import_export(request: ImportRequest):
    try:
        kind = imports.detect(request.data)
        if kind == "daily":
            return _data_result(request.data, request.name or "Your data", is_sample=False)
        if request.track_id is None:
            if kind == "s4a":  # a Spotify timeline on its own is still a real daily series
                return _data_result(request.data, request.name or "Spotify for Artists export", is_sample=False)
            raise HTTPException(422, "That is a royalty report. Paste the song's link first, so I know which song's "
                                     "rows to read, then import the report again.")
        track = _need_track(request.track_id)
        if kind == "s4a":
            state["store"].save_import(track["id"], "s4a", imports.read_s4a(request.data), now_local())
        else:
            state["store"].save_import(track["id"], "royalties", imports.read_royalties(request.data), now_local())
    except DataError as err:
        raise HTTPException(422, str(err)) from err
    return _track_result(request.track_id)


@app.get("/api/rates")
def get_rates():
    rates = track_view.get_rates(state["store"])
    return [{"platform": p, "name": tracks.PLATFORM_NAMES[p], "low": low, "high": high} for p, (low, high) in rates.items()]


@app.post("/api/rates")
def set_rates(request: RatesRequest):
    try:
        track_view.set_rates(state["store"], request.rates)
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    if request.track_id is not None:
        _need_track(request.track_id)
        return _track_result(request.track_id)
    return get_rates()


# ---------- questions ----------

CORRECTION_WORDS = ("correct", "right one", "right link", "right video", "right song", "this is the", "this is my",
                    "use this", "is my", "my video", "my song", "instead", "not the")


@app.post("/api/chat")
def chat(request: ChatRequest):
    """One turn of the conversation, with up to three questions worth asking next."""
    reply = _chat(request)
    after = reply.get("analysis") or (state["analyses"].get(request.analysis_id) if request.analysis_id else None)
    reply["next"] = thread.next_questions(after, reply["intent"], request.asked)
    return reply


def _chat(request: ChatRequest) -> dict:
    analysis = state["analyses"].get(request.analysis_id) if request.analysis_id else None
    link = find_link(request.question)
    if link:
        # A link typed into the chat loads that song. If a song is already open and the message says
        # the link is the right page for it, the link corrects that song instead.
        track = (analysis or {}).get("track")
        wording = request.question.lower()
        if track and any(word in wording for word in CORRECTION_WORDS):
            result = set_platform(track["track_id"], LinkRequest(url=link))
            return {"intent": "correction", "songs": [track["title"]], "analysis": result,
                    "answer": "\n\n".join(result["read"])}
        result = _load_link(link)
        return {"intent": "link", "songs": [result["track"]["title"]], "analysis": result,
                "answer": "\n\n".join(result["read"])}
    if analysis is None:
        if request.analysis_id:
            raise HTTPException(404, "That analysis is no longer in memory. Load the song or the data again.")
        return {"intent": "empty", "songs": [],
                "answer": "Nothing is loaded yet. Paste a song link (YouTube, YouTube Music, Spotify, Apple Music, "
                          "SoundCloud or Deezer) and I will read its real numbers."}
    context = {"intent": request.last_intent, "songs": request.last_songs}
    if analysis.get("track"):
        return track_language.answer(request.question, analysis, context)
    return language.answer(request.question, analysis, context)


# ---------- samples and daily rows ----------

@app.get("/api/samples")
def samples():
    return [{"id": key, "name": s["name"], "description": s["description"], "songs": len(s["songs"])}
            for key, s in SAMPLES.items()]


@app.get("/api/samples/{sample_id}/csv", response_class=PlainTextResponse)
def sample_as_csv(sample_id: str):
    if sample_id not in SAMPLES:
        raise HTTPException(404, f"No sample called {sample_id!r}.")
    return sample_csv(sample_id)


@app.post("/api/analyze")
def analyze_data(request: AnalyzeRequest):
    if request.sample is not None:
        if request.sample not in SAMPLES:
            raise HTTPException(404, f"No sample called {request.sample!r}.")
        return _data_result(sample_rows(request.sample), SAMPLES[request.sample]["name"], True, request.money_floor)
    if request.data is None:
        raise HTTPException(422, "Give either a sample id or data.")
    return _data_result(request.data, request.name or "Your data", False, request.money_floor)
