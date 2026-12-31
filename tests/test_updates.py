"""Update selection and verification from a known public release feed."""

import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from osaurus_arm64_assist import updates


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def release_fixture(version, suffix="", machine=0xAA64):
    image = bytearray(256)
    image[:2] = b"MZ"
    image[60:64] = (64).to_bytes(4, "little")
    image[64:68] = b"PE\0\0"
    image[68:70] = machine.to_bytes(2, "little")
    image[86:88] = (0x0002).to_bytes(2, "little")
    image[88:90] = (0x020B).to_bytes(2, "little")
    name = f"OsaurusArm64Assist-{version}-win-arm64.exe"
    tag = "v" + version + suffix
    checksum = f"{sha256(image)}  {name}\r\n".encode("ascii")
    data = {"tag_name": tag, "draft": False, "assets": []}
    contents = {}
    for asset_name, content in ((name, bytes(image)), (name + ".sha256", checksum)):
        url = f"https://github.com/qayshp/osaurus-arm64-assist/releases/download/{tag}/{asset_name}"
        data["assets"].append({
            "name": asset_name, "browser_download_url": url, "state": "uploaded",
            "size": len(content), "digest": "sha256:" + sha256(content),
        })
        contents[url] = content
    return data, contents


class ReleaseTests(unittest.TestCase):
    def test_chooses_the_newest_eligible_numeric_release(self):
        same = release_fixture("0.1.5", "-alpha.9")[0]
        early = release_fixture("0.1.9")[0]
        alpha_first = release_fixture("0.1.10", "-alpha.2")[0]
        alpha_next = release_fixture("0.1.10", "-alpha.10")[0]
        stable = release_fixture("0.1.10")[0]
        beta = release_fixture("0.2.0", "-beta.1")[0]
        draft = {**release_fixture("0.2.1")[0], "draft": True}
        candidates = [same, beta, alpha_first, early, alpha_next, draft]
        self.assertEqual(updates._select_release(candidates, "0.1.5").tag, "v0.1.10-alpha.10")
        self.assertEqual(updates._select_release(candidates + [stable], "0.1.5").tag, "v0.1.10")
        self.assertIsNone(updates._select_release(candidates, "0.1.10"))

    def test_incomplete_or_reassigned_assets_are_skipped(self):
        previous = release_fixture("0.1.6")[0]
        for changes in ({"digest": None}, {"size": True}, {"size": updates._MAX_INSTALLER + 1},
                        {"name": "unexpected.exe"}, {"state": "new"},
                        {"browser_download_url": "https://example.invalid/update.exe"}):
            with self.subTest(changes=changes):
                release = release_fixture("0.2.0")[0]
                release["assets"][0].update(changes)
                self.assertEqual(updates._select_release([previous, release], "0.1.5").version, "0.1.6")
        release = release_fixture("0.2.0")[0]
        release["assets"].append(release["assets"][0])
        self.assertIsNone(updates._select_release([release], "0.1.5"))

    def test_check_reads_only_the_project_feed(self):
        def fetch(url, output, deadline, limit):
            self.assertEqual(url, "https://api.github.com/repos/qayshp/osaurus-arm64-assist/releases?per_page=20")
            self.assertEqual(limit, updates._MAX_METADATA)
            output.write(json.dumps([release_fixture("0.1.7")[0]]).encode())

        with patch.object(updates, "_fetch", side_effect=fetch):
            self.assertEqual(updates.check_for_update("0.1.6").version, "0.1.7")


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.release, self.contents = release_fixture("0.1.8", "-alpha.1")
        self.installer_url, self.checksum_url = self.contents
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.cache = Path(self.temporary.name) / "cache/updates"

    def fetch(self, url, output, deadline, limit, *, expected_size, asset):
        self.assertTrue(asset)
        data = self.contents[url]
        self.assertLessEqual(len(data), limit)
        self.assertEqual(len(data), expected_size)
        output.write(data)
        return sha256(data)

    def download(self):
        selected = updates._select_release([self.release], "0.1.6")
        with patch.object(updates, "_fetch", side_effect=self.fetch), patch.object(updates, "_mark_internet_download"):
            return updates.download_update(selected, self.cache)

    def test_downloads_then_exposes_only_the_verified_installer(self):
        path = self.download()
        self.assertEqual(path.name, "OsaurusArm64Assist-0.1.8-win-arm64.exe")
        self.assertEqual(path.read_bytes(), self.contents[self.installer_url])
        self.assertEqual(list(self.cache.iterdir()), [path])
        with patch.object(updates, "_fetch", side_effect=self.fetch) as fetch, patch.object(updates, "_mark_internet_download") as mark:
            selected = updates._select_release([self.release], "0.1.6")
            self.assertEqual(updates.download_update(selected, self.cache), path)
        self.assertEqual([call.args[0] for call in fetch.call_args_list], [self.checksum_url])
        mark.assert_called_once_with(path, self.installer_url)

    def test_published_checksum_digest_and_listed_installer_digest_must_match(self):
        original = sha256(self.contents[self.installer_url]).encode()
        wrong = self.contents[self.checksum_url].replace(original, b"f" * 64)
        self.contents[self.checksum_url] = wrong
        with self.assertRaisesRegex(updates.UpdateError, "checksum does not match"):
            self.download()
        self.release["assets"][1]["digest"] = "sha256:" + sha256(wrong)
        with self.assertRaisesRegex(updates.UpdateError, "checksum does not match"):
            self.download()
        self.assertFalse(self.cache.exists())

    def test_wrong_binary_digest_leaves_no_partial_or_executable(self):
        self.contents[self.installer_url] = b"X" * len(self.contents[self.installer_url])
        with self.assertRaisesRegex(updates.UpdateError, "failed the SHA-256 check"):
            self.download()
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_matching_hashes_do_not_allow_an_x64_executable(self):
        self.release, self.contents = release_fixture("0.1.8", "-alpha.1", machine=0x8664)
        with self.assertRaisesRegex(updates.UpdateError, "native Windows ARM64"):
            self.download()
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_does_not_stage_through_a_symbolic_link(self):
        external = Path(self.temporary.name) / "fixture-other"
        external.mkdir()
        self.cache.parent.mkdir()
        try:
            self.cache.symlink_to(external, target_is_directory=True)
        except (NotImplementedError, OSError):
            self.skipTest("This account cannot create a directory symlink.")
        with self.assertRaisesRegex(updates.UpdateError, "redirected path"):
            self.download()
        self.assertEqual(list(external.iterdir()), [])


