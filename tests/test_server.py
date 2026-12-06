from subgloss.server import inside, webhook_paths


def test_radarr_payload():
    payload = {"eventType": "Download", "movie": {"folderPath": "/movies/Storm (2026)"},
               "movieFile": {"relativePath": "Storm.mkv"}}
    assert webhook_paths(payload, {"/movies": "/media/movies"}) == ["/media/movies/Storm (2026)/Storm.mkv"]


def test_sonarr_payload_with_paths():
    payload = {"eventType": "Download", "series": {"path": "/tv/Show"},
               "episodeFiles": [{"path": "/tv/Show/Season 01/S01E01.mkv"}, {"relativePath": "Season 01/S01E02.mkv"}]}
    assert webhook_paths(payload, {}) == ["/tv/Show/Season 01/S01E01.mkv", "/tv/Show/Season 01/S01E02.mkv"]


def test_test_event_ignored():
    assert webhook_paths({"eventType": "Test"}, {}) == []


def test_inside_library(tmp_path):
    lib = tmp_path / "media"
    (lib / "a").mkdir(parents=True)
    assert inside(str(lib / "a" / "x.mkv"), [str(lib)])
    assert not inside(str(tmp_path / "etc" / "passwd"), [str(lib)])
    assert not inside(str(lib / ".." / "secret.mkv"), [str(lib)])
