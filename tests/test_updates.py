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