class HttpErrorTests(unittest.TestCase):
    def fetch_error(self, status, headers=None, body=b"", *, limit=updates._MAX_METADATA):
        # Exercise the real HTTP parser without opening a socket.
        head = f"HTTP/1.1 {status} private-reason\r\nContent-Type: application/json\r\n"
        for name, value in (headers or {}).items():
            head += f"{name}: {value}\r\n"
        head = (head + "\r\n").encode("ascii")
        response = io.BytesIO(head + body)
        output = io.BytesIO()
        with patch.object(updates.http.client, "HTTPSConnection") as connect, patch.object(response, "close"):
            connect.return_value.sock.makefile.return_value = response
            with self.assertRaises(updates.UpdateError) as caught:
                updates._fetch(updates._RELEASES_URL + "&sig=private-query", output,
                               time.monotonic() + 2, limit)
            self.assertLessEqual(response.tell() - len(head), limit + 1)
        self.assertEqual(output.getvalue(), b"")
        message = str(caught.exception)
        self.assertIn(f"HTTP {status}", message)
        self.assertNotIn("private-", message)
        return message

    def test_exhausted_quota_reports_utc_reset(self):
        for status in (403, 429):
            with self.subTest(status=status):
                message = self.fetch_error(status, {
                    "x-ratelimit-remaining": "0", "X-RateLimit-Reset": "1893456000",
                })
                self.assertIn("rate limit", message.lower())
                self.assertNotIn("secondary", message.lower())
                self.assertIn("reset=2030-01-01T00:00:00Z", message)

    def test_secondary_limit_reports_retry_delay_without_echoing_response(self):
        body = json.dumps({
            "message": "You have exceeded a secondary rate limit. private-message",
            "documentation_url": "https://example.invalid/?sig=private-body",
        }).encode()
        for status in (403, 429):
            with self.subTest(status=status):
                message = self.fetch_error(status, {
                    "X-RateLimit-Remaining": "8", "retry-after": "30",
                    "Set-Cookie": "session=private-cookie", "Location": "https://example.invalid/?sig=private-url",
                }, body)
                self.assertIn("secondary", message.lower())
                self.assertIn("rate limit", message.lower())
                self.assertIn("retry_after=30s", message)

    def test_429_alone_does_not_identify_which_limit(self):
        message = self.fetch_error(429).lower()
        self.assertIn("too many requests", message)
        self.assertNotIn("primary", message)
        self.assertNotIn("secondary", message)

    def test_bare_or_malformed_403_does_not_guess_a_cause(self):
        invalid = {"X-RateLimit-Remaining": "0 private-header",
                   "Retry-After": "30 private-delay", "X-RateLimit-Reset": "9" * 100}
        for headers, body in (
            ({}, b""),
            (invalid, b"\xffprivate-body"),
            (invalid, b'{"message": "secondary rate limit"'),
            (invalid, b'{"message": ["secondary rate limit"]}'),
            (invalid, b'{"other": "secondary rate limit"}'),
            ({}, b'{"message": "No secondary rate limit was exceeded."}'),
            ({}, b'{"message": "Secondary rate limit was not exceeded."}'),
            ({"Content-Encoding": "gzip"}, b'{"message": "Secondary rate limit exceeded."}'),
            ({"Content-Length": "100"}, b'{"message": "Secondary rate limit exceeded."}'),
        ):
            with self.subTest(body=body):
                message = self.fetch_error(403, headers, body).lower()
                self.assertIn("forbidden", message)
                self.assertIn("unknown", message)
                self.assertNotRegex(message, r"rate limit|sign.in|auth|retry_after=|reset=")

    def test_error_body_respects_the_request_limit_even_without_content_length(self):
        body = b" " * 1024 + b'{"message": "You have exceeded a secondary rate limit."}'
        message = self.fetch_error(403, body=body, limit=128)
        self.assertIn("unknown", message.lower())
        self.assertNotIn("secondary", message.lower())

    def test_github_error_inspection_is_smaller_than_the_metadata_budget(self):
        body = b'{"message":"Secondary rate limit exceeded.","padding":"' + b"x" * 4096 + b'"}'
        for headers in ({}, {"Content-Length": str(len(body))}):
            with self.subTest(headers=headers):
                self.assertIn("unknown", self.fetch_error(403, headers, body))

    def test_retry_hint_alone_does_not_explain_forbidden(self):
        message = self.fetch_error(403, {"Retry-After": "30"})
        self.assertIn("forbidden, cause unknown", message)
        self.assertIn("retry_after=30s", message)

    def test_explicit_secondary_limit_is_not_hidden_by_remaining_quota_header(self):
        message = self.fetch_error(429, {"X-RateLimit-Remaining": "0"},
                                   b'{"message": "Secondary rate limit exceeded."}')
        self.assertIn("secondary rate limit", message)


