# Ziqio

A song stats analyst for musicians, labels and publishers. Paste a song's link and Ziqio shows:

- the song's real stream count on each platform that publishes one, and a plain "not published"
  where a platform does not
- what the song has earned on each platform, from your royalty report, or an estimate range where
  there is a real stream count and no report
- how its plays move day by day, once it has been tracked for more than a day
- whether it looks set to take off or stagnate, once there are enough real days to judge
- growth opportunities and promotion suggestions, each tied to the number that prompted it

Then ask it about any of that in plain language, in a conversation that keeps its thread.

## What kind of AI this is

Ziqio is a specialised analyst with its own trained models. It is not a general assistant of the
general chat-assistant kind, and it says so when asked something outside the song data it has.

- **Its own models, trained on this Mac in Python.** One reads what a question is about
  (`ml/ziqio_ml/questions.py`). One makes the take-off or stagnate call (`ml/ziqio_ml/model.py`).
- **Its own writing.** Answers are written by Ziqio's code from the numbers it compiled, so every
  figure it states is one it read or worked out, and estimates are labelled.
- **No hosted language model and no API key.** Free conversation about anything, the way those
  assistants do it, needs a large language model. One cannot be trained on a Mac; the realistic way
  to add it is a hosted model behind the chat, which costs money per use and needs a key. That is a
  decision for the owner and has not been made. Nothing in this folder connects to one.

Nothing shown for a link is sample data. Samples exist, are badged "Sample data", and only appear
when you ask for one.

## What is in this folder

| Folder | What it is | Language |
| --- | --- | --- |
| `ml/` | The take-off model: its features, the simulator it is trained on, training, the saved model | Python |
| `backend/` | Reads links and public pages, tracks counters, reads your exports, writes the answers | Python (FastAPI) |
| `mobile/` | The app: chat first, with the song and data screens, in the Liquid Glass look. Opens in Expo Go. | TypeScript (Expo, React Native) |
| `app/` | The first app, for the iOS Simulator. Kept as it was; no longer the main interface and not updated with the newer chat features. | Rust (Dioxus) |
| `tests/` | Tests, run against saved copies of the public pages in `tests/fixtures/` | Python (pytest) |
| `data/` | The songs you loaded, every reading of their counters, and your imported exports (SQLite). Kept out of git. | |

## Run it

```sh
./run-backend.sh     # starts the backend on http://127.0.0.1:8787 and leaves it running
./run-mobile.sh      # starts the app for Expo Go in tunnel mode (dev server on port 8088)
```

Open it in Expo Go with `exp://` followed by the host on the log's "Waiting on https://…" line
(`~/Library/Logs/expo-dev/ziqio.log`). The address changes each time that server restarts.
`./run-mobile.sh --lan` serves it on this Mac's Wi-Fi only.

The phone never talks to Python directly. The app asks the address it was loaded from, and the dev
server passes anything under `/__ziqio` on to the backend (`mobile/metro.config.js`). That is what
makes it work through a tunnel, and around this Mac's firewall, which blocks phones from Python.

The backend's log is `~/Library/Logs/ziqio/backend.log`; stop it with
`pkill -f "ziqio_backend.app:app"`. The older Rust app still builds with `./run-app.sh`.

The app opens on the song you loaded last. With no song yet, it opens on the box to paste a link
into.

## What a link gives, platform by platform

Paste one song's link from YouTube, YouTube Music, Spotify, Apple Music, SoundCloud or Deezer.
Ziqio reads the song's title, artist, length and release date from that link's own public page,
then looks for the same song elsewhere and compiles one row per platform.

