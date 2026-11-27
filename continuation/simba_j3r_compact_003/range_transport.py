"""Bounded, version-conditional byte ranges with fail-closed offline replay.

Range hashes authenticate the saved serialization only. They are neither
complete-source hashes nor proof that a remote server chose an honest ETag.
One live writer per cache directory is supported; concurrent writers are not.
"""
from __future__ import annotations

import hashlib
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request


class RangeCustodyError(ValueError):
    """A request or cache cannot establish the declared source-byte custody."""


def _require(test, message):
    if not test:
        raise RangeCustodyError(message)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def _pairs(pairs):
    value = {}
    for key, item in pairs:
        _require(key not in value, "duplicate JSON key")
        value[key] = item
    return value


def _bad_constant(value):
    raise RangeCustodyError("nonfinite JSON value: " + value)


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"),
                          object_pairs_hook=_pairs, parse_constant=_bad_constant)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RangeCustodyError("invalid cache manifest") from exc


def _atomic_bytes(path, data):
    fd, temporary = tempfile.mkstemp(prefix=".range_pending_", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class VersionBoundRangeFile(io.RawIOBase):
    """A seekable read-only file backed by fixed-size, conditional HTTP ranges.

    No URL redirects, cookies, authentication or environment proxies are used.
    HTTPS certificate verification remains enabled. HTTP is permitted only for
    explicit loopback fixtures or an exact prospectively registered origin.
    """

    def __init__(self, url, etag, size, last_modified, cache_dir, offline=False,
                 page_bytes=65536, max_requests=512, max_bytes=67108864,
                 allow_loopback=False, allowed_http_origin=None,
                 request_timeout=20):
        super().__init__()
        self._lock = threading.RLock()
        self._position = 0
        self._cache_hits = 0
        self.offline = bool(offline)
        _require(type(offline) is bool, "offline must be boolean")
        for name, value in [("size", size), ("page_bytes", page_bytes),
                            ("max_requests", max_requests), ("max_bytes", max_bytes)]:
            _require(type(value) is int and value > 0, name + " must be a positive integer")
        _require(page_bytes <= max_bytes, "page size exceeds byte budget")
        _require(type(url) is str, "URL must be text")
        parsed = urllib.parse.urlsplit(url)
        _require(parsed.scheme in ("http", "https") and bool(parsed.hostname), "unsupported URL")
        _require(parsed.username is None and parsed.password is None and not parsed.query
                 and not parsed.fragment, "URL credentials, query or fragment forbidden")
        origin = parsed.scheme + "://" + parsed.netloc
        is_loopback = parsed.hostname == "localhost"
        try:
            is_loopback = is_loopback or ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError:
            pass
        if allowed_http_origin is not None:
            p = urllib.parse.urlsplit(allowed_http_origin)
            _require(p.scheme == "http" and bool(p.hostname) and not p.path
                     and not p.query and not p.fragment and p.username is None
                     and p.password is None and allowed_http_origin == "http://" + p.netloc,
                     "registered HTTP origin must be exact scheme and authority")
        if parsed.scheme == "http":
            _require((allow_loopback and is_loopback) or allowed_http_origin == origin,
                     "HTTP requires explicit exact-origin authorization")
        _require(type(etag) is str and re.fullmatch(r'"[!#-\x7e]*"', etag) is not None,
                 "exact strong ETag required")
        _require(type(last_modified) is str and bool(last_modified)
                 and "\r" not in last_modified and "\n" not in last_modified,
                 "Last-Modified reference required")
        _require(type(request_timeout) in (int, float) and request_timeout > 0,
                 "positive timeout required")
        self.url, self.etag, self.size = url, etag, size
        self.last_modified = last_modified
        self.page_bytes, self.max_requests, self.max_bytes = page_bytes, max_requests, max_bytes
        self.request_timeout = request_timeout
        self.cache_dir = Path(cache_dir).resolve()
        self.manifest_path = self.cache_dir / "ranges.json"
        self.source = {"url": url, "etag": etag, "size": size, "last_modified": last_modified}
        self.cache_identity = _sha(_canonical(self.source))
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        self._pages = {}
        if self.manifest_path.exists():
            self._manifest = _read_json(self.manifest_path)
            self._validate_manifest()
        else:
            _require(not self.offline, "offline cache manifest missing")
            _require(not self.cache_dir.exists() or not any(self.cache_dir.iterdir()),
                     "nonempty unregistered cache directory")
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            self._manifest = {"schema": "bh.j3r.range-cache.v1", "source": self.source,
                              "cache_identity": self.cache_identity, "page_bytes": page_bytes,
                              "transport": {"scheme": parsed.scheme,
                                            "tls_verified_by_standard_library": parsed.scheme == "https",
                                            "cryptographic_origin_authentication_claimed": parsed.scheme == "https",
                                            "full_source_sha256_claimed": False},
                              "attempts": [], "pages": []}
            self._save_manifest()

    def _save_manifest(self):
        body = dict(self._manifest)
        body.pop("manifest_sha256", None)
        self._manifest["manifest_sha256"] = _sha(_canonical(body))
        _atomic_bytes(self.manifest_path, _canonical(self._manifest) + b"\n")

    def _page_length(self, offset):
        return min(self.page_bytes, self.size - offset)

    def _page_name(self, offset):
        return "page_%016x.bin" % offset

    def _validate_manifest(self):
        m = self._manifest
        _require(type(m) is dict, "cache manifest must be object")
        body = dict(m)
        stored = body.pop("manifest_sha256", None)
        _require(stored == _sha(_canonical(body)), "cache manifest checksum mismatch")
        _require(m.get("schema") == "bh.j3r.range-cache.v1" and m.get("source") == self.source
                 and m.get("cache_identity") == self.cache_identity and m.get("page_bytes") == self.page_bytes,
                 "cache source version or layout differs")
        scheme = urllib.parse.urlsplit(self.url).scheme
        _require(m.get("transport") == {"scheme": scheme,
                                        "tls_verified_by_standard_library": scheme == "https",
                                        "cryptographic_origin_authentication_claimed": scheme == "https",
                                        "full_source_sha256_claimed": False},
                 "cache transport claim differs from actual source protocol")
        attempts, pages = m.get("attempts"), m.get("pages")
        _require(type(attempts) is list and type(pages) is list, "cache records malformed")
        _require(len(attempts) <= self.max_requests, "saved request budget exceeded")
        for index, attempt in enumerate(attempts):
            _require(type(attempt) is dict and type(attempt.get("request")) is int
                     and attempt["request"] == index + 1, "request sequence malformed")
            _require(attempt.get("state") in ("ACCEPTED", "ERROR", "PENDING"), "invalid request state")
            _require(type(attempt.get("bytes_received")) is int and attempt["bytes_received"] >= 0,
                     "invalid received-byte counter")
            _require(type(attempt.get("offset")) is int and 0 <= attempt["offset"] < self.size
                     and attempt["offset"] % self.page_bytes == 0
                     and type(attempt.get("length")) is int
                     and attempt["length"] == self._page_length(attempt["offset"]),
                     "invalid request source extent")
            offset, length = attempt["offset"], attempt["length"]
            _require(attempt.get("method") == "GET" and attempt.get("if_match") == self.etag
                     and attempt.get("accept_encoding") == "identity"
                     and attempt.get("range") == "bytes=%d-%d" % (offset, offset + length - 1),
                     "cached request conditions differ")
            if attempt["state"] == "ACCEPTED":
                _require(attempt.get("response_status") == 206
                         and attempt.get("response_headers") == {
                             "ETag": self.etag, "Last-Modified": self.last_modified,
                             "Content-Range": "bytes %d-%d/%d" % (offset, offset + length - 1, self.size),
                             "Content-Length": str(length)}, "accepted response evidence differs")
        _require(sum(a["bytes_received"] for a in attempts) <= self.max_bytes,
                 "saved byte budget exceeded")
        if not self.offline:
            _require(all(a["state"] == "ACCEPTED" for a in attempts),
                     "failed or interrupted acquisition cannot be retried in the same cache")
        for page in pages:
            _require(type(page) is dict and type(page.get("offset")) is int, "invalid page offset")
            offset = page["offset"]
            _require(0 <= offset < self.size and offset % self.page_bytes == 0,
                     "cached page outside source or misaligned")
            _require(offset not in self._pages, "duplicate cached page offset")
            _require(type(page.get("length")) is int and page["length"] == self._page_length(offset),
                     "cached page extent differs")
            _require(page.get("filename") == self._page_name(offset), "unsafe cache filename")
            _require(type(page.get("sha256")) is str and re.fullmatch(r"[0-9a-f]{64}", page["sha256"]),
                     "invalid page digest")
            request = page.get("request")
            _require(type(request) is int and 1 <= request <= len(attempts), "page request absent")
            a = attempts[request - 1]
            _require(a["state"] == "ACCEPTED" and a.get("offset") == offset
                     and a.get("length") == page["length"] and a.get("sha256") == page["sha256"]
                     and a["bytes_received"] == page["length"], "page and response receipt disagree")
            self._pages[offset] = page
            self._load_page(offset)
        _require({p["request"] for p in pages} ==
                 {a["request"] for a in attempts if a["state"] == "ACCEPTED"},
                 "accepted response has no registered cache page")
        expected_names = {"ranges.json"} | {p["filename"] for p in pages}
        _require({p.name for p in self.cache_dir.iterdir()} == expected_names,
                 "unregistered files in range cache")

    @property
    def stats(self):
        attempts = self._manifest["attempts"]
        return {"requests": len(attempts),
                "bytes_fetched": sum(a["bytes_received"] for a in attempts),
                "cache_hits": self._cache_hits, "cached_pages": len(self._pages),
                "cached_bytes": sum(p["length"] for p in self._pages.values()),
                "offline": self.offline}

    def _load_page(self, offset):
        page = self._pages[offset]
        path = self.cache_dir / page["filename"]
        _require(not path.is_symlink(), "cache page must not be a symlink")
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise RangeCustodyError("registered cache page missing or unreadable") from exc
        _require(len(data) == page["length"] and _sha(data) == page["sha256"],
                 "cache page byte integrity failed")
        return data

    def _header(self, response, name):
        values = response.headers.get_all(name)
        _require(values is not None and len(values) == 1, "missing or duplicate response header: " + name)
        return values[0].strip()

    def _fetch_page(self, offset):
        _require(not self.offline, "offline read attempted uncached source bytes")
        _require(all(a["state"] == "ACCEPTED" for a in self._manifest["attempts"]),
                 "failed or interrupted acquisition cannot be retried")
        length = self._page_length(offset)
        stats = self.stats
        _require(stats["requests"] < self.max_requests, "request budget exceeded")
        _require(stats["bytes_fetched"] + length <= self.max_bytes, "byte budget exceeded")
        attempt = {"request": len(self._manifest["attempts"]) + 1, "offset": offset,
                   "length": length, "state": "PENDING", "bytes_received": 0,
                   "method": "GET", "range": "bytes=%d-%d" % (offset, offset + length - 1),
                   "if_match": self.etag, "accept_encoding": "identity"}
        self._manifest["attempts"].append(attempt)
        self._save_manifest()
        try:
            request = urllib.request.Request(self.url, method="GET", headers={
                "Range": attempt["range"], "If-Match": self.etag,
                "Accept-Encoding": "identity", "User-Agent": "BH-SIMBA-J3R-003/1.0"})
            with self._opener.open(request, timeout=self.request_timeout) as response:
                attempt["response_status"] = response.status
                _require(response.status == 206, "range response must be 206; full download refused")
                _require(response.geturl() == self.url, "unexpected final source URL")
                headers = {name: self._header(response, name) for name in
                           ["ETag", "Content-Range", "Content-Length", "Last-Modified"]}
                attempt["response_headers"] = headers
                _require(headers["ETag"] == self.etag, "source ETag changed or weak")
                _require(headers["Last-Modified"] == self.last_modified, "source Last-Modified changed")
                expected_range = "bytes %d-%d/%d" % (offset, offset + length - 1, self.size)
                _require(headers["Content-Range"] == expected_range, "unexpected Content-Range")
                _require(headers["Content-Length"] == str(length), "unexpected Content-Length")
                enc = response.headers.get_all("Content-Encoding")
                _require(enc is None or enc == ["identity"], "encoded response forbidden")
                _require(response.headers.get_all("Transfer-Encoding") is None,
                         "transfer encoding with fixed byte length forbidden")
                data = response.read(length + 1)
                attempt["bytes_received"] = len(data)
                _require(len(data) == length, "truncated or excessive response body")
            digest = _sha(data)
            page = {"offset": offset, "length": length, "sha256": digest,
                    "filename": self._page_name(offset), "request": attempt["request"]}
            _atomic_bytes(self.cache_dir / page["filename"], data)
            attempt.update(state="ACCEPTED", sha256=digest)
            self._manifest["pages"].append(page)
            self._pages[offset] = page
            self._save_manifest()
            return data
        except Exception as exc:
            attempt.update(state="ERROR", error_type=type(exc).__name__, error=str(exc))
            if isinstance(exc, urllib.error.HTTPError):
                attempt["response_status"] = exc.code
                exc.close()
            self._save_manifest()
            if isinstance(exc, RangeCustodyError):
                raise
            raise RangeCustodyError("source range acquisition failed: " + type(exc).__name__) from exc

    def readable(self):
        return not self.closed

    def seekable(self):
        return not self.closed

    def writable(self):
        return False

    def tell(self):
        self._checkClosed()
        return self._position

    def seek(self, offset, whence=io.SEEK_SET):
        with self._lock:
            self._checkClosed()
            _require(type(offset) is int and type(whence) is int, "integer seek required")
            if whence == io.SEEK_SET:
                position = offset
            elif whence == io.SEEK_CUR:
                position = self._position + offset
            elif whence == io.SEEK_END:
                position = self.size + offset
            else:
                raise RangeCustodyError("invalid seek origin")
            _require(position >= 0, "negative seek position")
            self._position = position
            return position

    def read(self, size=-1):
        with self._lock:
            self._checkClosed()
            _require(size is None or type(size) is int, "integer read size required")
            if size is None or size < 0:
                size = max(0, self.size - self._position)
            size = min(size, max(0, self.size - self._position))
            if size == 0:
                return b""
            _require(size <= self.max_bytes, "single read exceeds bounded allocation")
            start, stop = self._position, self._position + size
            offsets = list(range((start // self.page_bytes) * self.page_bytes, stop, self.page_bytes))
            missing = [offset for offset in offsets if offset not in self._pages]
            _require(not self.offline or not missing, "offline read attempted uncached source bytes")
            stats = self.stats
            _require(stats["requests"] + len(missing) <= self.max_requests, "read would exceed request budget")
            _require(stats["bytes_fetched"] + sum(self._page_length(o) for o in missing) <= self.max_bytes,
                     "read would exceed byte budget")
            parts = []
            for offset in offsets:
                if offset in self._pages:
                    data = self._load_page(offset)
                    self._cache_hits += 1
                else:
                    data = self._fetch_page(offset)
                parts.append(data[max(0, start - offset):min(len(data), stop - offset)])
            result = b"".join(parts)
            _require(len(result) == size, "internal range coverage incomplete")
            self._position = stop
            return result

    def readinto(self, buffer):
        view = memoryview(buffer).cast("B")
        _require(not view.readonly, "readinto buffer is read-only")
        data = self.read(len(view))
        view[:len(data)] = data
        return len(data)