class TransportTests(unittest.TestCase):
    def serve(self, send):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                send(self)

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def test_rejects_untrusted_redirect_before_connecting(self):
        def send(handler):
            handler.send_response(302)
            handler.send_header("Location", "https://unrelated.example/download")
            handler.end_headers()

        server = self.serve(send)
        with patch.object(updates.http.client, "HTTPSConnection", side_effect=lambda _, timeout:
                          http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=timeout)) as connect:
            with self.assertRaisesRegex(updates.UpdateError, "unexpected download address"):
                updates._fetch("https://github.com/example", io.BytesIO(), time.monotonic() + 2, 1024, asset=True)
        self.assertEqual(connect.call_count, 1)

    def test_slow_drip_cannot_extend_the_download_deadline(self):
        sent_header = threading.Event()

        def send(handler):
            handler.send_response(200)
            handler.send_header("Content-Length", "100")
            handler.end_headers()
            sent_header.set()
            for _ in range(100):
                try:
                    handler.wfile.write(b"x")
                except OSError:
                    break
                time.sleep(0.025)

        server = self.serve(send)
        with patch.object(updates.http.client, "HTTPSConnection", side_effect=lambda _, timeout:
                          http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=timeout)):
            now = time.monotonic()
            with self.assertRaisesRegex(updates.UpdateError, "timed out"):
                updates._fetch(updates._RELEASES_URL, io.BytesIO(), now + 0.4, 1024)
            self.assertLess(time.monotonic() - now, 1.5)
        self.assertTrue(sent_header.is_set())


if __name__ == "__main__":
    unittest.main()
