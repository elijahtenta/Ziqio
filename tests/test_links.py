import pytest

from ziqio_backend.links import LinkError, find_link, is_short_link, parse_link


@pytest.mark.parametrize("url, service, song_id", [
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "youtube", "dQw4w9WgXcQ"),
    ("https://youtu.be/dQw4w9WgXcQ?si=abc", "youtube", "dQw4w9WgXcQ"),
    ("https://music.youtube.com/watch?v=lYBUbBu4W08&list=xyz", "youtube", "lYBUbBu4W08"),
    ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "youtube", "dQw4w9WgXcQ"),
    ("m.youtube.com/watch?v=dQw4w9WgXcQ", "youtube", "dQw4w9WgXcQ"),
    ("https://open.spotify.com/track/4PTG3Z6ehGkBFwjybzWkR8?si=123", "spotify", "4PTG3Z6ehGkBFwjybzWkR8"),
    ("https://open.spotify.com/intl-de/track/4PTG3Z6ehGkBFwjybzWkR8", "spotify", "4PTG3Z6ehGkBFwjybzWkR8"),
    ("spotify:track:4PTG3Z6ehGkBFwjybzWkR8", "spotify", "4PTG3Z6ehGkBFwjybzWkR8"),
    ("https://music.apple.com/us/album/never-gonna-give-you-up/1559885420?i=1559885421", "apple", "1559885421"),
    ("https://music.apple.com/us/song/never-gonna-give-you-up/1559885421", "apple", "1559885421"),
    ("https://soundcloud.com/rick-astley-official/cry-for-help-reimagined-3", "soundcloud",
     "rick-astley-official/cry-for-help-reimagined-3"),
    ("https://www.deezer.com/en/track/3786363472", "deezer", "3786363472"),
    ("https://deezer.com/track/3786363472", "deezer", "3786363472"),
])
def test_a_song_link_from_each_service_is_recognised(url, service, song_id):
    link = parse_link(url)
    assert (link.service, link.id) == (service, song_id)
    assert link.key == f"{service}:{song_id}"


@pytest.mark.parametrize("url, says", [
    ("", "Paste a song link"),
    ("https://open.spotify.com/album/6eUW0wxWtzkFdaEFsTJto6", "Spotify album link"),
    ("https://open.spotify.com/artist/0gxyHStUsqpMadRV0Di1Qt", "Spotify artist link"),
    ("https://music.apple.com/us/album/whenever-you-need-somebody/1559885420", "album link"),
    ("https://www.youtube.com/@RickAstleyYT", "channel or playlist"),
    ("https://soundcloud.com/rick-astley-official", "not a SoundCloud track link"),
    ("https://example.com/some-song", "can't read links from example.com"),
])
def test_other_links_say_what_to_paste_instead(url, says):
    with pytest.raises(LinkError) as err:
        parse_link(url)
    assert says in str(err.value)


def test_a_link_is_found_inside_a_message():
    assert find_link("check https://youtu.be/dQw4w9WgXcQ, is it doing well?") == "https://youtu.be/dQw4w9WgXcQ"
    assert find_link("open.spotify.com/track/4PTG3Z6ehGkBFwjybzWkR8") == "open.spotify.com/track/4PTG3Z6ehGkBFwjybzWkR8"
    assert find_link("spotify:track:4PTG3Z6ehGkBFwjybzWkR8 please") == "spotify:track:4PTG3Z6ehGkBFwjybzWkR8"
    assert find_link("which songs make money?") is None


def test_share_links_are_known_to_need_opening_first():
    assert is_short_link("https://spotify.link/abc123")
    assert is_short_link("https://on.soundcloud.com/XyZ")
    assert not is_short_link("https://open.spotify.com/track/4PTG3Z6ehGkBFwjybzWkR8")
