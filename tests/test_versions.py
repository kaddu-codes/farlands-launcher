import json

import pytest
from conftest import FakeResponse, FakeSession

from farlands.minecraft.versions import MANIFEST_URL, ManifestCache, ManifestError, parse
from farlands.services.network import NetworkError

DATA = {
    "latest": {"release": "26.4.1", "snapshot": "26.4.1"},
    "versions": [
        {"id": "26.4.1", "type": "release", "url": "https://x/26.4.1.json", "sha1": "a", "releaseTime": "2026-12-17T14:36:40+00:00"},
        {"id": "26w14a", "type": "snapshot", "url": "https://x/26w14a.json", "sha1": "b", "releaseTime": "2026-04-01T00:00:00+00:00"},
        {"id": "b1.7.3", "type": "old_beta", "url": "https://x/b.json", "sha1": "c", "releaseTime": "2011-07-07T22:00:00+00:00"},
        {"id": "rd-132211", "type": "old_alpha", "url": "https://x/rd.json", "sha1": "d", "releaseTime": "2009-05-13T20:11:00+00:00"},
        {"broken": True},
    ],
}


class Resp(FakeResponse):
    def __init__(self, status, body=None, headers=None):
        super().__init__(status, body)
        self.headers = headers or {}


def test_parse_skips_malformed_entries():
    m = parse(DATA)
    assert [v.id for v in m.versions] == ["26.4.1", "26w14a", "b1.7.3", "rd-132211"]
    assert m.latest_release == "26.4.1" and m.by_id["b1.7.3"].type == "old_beta"
    with pytest.raises(ManifestError):
        parse({"versions": []})


def test_first_download_then_conditional_304(tmp_path):
    cache = ManifestCache(tmp_path / "cache")
    assert cache.load() is None
    s = FakeSession({MANIFEST_URL: Resp(200, DATA, {"ETag": '"abc"', "Last-Modified": "Wed, 17 Dec 2026 14:00:00 GMT"})})
    r = cache.refresh(s)
    assert r.changed and len(r.manifest.versions) == 4
    assert cache.load().fetched_at is not None
    s2 = FakeSession({MANIFEST_URL: Resp(304)})
    r2 = cache.refresh(s2)
    assert not r2.changed and len(r2.manifest.versions) == 4
    sent = s2.calls[0][2]["headers"]
    assert sent == {"If-None-Match": '"abc"', "If-Modified-Since": "Wed, 17 Dec 2026 14:00:00 GMT"}


def test_bad_download_keeps_good_cache(tmp_path):
    cache = ManifestCache(tmp_path / "cache")
    cache.refresh(FakeSession({MANIFEST_URL: Resp(200, DATA)}))
    good = cache.path.read_bytes()
    for resp in (Resp(200, {"versions": "nope"}), Resp(500, {}), Resp(200, None)):
        with pytest.raises(ManifestError):
            cache.refresh(FakeSession({MANIFEST_URL: resp}))
        assert cache.path.read_bytes() == good


def test_offline_raises_network_error_and_cache_still_loads(tmp_path):
    cache = ManifestCache(tmp_path / "cache")
    cache.refresh(FakeSession({MANIFEST_URL: Resp(200, DATA)}))

    class Offline:
        def request(self, *a, **k):
            import requests
            raise requests.ConnectionError("offline")

    with pytest.raises(NetworkError):
        cache.refresh(Offline())
    assert cache.load() is not None


def test_corrupt_cache_ignored(tmp_path):
    cache = ManifestCache(tmp_path / "cache")
    cache.path.parent.mkdir(parents=True)
    cache.path.write_text("{broken")
    assert cache.load() is None
    json.loads(json.dumps(DATA))  # sanity
