"""Growth opportunities and promotion suggestions for one song, written from its real numbers.

Each one is a plain rule: a number or a gap that was measured, and what a song's owner could do
about it. Every suggestion says which number prompted it. They are suggestions, not predictions,
and a rule stays silent when the number it needs is missing. The thresholds are rules of thumb
chosen for this app, not industry standards.
"""
from __future__ import annotations

from datetime import date

WORTH_NOTING = 10_000  # plays below this are too few to build a suggestion on
HIGH_LIKE_RATE = 0.04  # likes per view at or above this count as a strong response
LOW_LIKE_RATE = 0.01  # and at or below this as a weak one
MIN_VIEWS_FOR_RATE = 1_000


def _n(value) -> str:
    return f"{value:,.0f}"


def _pct(value) -> str:
    return f"{value * 100:.1f}%"


def build(song: dict, rows: dict[str, dict], spotify: dict | None, royalties: dict | None,
          tracking: dict | None, rates: dict[str, list[float]], today: date, actual: dict[str, float] | None = None) -> dict:
    """`rows` is the per-platform table keyed by platform, and `actual` what the royalty report
    says each platform paid ("other" for stores without a row); see track_view.build."""
    growth: list[dict] = []
    promotion: list[dict] = []

    def add(to: list, title: str, text: str, because: str) -> None:
        to.append({"title": title, "text": text, "because": because})

    video, audio, cloud = rows["youtube"], rows["youtube_music"], rows["soundcloud"]
    video_views = video["streams"] if video["found"] else None
    audio_views = audio["streams"] if audio["found"] else None
    youtube_total = (video_views or 0) + (audio_views or 0)
    public_total = youtube_total + ((cloud["streams"] or 0) if cloud["found"] else 0)
    likes = next((x["value"] for x in video.get("extra", []) if x["name"] == "Likes"), None)
    like_rate = likes / video_views if likes is not None and video_views and video_views >= MIN_VIEWS_FOR_RATE else None
    actual = actual or {}
    age_days = (today - date.fromisoformat(song["release_date"])).days if song.get("release_date") else None

    # ---------- growth: more revenue from this song ----------

    if royalties and royalties["matched"] != "none" and youtube_total >= WORTH_NOTING \
            and "youtube" not in actual and "youtube_music" not in actual:
        add(growth, "Check that YouTube is paying you",
            "Your royalty report has no YouTube line for this song. Ask your distributor whether YouTube Music "
            "delivery and Content ID are switched on for it; without them these plays earn you nothing.",
            f"{_n(youtube_total)} plays on YouTube, and no YouTube earnings in the royalty report you loaded.")
    elif not royalties and youtube_total >= WORTH_NOTING:
        add(growth, "Make sure YouTube plays are monetised",
            "YouTube only pays for a song when Content ID is on for it and the video is monetised. Your distributor "
            "switches Content ID on; an Official Artist Channel ties your videos and the audio track together. "
            "Load your royalty report and I can check whether YouTube money is arriving.",
            f"{_n(youtube_total)} plays on YouTube, and no royalty report loaded to confirm they pay.")

    if video_views and video_views >= WORTH_NOTING and video_views >= 10 * (audio_views or 0):
        low, high = rates["youtube"]
        s_low, s_high = rates["spotify"]
        add(growth, "Move video viewers to the streaming version",
            f"A video view is estimated here at ${low:.4f} to ${high:.4f}, a Spotify stream at ${s_low:.4f} to "
            f"${s_high:.4f}. Put one link to the song on every streaming service in the video's description, "
            "pinned comment and end screen.",
            f"{_n(video_views)} views on the video against {_n(audio_views or 0)} plays of the audio track.")

    if actual and len(actual) >= 2:
        total = sum(actual.values())
        top_name, top = max(actual.items(), key=lambda kv: kv[1])
        if total > 0 and top_name in rows and top / total >= 0.7:
            add(growth, f"Earnings lean on {rows[top_name]['name']}",
                f"The other stores together brought in ${total - top:,.2f}. Make sure the song is on your profile on "
                "each of them, and pitch it to their playlists through your distributor.",
                f"{top / total:.0%} of this song's reported earnings come from {rows[top_name]['name']}.")

    missing = [rows[name]["name"] for name in ("apple", "deezer") if not rows[name]["found"]]
    if missing:
        add(growth, f"Not found on {' or '.join(missing)}",
            "If the song is not there, delivering it to every store through your distributor is the simplest "
            "extra income. A search can miss a song, so if it is there, paste its link and I will attach it.",
            f"0 matches for this title and artist in the public search of {' or '.join(missing)}.")

    if not spotify and not royalties and rows["spotify"]["found"]:
        counted = f"the only real count so far is {_n(public_total)} public plays" if public_total else "there is no real count yet"
        add(growth, "See what each platform really pays",
            "Import your Spotify for Artists export and your distributor's royalty report on the Data tab. With them "
            "I can show what this song earns on each platform and where the gap is, in place of estimates.",
            f"0 exports loaded for this song; {counted}.")

    if public_total >= WORTH_NOTING:
        add(growth, "Collect the songwriter's share",
            "Streams earn songwriting royalties on top of what a distributor pays, and they are collected separately. "
            "If you wrote the song, register it with your performing rights organisation and a publishing "
            "administrator so that share reaches you.",
            f"{_n(public_total)} public plays counted across YouTube and SoundCloud.")

    if like_rate is not None and like_rate >= HIGH_LIKE_RATE:
        add(growth, "Sell to the people who respond",
            "Listeners who like a song are the ones who buy. Link merch, tickets or a direct-sale page from the "
            "video's description and a pinned comment.",
            f"{_pct(like_rate)} of the video's viewers liked it ({_n(likes)} of {_n(video_views)}), which counts as high here.")

    # ---------- promotion: reach, and connecting with people ----------

    if not video["found"] and audio["found"]:
        add(promotion, "Give the song a video",
            "The song is on YouTube only as its automatic audio track. A video gives people something to share and "
            "connect with: a performance, a lyric video or a visualiser all work. Cut 15 to 30 second vertical "
            "clips of the hook from it for Shorts, Reels and TikTok.",
            f"No video found in YouTube's search; the audio track has {_n(audio_views or 0)} plays.")
    elif not video["found"] and not audio["found"]:
        add(promotion, "Put the song on YouTube",
            "I could not find this song on YouTube at all. It is the one large platform where anyone can see a "
            "song's plays, and a video is the easiest thing to share. If it is there, paste its link.",
            "No video and no audio track found in YouTube's search for this title and artist.")

    if like_rate is not None and like_rate >= HIGH_LIKE_RATE:
        add(promotion, "It connects, so widen the reach",
            "The people who find it respond to it, so the limit is how many find it. Post the hook as short "
            "vertical clips, pitch it to playlists, and ask artists with a similar audience to share it.",
            f"{_pct(like_rate)} of viewers liked the video; {_pct(HIGH_LIKE_RATE)} or more counts as high here.")
    elif like_rate is not None and like_rate <= LOW_LIKE_RATE:
        add(promotion, "Seen, but not reacted to",
            "People are watching without responding. Try a new thumbnail and title, get to the hook in the first "
            "seconds, and tell the story behind the song in the description and a pinned comment so there is "
            "something to connect with.",
            f"{_pct(like_rate)} of viewers liked the video; {_pct(LOW_LIKE_RATE)} or less counts as low here.")

    if like_rate is not None and LOW_LIKE_RATE < like_rate < HIGH_LIKE_RATE:
        add(promotion, "Give viewers more to connect with",
            "The response to the video is middling. Tell the story behind the song where viewers will see it: "
            "the description, a pinned comment, and a short clip about how it was made or what it is about.",
            f"{_pct(like_rate)} of viewers liked the video ({_n(likes)} of {_n(video_views)}); between "
            f"{_pct(LOW_LIKE_RATE)} and {_pct(HIGH_LIKE_RATE)} counts as middling here.")

    if video_views and video_views >= WORTH_NOTING and video_views >= 5 * (audio_views or 0):
        add(promotion, "The video is how people find this song",
            "Lead with video. Cut 15 to 30 second vertical clips of the hook for Shorts, Reels and TikTok, and follow "
            "the video with more to watch: a live take, a lyric video, behind the scenes.",
            f"{_n(video_views)} views of the video against {_n(audio_views or 0)} plays of the audio track on YouTube.")

    if video_views and audio_views and audio_views >= 2 * video_views and audio_views >= WORTH_NOTING:
        add(promotion, "The audio travels further than the video",
            "More people play the song than watch its video, so the video is not what brings them. A new visual "
            "(a live session, a lyric video, behind the scenes) gives listeners a reason to watch and share.",
            f"{_n(audio_views)} plays of the audio track against {_n(video_views)} views of the video.")

    if age_days is not None and 0 <= age_days <= 30 and public_total > 0:
        add(promotion, "It is still new",
            "A song gets most of its attention in its first weeks. Concentrate your posts now: a clip a day, "
            "and ask listeners to save it and add it to their playlists.",
            f"Released {age_days} day{'s' if age_days != 1 else ''} ago.")

    if spotify:
        streams, listeners = spotify["streams"]["avg_7"], spotify["listeners"]["avg_7"]
        if spotify["listeners"]["has_listeners"] and streams and listeners:
            per_listener = streams / listeners
            if per_listener >= 1.8:
                add(promotion, "Spotify listeners come back to it",
                    "Repeat listening is the sign a song connects. It needs new listeners more than anything else: "
                    "pitch playlists and share it beyond your own followers.",
                    f"{per_listener:.1f} streams per listener over the last 7 days of your Spotify export.")
            elif per_listener < 1.3:
                add(promotion, "Most Spotify listeners play it once",
                    "Listeners are not returning to it. Put it at the top of your own playlists and profile, and "
                    "pair it with content that gives it a story: the making of it, what it is about, a live take.",
                    f"{per_listener:.1f} streams per listener over the last 7 days of your Spotify export.")

    if tracking and tracking.get("last_7") is not None and tracking.get("prev_7"):
        change = tracking["last_7"] / tracking["prev_7"] - 1
        if change >= 0.2:
            add(promotion, "Plays are rising, so post now",
                "Attention is easier to add to than to start. Put out new clips this week while it is moving.",
                f"{tracking['name']} are up {change:.0%} on the week before ({_n(tracking['last_7'])} a day against "
                f"{_n(tracking['prev_7'])}).")
            if age_days is not None and age_days > 365:
                add(growth, "An older song is picking up",
                    "Catalogue songs that start moving are worth a push: pitch it to playlists again and re-share it.",
                    f"Released {age_days // 365} year{'s' if age_days >= 730 else ''} ago, with daily plays up {change:.0%} "
                    "on the week before.")
        elif change <= -0.2:
            add(promotion, "Plays are slowing",
                "Give people a new reason to come back to it: a new clip, a remix, a live version or a collaboration.",
                f"{tracking['name']} are down {abs(change):.0%} on the week before.")

    note = ""
    if not growth and not promotion:
        note = "There are too few real numbers for this song yet to base suggestions on."
    return {"growth": growth, "promotion": promotion, "note": note}
