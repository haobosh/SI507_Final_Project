"""Downloads: retries on dropped connections, no retry on 404, nothing left half-written."""
import io
import urllib.error

import pytest

from passnet import sources


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_fetch_retries_after_a_connection_reset(tmp_path, monkeypatch):
    calls = []

    def urlopen(req, timeout):
        calls.append(1)
        if len(calls) < 3:
            raise urllib.error.URLError(ConnectionResetError(10054, "reset"))
        return FakeResponse(b'{"ok": 1}')

    monkeypatch.setattr(sources.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    dest = sources.fetch("https://example.invalid/x.json", tmp_path / "x.json")
    assert dest.read_bytes() == b'{"ok": 1}' and len(calls) == 3
    assert not list(tmp_path.glob("*.part"))


def test_fetch_gives_up_on_404_without_retrying(tmp_path, monkeypatch):
    calls = []

    def urlopen(req, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", None, None)

    monkeypatch.setattr(sources.urllib.request, "urlopen", urlopen)
    with pytest.raises(urllib.error.HTTPError):
        sources.fetch("https://example.invalid/missing.json", tmp_path / "m.json")
    assert len(calls) == 1 and not (tmp_path / "m.json").exists()
