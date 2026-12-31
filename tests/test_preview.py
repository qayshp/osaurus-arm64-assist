import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import uuid
import zipfile

from osaurus_arm64_assist import preview, updates
from test_updates import release_fixture


class PreviewTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.run = preview.Run(52, 456, "a" * 40)
        self.owner = str(uuid.uuid4())
        marker = {"product": preview._PRODUCT, "root": str(self.root), "installation_id": self.owner}
        (self.root / ".osaurus-arm64-assist-install.json").write_text(json.dumps(marker), encoding="utf-8")

    def test_opt_in_belongs_to_one_installation_and_defaults_to_releases(self):
        config = self.root / "config.json"
        self.assertEqual(preview.configure(config, "status")["update_channel"], "release")
        self.assertEqual(preview.configure(config, "enable")["update_channel"], "preview")
        self.assertFalse(preview.enabled(self.root, str(uuid.uuid4())))
        self.assertEqual(preview.configure(config, "disable")["update_channel"], "release")

    def test_only_successful_main_pushes_in_the_expected_workflow_qualify(self):
        allowed = {"id": self.run.id, "run_number": self.run.number, "head_sha": self.run.commit,
                   "path": ".github/workflows/checks.yml", "head_branch": "main",
                   "event": "push", "status": "completed", "conclusion": "success",
                   "head_repository": {"full_name": updates._REPOSITORY}}
        changes = [{"conclusion": "failure"}, {"event": "pull_request"}, {"head_branch": "dev"},
                   {"path": ".github/workflows/installer.yml"}, {"head_repository": {"full_name": "other/fork"}}]
        runs = [{**allowed, "run_number": 100 + index, **change} for index, change in enumerate(changes)]
        with patch.object(preview, "_json", return_value={"workflow_runs": runs}):
            self.assertIsNone(preview._newest_run())
        with patch.object(preview, "_json", return_value={"workflow_runs": runs + [allowed]}):
            self.assertEqual(preview._newest_run(), self.run)

    def archive(self, version="0.1.7", commit=None, *, corrupt=False, extra=False):
        path = self.root / "candidate.zip"
        release, contents = release_fixture(version)
        name = release["assets"][0]["name"]
        manifest = {"schema_version": 1, "run_number": self.run.number, "run_id": self.run.id,
                    "commit": commit or self.run.commit, "version": version}
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("preview-build.json", json.dumps(manifest))
            for asset in release["assets"]:
                content = contents[asset["browser_download_url"]]
                archive.writestr(asset["name"], content + b"bad" if corrupt and asset["name"] == name else content)
            if extra:
                archive.writestr("../extra.exe", b"unexpected")
        return path

    def test_same_numeric_version_can_be_a_new_preview(self):
        with patch.object(updates, "_mark_internet_download"):
            stage = preview._extract(self.archive(), self.root, self.run, "0.1.7")
        self.assertEqual(stage.run, self.run)
        self.assertEqual(stage.installer.name, "OsaurusArm64Assist-0.1.7-win-arm64.exe")
        self.assertEqual(hashlib.sha256(stage.installer.read_bytes()).hexdigest(), stage.digest)
        self.assertIsNone(preview._extract(self.archive(version="0.1.6"), self.root, self.run, "0.1.7"))

    def test_artifact_from_another_commit_and_extra_entries_are_rejected(self):
        for options in ({"commit": "b" * 40}, {"extra": True}):
            with self.subTest(options=options), self.assertRaises(updates.UpdateError):
                preview._extract(self.archive(**options), self.root, self.run, "0.1.7")
        self.assertFalse(list(self.root.glob("*.exe")))

    def test_bad_checksum_is_rejected_before_the_executable_is_available(self):
        with self.assertRaisesRegex(updates.UpdateError, "SHA-256"):
            preview._extract(self.archive(corrupt=True), self.root, self.run, "0.1.7")
        self.assertFalse(list(self.root.glob("*.exe")))

    def test_older_or_already_installed_commit_does_not_download(self):
        for current in (preview.Run(53, 457, "b" * 40), preview.Run(50, 454, self.run.commit)):
            with patch.object(preview, "_artifact") as download:
                self.assertIsNone(preview.stage_newer(self.root, "0.1.7", current, None, self.run))
                download.assert_not_called()

    def test_preview_reports_target_on_staging_failure_and_only_logs_current_on_change(self):
        installed = preview.Run(51, 455, "b" * 40)
        with patch.object(preview, "installed", return_value=installed):
            controller = preview.PreviewController(self.root, self.owner, "0.1.7")
        failure = updates.UpdateError("GitHub HTTP 429 (secondary rate limit) retry_after=30s")
        with patch.object(preview, "_newest_run", side_effect=[installed, installed, self.run, installed]), \
                patch.object(preview, "_artifact", side_effect=failure), \
                patch.object(preview.threading, "Thread") as thread, \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            for now, expected in ((0, "current"), (120, "current"), (240, "check_failed"), (360, "current")):
                controller.step(now, None)
                self.assertEqual(controller.state, "checking")
                thread.call_args.kwargs["target"]()
                controller.step(now + 2, None)
                self.assertEqual(controller.state, expected)
        lines = output.getvalue().splitlines()
        self.assertEqual(len(lines), 3)
        for line in lines:
            self.assertRegex(line, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ updater channel=preview ")
        self.assertIn("operation=checking result=current build=51", lines[0])
        self.assertIn("operation=staging result=check_failed build=51 target=52", lines[1])
        self.assertIn("GitHub HTTP 429 (secondary rate limit) retry_after=30s", lines[1])
        self.assertIn("operation=checking result=current build=51", lines[2])

    def test_preview_check_omits_private_exception_text_and_unknown_build(self):
        controller = preview.PreviewController(self.root, self.owner, "0.1.7")
        with patch.object(preview, "_newest_run", side_effect=OSError("private\nhttps://example.invalid/")), \
                patch.object(preview.threading, "Thread") as thread, \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            controller.step(0, None)
            thread.call_args.kwargs["target"]()
            controller.step(2, None)
        self.assertIn("channel=preview operation=checking result=check_failed OSError", output.getvalue())
        self.assertNotRegex(output.getvalue(), "private|https|build=|target=")

    def test_different_target_after_manual_setup_still_logs_staging(self):
        controller = preview.PreviewController(self.root, self.owner, "0.1.7")
        targets = [self.run, preview.Run(53, 457, "b" * 40)]
        with patch.object(preview, "_newest_run", side_effect=targets), \
                patch.object(preview, "stage_newer") as stage, \
                patch.object(preview.threading, "Thread") as thread, \
                patch("sys.stdout", new_callable=io.StringIO) as output:
            for now, run in zip((0, 120), targets):
                folder = self.root / str(run.number)
                folder.mkdir()
                stage.return_value = preview.StagedPreview(run, folder / "fixture.exe", "0" * 64)
                controller.step(now, None)
                thread.call_args.kwargs["target"]()
                controller.step(now + 2, None)
                controller._installer = Mock()
                controller._installer.poll.return_value = 76
                controller.step(now + 4, None)
                self.assertEqual(controller.state, "preview_manual")
        for run in targets:
            self.assertIn(f"operation=staging result=preview_waiting target={run.number}", output.getvalue())