| Platform | Streams | How the song is found | Money |
| --- | --- | --- | --- |
| YouTube | **Real.** Views and likes of the song's video, read live from its public page | Its link, or YouTube's search | Estimate, or actual from your report |
| YouTube Music | **Real.** Views and likes of the song's auto-generated "Topic" audio track | Its link, or YouTube's search | Estimate, or actual from your report |
| SoundCloud | **Real.** Plays, likes, comments and reposts, read live | Its link only (SoundCloud has no search that works without an account) | Estimate, or actual from your report |
| Spotify | **Not published.** Spotify shows play counts in its own app but does not offer them outside it. Your Spotify for Artists export fills this row with your real streams and daily listeners | Its link only (no search without an account) | Estimate from the export's streams, or actual from your report |
| Apple Music | **Not published.** No stream count for a song | Its link, or Apple's public search | Actual from your report only |
| Deezer | **Not published.** Its public "rank" (a popularity score out of 1,000,000) is shown, labelled as a rank, not streams | Its link, or Deezer's public search | Actual from your report only |
| Amazon Music, Tidal | **Not published.** | Not looked up | Actual from your report only |

Matching is on title, artist and length. A sure match is marked "Match", a weaker one "Possible
match" with the title and artist shown so you can check it, and one you gave yourself "Confirmed
by you". If a row shows the wrong song or says "not found", paste the right link for that platform
in the "Wrong or missing match?" box and Ziqio uses it from then on. A search can miss a song that
is there.

Not available from any link, and said so in the app: what a song really earned (private; it is in
your distributor's report), Spotify plays and daily listeners (in your Spotify for Artists export),
stream counts on Apple Music, Amazon Music, Tidal and Deezer, the YouTube comment count, and how
many TikTok or Instagram posts use a song (that needs a paid data provider).

Ziqio uses only public pages and public search, with no accounts, keys or unofficial tokens.

## Money: actual or estimate, never a guess presented as fact

- **Actual.** Import your distributor's royalty report and each platform row shows what the report
  says that platform paid for this song, with the months it covers. Where there is an actual
  figure, the estimate for that platform is dropped.
- **Estimate.** Where there is a real stream count and no actual figure, the row shows a range:
  the count multiplied by a low and a high per-stream rate. It is always labelled "Estimate".
- **Nothing.** Where there is no stream count and no report line, no money figure is shown.

The default rates are typical ranges reported in the industry press, not any platform's official
rates. No platform pays a fixed amount per stream; what is paid depends on the listener's country
and plan, and what reaches you depends on your distributor's cut and any splits.

| Platform | Low | High |
| --- | --- | --- |
| Spotify (streams in your export) | $0.003 | $0.005 |
| YouTube (video views) | $0.0007 | $0.002 |
| YouTube Music (audio track plays) | $0.001 | $0.008 |
| SoundCloud | $0.0025 | $0.004 |

Change them on the Song tab, under "Rates behind the estimates", to match your own statements.

## Plays per day, and the take-off call

A public counter only shows a running total. Ziqio stores every reading it takes, reads each loaded
song again when the backend starts and every 3 hours while it runs, and works out plays per day
from the difference between one day's last reading and the next day's. So:

- On the first day it says "Tracking started today" and shows the lifetime average per day since
  the page was published, labelled as an average. It does not make up a daily series.
- From the second day there are day-by-day numbers. If the backend was off for some days, that
  gap's total is shared evenly across the missed days and those days are marked as averaged.
- The backend has to be running for readings to be taken.

The take-off or stagnate call needs 14 days of real day-by-day numbers. Until then the app says
"Not enough days yet" and shows how many it has. It comes from tracking once the days add up, or
straight away from a Spotify for Artists export, which already has daily rows.

## Your own exports

On the Data tab, paste the whole file. Ziqio tells the kind from its column headings and says what
it expected if it does not recognise it.

- **Spotify for Artists timeline** (`date, streams, listeners, followers`): real Spotify streams
  and daily listeners for the loaded song.
- **Distributor royalty report**: needs a month or date column and an earnings column, and usually
  has a title and a store column. DistroKid and TuneCore reports work as they come. Only the rows
  whose title matches the loaded song are counted; other titles in the file are listed.
- **Daily rows per song** (`date, streams`, and optionally `song, listeners, revenue, spend, posts,
  likes, comments, shares`): opens as its own data, separate from a linked song.

## Growth opportunities and promotion suggestions

These are written by rules in `backend/ziqio_backend/suggestions.py` from the song's own numbers:
for example plays on YouTube with no YouTube line in your royalty report, no video found for the
song, the share of viewers who liked the video, the audio track outplaying the video, or the song
missing from a store's search. Each one states the number it is based on. They are suggestions,
not predictions, and a rule stays silent when the number it needs is missing. The thresholds are
rules of thumb chosen for this app.

## The model, and what it cannot claim yet

The take-off call comes from a gradient-boosted model that looks at a song's last 8 weeks: how fast
plays are growing and whether that is speeding up, how often listeners come back, and how far the
song is from its best week. "Take off" means the next 28 days average at least 1.5 times this
week's plays.

**It is trained on simulated songs, not on real release histories.** There was no real labelled
data to train on. `ml/ziqio_ml/simulate.py` invents songs of a few shapes and the model learns from
18,000 of them. On 6,000 simulated songs it had not seen, it calls 93% correctly (always answering
"stagnate" would score 85%); the full results are in `ml/artifacts/metrics.json`. That measures how
well it learned the simulation. It says nothing yet about real songs, so every call is provisional
until the model is retrained on real outcomes. The app says so wherever a call is shown.

The simulator is used for training and for the samples only. It never supplies a number for a
linked song.

Retrain with `.venv/bin/python -m ziqio_ml.train`.

## The answers

Ziqio's replies are written by its own code (`track_language.py` for a linked song, `language.py`
for daily rows) from the compiled numbers. There is no outside language model and no API key. A
song link typed into the chat loads that song. It answers about what is loaded and says so when
asked anything else.

