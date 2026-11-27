"""Local fabricated HTTP controls. No external sources or real IDs are used."""
import hashlib
import http.server
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest

from range_transport import VersionBoundRangeFile, RangeCustodyError, _canonical, _sha


PAYLOAD = bytes(range(256)) + b"fixture-end"
ETAG = '"fixture-v1"'
MODIFIED = "Fri, 27 Nov 2026 00:00:00 GMT"


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        server = self.server
        server.requests.append(dict(self.headers))
        mode = server.mode
        if mode == "redirect":
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()
            return
        raw = self.headers.get("Range", "bytes=0-0")[6:]
        start, end = map(int, raw.split("-"))
        data = PAYLOAD[start:end + 1]
        self.send_response(200 if mode == "full200" else 206)
        headers = {"ETag": ETAG, "Last-Modified": MODIFIED,
                   "Content-Range": "bytes %d-%d/%d" % (start, end, len(PAYLOAD)),
                   "Content-Length": str(len(data))}
        if mode == "wrong_etag": headers["ETag"] = '"fixture-v2"'
        if mode == "weak_etag": headers["ETag"] = "W/" + ETAG
        if mode == "missing_etag": headers.pop("ETag")
        if mode == "wrong_modified": headers["Last-Modified"] = "Thu, 26 Nov 2026 00:00:00 GMT"
        if mode == "wrong_range": headers["Content-Range"] = "bytes %d-%d/%d" % (start + 1, end, len(PAYLOAD))
        if mode == "wrong_total": headers["Content-Range"] = "bytes %d-%d/%d" % (start, end, len(PAYLOAD) + 1)
        if mode == "missing_length": headers.pop("Content-Length")
        if mode == "long_length": headers["Content-Length"] = str(len(data) + 1)
        if mode == "encoding": headers["Content-Encoding"] = "gzip"
        if mode == "transfer_encoding": headers["Transfer-Encoding"] = "chunked"
        for key, value in headers.items(): self.send_header(key, value)
        if mode == "duplicate_etag": self.send_header("ETag", ETAG)
        self.end_headers()
        if mode == "short_body": data = data[:-1]
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass


class RangeTransportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="bh_j3r_transport_fixture_")
        self.cache = Path(self.tmp.name) / "cache"
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.requests = []
        self.server.mode = "good"
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()
        self.origin = "http://127.0.0.1:%d" % self.server.server_port
        self.url = self.origin + "/fixture.hdf5"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def reader(self, **kwargs):
        parameters = dict(url=self.url, etag=ETAG, size=len(PAYLOAD), last_modified=MODIFIED,
                          cache_dir=self.cache, page_bytes=32, max_requests=40, max_bytes=4096,
                          allow_loopback=True, request_timeout=2)
        parameters.update(kwargs)
        return VersionBoundRangeFile(**parameters)

    def rejected_mode(self, mode):
        self.server.mode = mode
        with self.reader() as reader:
            with self.assertRaises(RangeCustodyError): reader.read(10)
            self.assertEqual(reader.stats["cached_pages"], 0)
        manifest = json.loads((self.cache / "ranges.json").read_text())
        self.assertEqual(manifest["attempts"][0]["state"], "ERROR")

    def test_exact_range_and_condition_headers(self):
        with self.reader() as reader:
            self.assertEqual(reader.read(13), PAYLOAD[:13])
            self.assertEqual(reader.seek(17), 17)
            self.assertEqual(reader.read(80), PAYLOAD[17:97])
            self.assertEqual(reader.stats["requests"], 4)
        for headers in self.server.requests:
            self.assertEqual(headers["If-Match"], ETAG)
            self.assertEqual(headers["Accept-Encoding"], "identity")
            self.assertIn("Range", headers)
            self.assertNotIn("If-Range", headers)

    def test_full_read_and_short_final_page(self):
        with self.reader() as reader:
            self.assertEqual(reader.read(), PAYLOAD)
            self.assertEqual(reader.read(), b"")
            self.assertEqual(reader.stats["bytes_fetched"], len(PAYLOAD))

    def test_readinto_and_seek_origins(self):
        with self.reader() as reader:
            reader.seek(-8, io.SEEK_END)
            target = bytearray(20)
            self.assertEqual(reader.readinto(target), 8)
            self.assertEqual(bytes(target[:8]), PAYLOAD[-8:])
            reader.seek(-5, io.SEEK_CUR)
            self.assertEqual(reader.read(2), PAYLOAD[-5:-3])
            reader.seek(len(PAYLOAD) + 10)
            self.assertEqual(reader.read(2), b"")
            with self.assertRaises(RangeCustodyError): reader.seek(-1)
            with self.assertRaises(RangeCustodyError): reader.seek(0, 9)

    def test_offline_replay_without_network(self):
        with self.reader() as reader:
            reader.seek(16)
            expected = reader.read(110)
        count = len(self.server.requests)
        with self.reader(offline=True) as reader:
            reader.seek(16)
            self.assertEqual(reader.read(110), expected)
            with self.assertRaises(RangeCustodyError): reader.seek(200); reader.read(2)
        self.assertEqual(len(self.server.requests), count)

    def test_missing_offline_manifest(self):
        with self.assertRaises(RangeCustodyError): self.reader(offline=True)

    def test_cached_byte_tampering(self):
        with self.reader() as reader: reader.read(4)
        page = next(self.cache.glob("page_*.bin"))
        page.write_bytes(b"x" * 32)
        with self.assertRaises(RangeCustodyError): self.reader(offline=True)

    def test_cached_byte_rechecked_each_read(self):
        with self.reader() as reader:
            reader.read(4)
            next(self.cache.glob("page_*.bin")).write_bytes(b"x" * 32)
            reader.seek(0)
            with self.assertRaises(RangeCustodyError): reader.read(4)

    def mutate_manifest(self, callback):
        path = self.cache / "ranges.json"
        value = json.loads(path.read_text())
        callback(value)
        body = dict(value)
        body.pop("manifest_sha256", None)
        value["manifest_sha256"] = _sha(_canonical(body))
        path.write_text(json.dumps(value))

    def test_manifest_checksum_tamper(self):
        with self.reader() as reader: reader.read(4)
        p = self.cache / "ranges.json"
        p.write_text(p.read_text().replace('"size":267', '"size":268'))
        with self.assertRaises(RangeCustodyError): self.reader(offline=True)

    def test_duplicate_page_offset(self):
        with self.reader() as reader: reader.read(4)
        self.mutate_manifest(lambda m: m["pages"].append(dict(m["pages"][0])))
        with self.assertRaises(RangeCustodyError): self.reader(offline=True)

    def test_unsafe_cache_filename(self):
        with self.reader() as reader: reader.read(4)
        self.mutate_manifest(lambda m: m["pages"][0].update(filename="../outside.bin"))
        with self.assertRaises(RangeCustodyError): self.reader(offline=True)

    def test_fabricated_response_receipt(self):
        with self.reader() as reader: reader.read(4)
        self.mutate_manifest(lambda m: m["attempts"][0]["response_headers"].update(ETag='"other"'))
        with self.assertRaises(RangeCustodyError): self.reader(offline=True)

    def test_http_tls_claim_tampering(self):
        with self.reader() as reader: reader.read(4)
        self.mutate_manifest(lambda m: m["transport"].update(cryptographic_origin_authentication_claimed=True))
        with self.assertRaises(RangeCustodyError): self.reader(offline=True)

    def test_changed_source_tuple(self):
        with self.reader() as reader: reader.read(4)
        with self.assertRaises(RangeCustodyError): self.reader(offline=True, etag='"fixture-v2"')

    def test_request_budget_preflight(self):
        with self.reader(max_requests=1) as reader:
            with self.assertRaises(RangeCustodyError): reader.read(80)
            self.assertEqual(reader.stats["requests"], 0)

    def test_byte_budget_preflight(self):
        with self.reader(max_bytes=64) as reader:
            with self.assertRaises(RangeCustodyError): reader.read(65)
            self.assertEqual(reader.stats["requests"], 0)

    def test_huge_read_does_not_allocate_or_fetch(self):
        with self.reader(size=266211587062) as reader:
            with self.assertRaises(RangeCustodyError): reader.read()
            self.assertEqual(reader.stats["requests"], 0)

    def test_http_default_refused(self):
        with self.assertRaises(RangeCustodyError): self.reader(allow_loopback=False)

    def test_exact_registered_http_origin(self):
        with self.reader(allow_loopback=False, allowed_http_origin=self.origin) as reader:
            self.assertEqual(reader.read(4), PAYLOAD[:4])
        manifest = json.loads((self.cache / "ranges.json").read_text())
        self.assertFalse(manifest["transport"]["cryptographic_origin_authentication_claimed"])

    def test_other_http_origin_refused(self):
        with self.assertRaises(RangeCustodyError): self.reader(allow_loopback=False, allowed_http_origin="http://example.org")

    def test_weak_initial_etag_refused(self):
        with self.assertRaises(RangeCustodyError): self.reader(etag="W/" + ETAG)

    def test_url_credentials_query_fragment_refused(self):
        for suffix in ["?secret=1", "#fragment"]:
            with self.assertRaises(RangeCustodyError): self.reader(url=self.url + suffix)
        with self.assertRaises(RangeCustodyError): self.reader(url=self.url.replace("http://", "http://user:pass@"))

    def test_full200_refused(self): self.rejected_mode("full200")
    def test_changed_etag_refused(self): self.rejected_mode("wrong_etag")
    def test_weak_etag_response_refused(self): self.rejected_mode("weak_etag")
    def test_missing_etag_refused(self): self.rejected_mode("missing_etag")
    def test_duplicate_etag_refused(self): self.rejected_mode("duplicate_etag")
    def test_changed_modified_refused(self): self.rejected_mode("wrong_modified")
    def test_wrong_range_refused(self): self.rejected_mode("wrong_range")
    def test_wrong_total_refused(self): self.rejected_mode("wrong_total")
    def test_missing_length_refused(self): self.rejected_mode("missing_length")
    def test_long_length_refused(self): self.rejected_mode("long_length")
    def test_encoding_refused(self): self.rejected_mode("encoding")
    def test_transfer_encoding_refused(self): self.rejected_mode("transfer_encoding")
    def test_short_body_refused(self): self.rejected_mode("short_body")
    def test_redirect_refused(self): self.rejected_mode("redirect")

    def test_failed_session_not_retried(self):
        self.rejected_mode("wrong_etag")
        self.server.mode = "good"
        count = len(self.server.requests)
        with self.assertRaises(RangeCustodyError): self.reader()
        self.assertEqual(len(self.server.requests), count)


if __name__ == "__main__":
    unittest.main(verbosity=2)
