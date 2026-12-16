import pytest

from ziqio_backend import sources
from ziqio_backend.sources import Candidate, SongInfo, SourceError

from conftest import fixture_text


def test_a_youtube_video_page_gives_views_likes_and_publish_date():
    video = sources.parse_youtube_watch(fixture_text("youtube_watch.html"))
    assert video.video_id == "dQw4w9WgXcQ"
    assert video.title.startswith("Rick Astley - Never Gonna Give You Up")
    assert video.channel == "Rick Astley"
    assert video.views == 1847094203 and video.likes == 19542478
    assert video.published == "2009-10-24" and video.duration == 213.0
    assert video.art_track is False


def test_the_auto_generated_audio_track_is_told_apart_from_a_video():
    video = sources.parse_youtube_watch(fixture_text("youtube_watch_topic.html"))
    assert video.art_track is True
    assert (video.title, video.channel) == ("Never Gonna Give You Up", "Rick Astley")  # " - Topic" is dropped
    assert video.views == 147478919


def test_a_page_without_a_video_says_so():
    with pytest.raises(SourceError):
        sources.parse_youtube_watch("<html><body>nothing here</body></html>")


def test_youtube_search_results_carry_title_channel_and_length():
    found = sources.parse_youtube_search(fixture_text("youtube_search.html"))
    assert found[0] == Candidate("dQw4w9WgXcQ", "Rick Astley - Never Gonna Give You Up (Official Video) (4K Remaster)",
                                 "Rick Astley", 214.0)
    assert len(found) == 8


def test_the_artists_own_video_is_picked_over_other_uploads_and_versions():
    found = sources.parse_youtube_search(fixture_text("youtube_search.html"))
    picked, grade = sources.pick_video(found, "Never Gonna Give You Up", "Rick Astley", 213.6)
    assert (picked.video_id, grade) == ("dQw4w9WgXcQ", "match")
    # With that one set aside, the next is still on the artist's channel, never the lyric or live uploads.
    picked, _ = sources.pick_video(found, "Never Gonna Give You Up", "Rick Astley", 213.6, skip={"dQw4w9WgXcQ"})
    assert picked.channel == "Rick Astley"
    assert sources.pick_video(found, "A Song Nobody Uploaded", "Rick Astley", 200) is None


def test_a_video_on_someone_elses_channel_is_only_a_possible_match():
    uploads = [Candidate("abc", "Some Artist - My Song (Official Video)", "A Fan Channel", 200.0)]
    picked, grade = sources.pick_video(uploads, "My Song", "Some Artist", 198.0)
    assert (picked.video_id, grade) == ("abc", "possible")
    covers = [Candidate("xyz", "My Song (Cover) - Some Artist", "Another Singer", 200.0)]
    assert sources.pick_video(covers, "My Song", "Some Artist", 198.0) is None


def test_spotify_gives_who_and_when_but_no_numbers():
    song = sources.parse_spotify_embed(fixture_text("spotify_embed.html"))
    assert (song.title, song.artist, song.release_date) == ("Never Gonna Give You Up", "Rick Astley", "1987-11-16")
    assert song.duration == pytest.approx(213.573)
    assert song.counters == {}


def test_apple_music_gives_who_and_when_but_no_numbers():
    song = sources.parse_apple_page(fixture_text("apple_song.html"))
    assert (song.title, song.artist, song.release_date) == ("Never Gonna Give You Up", "Rick Astley", "1987-07-27")
    assert song.counters == {}


def test_apples_search_returns_songs_with_their_links_and_lengths():
    songs = sources.parse_itunes_search(fixture_text("itunes_search.json"))
    first = songs[0]
    assert (first.title, first.artist, first.ext_id) == ("Never Gonna Give You Up", "Rick Astley", "1559885421")
    assert first.duration == pytest.approx(213.573)
    assert first.url.startswith("https://music.apple.com/us/album/never-gonna-give-you-up/") and "uo=" not in first.url


def test_soundcloud_gives_plays_likes_comments_and_reposts():
    song = sources.parse_soundcloud_page(fixture_text("soundcloud_track.html"))
    assert song.title == "Cry for Help (Reimagined)" and song.artist == "Rick Astley"
    assert song.counters == {"plays": 453, "likes": 40, "comments": 0, "reposts": 1}


def test_deezer_gives_a_rank_and_the_isrc():
    song = sources.parse_deezer_track(fixture_text("deezer_track.json"))
    assert (song.title, song.artist, song.isrc) == ("Never Gonna Give You Up", "Rick Astley", "GBARL9300135")
    assert song.counters == {"rank": 697800}
    with pytest.raises(SourceError):
        sources.parse_deezer_track('{"error": {"type": "DataException", "message": "no data"}}')


def test_the_same_recording_is_matched_on_title_artist_and_length():
    same = SongInfo("Never Gonna Give You Up", "Rick Astley", duration=213.0)
    assert sources.match_strength("Never Gonna Give You Up", "Rick Astley", 213.6, same) == "match"
    assert sources.match_strength("Never Gonna Give You Up", "Rick Astley", None, same) == "possible"
    remaster = SongInfo("Never Gonna Give You Up (2022 Remaster)", "Rick Astley", duration=213.5)
    assert sources.match_strength("Never Gonna Give You Up", "Rick Astley", 213.6, remaster) == "possible"
    long_mix = SongInfo("Never Gonna Give You Up (Cake Mix)", "Rick Astley", duration=347.0)
    assert sources.match_strength("Never Gonna Give You Up", "Rick Astley", 213.6, long_mix) is None
    someone_else = SongInfo("Never Gonna Give You Up", "A Tribute Band", duration=213.0)
    assert sources.match_strength("Never Gonna Give You Up", "Rick Astley", 213.6, someone_else) is None


def test_the_best_of_a_search_is_a_sure_match_and_the_most_popular_one():
    found = sources.parse_deezer_search(fixture_text("deezer_search.json"))
    song, grade = sources.best_match("Never Gonna Give You Up", "Rick Astley", 213.573, found)
    assert grade == "match"
    assert song.counters["rank"] == max(s.counters["rank"] for s in found if s.title == "Never Gonna Give You Up")
    assert sources.best_match("Something Else Entirely", "Rick Astley", 200, found) is None