**Understanding the question.** A small model of Ziqio's own (`ml/ziqio_ml/questions.py`) reads
which of 18 subjects a question is about: money, streams, daily plays, social, the take-off call,
growth, promotion, a wrong match, where numbers come from, what is missing, the model, the data, a
summary, help, a bare "why", a greeting, a thank-you, or none of these. It was trained on 662
questions written by hand for this app. On wordings held out of training it is right about 82% of
the time (the mean of five different held-out splits); matching key words alone gets about 54% on
the same questions. When the model is not sure, the key words decide. Every held-out wording was
also written for this app, so real questions will be harder than that score suggests. Retrain with
`.venv/bin/python -m ziqio_ml.questions`, which prints the score and the questions it got wrong.

**Keeping the thread.** The app sends back what the last answer was about. A follow-up such as
"and the money?", "what about Night Drive?" or a bare "why?" is read against that
(`backend/ziqio_backend/thread.py`). Without that context a follow-up is not guessed at.

**What to ask next.** Each reply comes with up to three questions related to it that have not been
asked yet in the conversation.

## Privacy

A link you paste is opened on that service's public page from this Mac, and the song's title and
artist are sent to YouTube's, Apple's and Deezer's public search to find the same song there. Your
exports and everything tracked stay on this Mac, in `data/`.

## Tests

```sh
.venv/bin/python -m pytest
```

In `mobile/`, `npx tsc --noEmit` and `npx expo lint` check the app.

The tests never use the network: `tests/fixtures/` holds copies of the public pages of one
well-known public song, saved on 2026-12-15 and cut down to the parts Ziqio reads.

## Checking the Rust app without tapping

The app reads these settings when it starts, which is how its screens were checked in the
simulator:

```sh
SIMCTL_CHILD_ZIQIO_LINK="https://youtu.be/dQw4w9WgXcQ" xcrun simctl launch "iPhone 16 Plus" com.ziqio.app
SIMCTL_CHILD_ZIQIO_TAB=chat SIMCTL_CHILD_ZIQIO_ASK="How do I promote it?" xcrun simctl launch "iPhone 16 Plus" com.ziqio.app
SIMCTL_CHILD_ZIQIO_SCROLL=1500 xcrun simctl launch "iPhone 16 Plus" com.ziqio.app
SIMCTL_CHILD_ZIQIO_SAMPLE=catalog xcrun simctl launch "iPhone 16 Plus" com.ziqio.app
```

## Set-up, if starting from a clean Mac

- Python: `uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -e ".[dev]"`
- Rust: install with rustup, then `rustup target add aarch64-apple-ios-sim aarch64-apple-ios`
- Dioxus CLI 0.7: `cargo binstall dioxus-cli` (or `cargo install dioxus-cli`)
- Xcode with an iOS simulator
