"""Compatibility probe checks; injected facts, no Windows PC and no model."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from osaurus_arm64_assist import compat


class EntryTests(unittest.TestCase):
    def test_entry_rejects_an_unknown_status(self):
        with self.assertRaises(ValueError):
            compat.entry("Memory", "great", "detail")

    def test_size_formats_gib_and_mib_and_unknown_values(self):
        self.assertEqual(compat.size(8*compat.GIB), "8.0 GiB")
        self.assertEqual(compat.size(851*1024**2), "851 MiB")
        for value in (None, -1, "1024", True):
            with self.subTest(value=value):
                self.assertEqual(compat.size(value), "unknown")


class PlatformTests(unittest.TestCase):
    def test_windows_arm64_with_native_python_passes(self):
        result = compat.platform_check("nt", "ARM64", "win_arm64")
        self.assertEqual(result["status"], "ok")

    def test_other_operating_systems_fail(self):
        self.assertEqual(compat.platform_check("posix", "aarch64", "linux_aarch64")["status"], "fail")

    def test_x64_hardware_fails(self):
        result = compat.platform_check("nt", "AMD64", "win_amd64")
        self.assertEqual(result["status"], "fail")
        self.assertIn("Snapdragon", result["detail"])

    def test_emulated_x64_python_fails_even_on_arm64(self):
        result = compat.platform_check("nt", "ARM64", "win_amd64")
        self.assertEqual(result["status"], "fail")
        self.assertIn("ARM64 CPython", result["detail"])


class MemoryTests(unittest.TestCase):
    def test_unknown_total_is_a_warning(self):
        self.assertEqual(compat.memory_check(None, None)["status"], "warn")

    def test_less_than_eight_gib_fails(self):
        self.assertEqual(compat.memory_check(6*compat.GIB, 3*compat.GIB)["status"], "fail")

    def test_low_free_memory_warns_and_names_the_biggest_number_first(self):
        result = compat.memory_check(16*compat.GIB, 851*1024**2)
        self.assertEqual(result["status"], "warn")
        self.assertIn("851 MiB", result["detail"])

    def test_sixteen_gib_with_free_memory_passes(self):
        self.assertEqual(compat.memory_check(16*compat.GIB, 6*compat.GIB)["status"], "ok")

    def test_an_eight_gib_pc_warns_about_model_size(self):
        result = compat.memory_check(8*compat.GIB, 4*compat.GIB)
        self.assertEqual(result["status"], "warn")
        self.assertIn("16 GiB", result["detail"])


class RuntimeTests(unittest.TestCase):
    def runtime(self, *, exists=True, matches=True, extras=(), verified=True):
        return {"verified": verified and exists and matches and not extras,
                "files": [{"file": "llama.dll", "exists": exists, "sha256_matches": matches}],
                "unexpected_native_files": list(extras)}

    def test_verified_runtime_passes(self):
        self.assertEqual(compat.runtime_check(self.runtime())["status"], "ok")

    def test_missing_runtime_file_fails_with_the_file_name(self):
        result = compat.runtime_check(self.runtime(exists=False))
        self.assertEqual(result["status"], "fail")
        self.assertIn("llama.dll", result["detail"])

    def test_changed_hash_fails(self):
        self.assertEqual(compat.runtime_check(self.runtime(matches=False))["status"], "fail")

    def test_unexpected_native_file_fails(self):
        result = compat.runtime_check(self.runtime(extras=("extra.dll",)))
        self.assertEqual(result["status"], "fail")
        self.assertIn("extra.dll", result["detail"])

    def test_uninspected_runtime_is_only_a_warning(self):
        self.assertEqual(compat.runtime_check(None)["status"], "warn")


class ModelTests(unittest.TestCase):
    def test_no_profile_is_a_warning(self):
        self.assertEqual(compat.model_check([])["status"], "warn")

    def test_a_missing_file_fails_and_is_named(self):
        result = compat.model_check([{"id": "raptor/hybrid", "path": "/nowhere/model.gguf"}])
        self.assertEqual(result["status"], "fail")
        self.assertIn("raptor/hybrid", result["detail"])

    def test_present_files_pass(self):
        result = compat.model_check([{"id": "self", "path": __file__}])
        self.assertEqual(result["status"], "ok")


class EndpointAndDriverTests(unittest.TestCase):
    def test_answering_helper_passes_and_silence_only_warns(self):
        self.assertEqual(compat.endpoint_check(True, 1337)["status"], "ok")
        result = compat.endpoint_check(False, 1337)
        self.assertEqual(result["status"], "warn")
        self.assertIn("1337", result["detail"])

    def test_catalog_state_comes_from_the_runtime_report(self):
        report = {"files": [{"file": "libggml-htp.cat", "exists": True},
                            {"file": "libggml-htp.inf", "exists": True}]}
        self.assertIs(compat.catalog_present(report), True)
        self.assertIs(compat.catalog_present({"files": [{"file": "libggml-htp.cat", "exists": False}]}), False)
        self.assertIsNone(compat.catalog_present({"files": []}))
        self.assertIsNone(compat.catalog_present(None))

    def test_a_signed_catalog_is_a_hint_not_proof(self):
        result = compat.driver_check(True)
        self.assertEqual(result["status"], "ok")
        self.assertIn("model test", result["detail"])
        self.assertEqual(compat.driver_check(False)["status"], "warn")
        self.assertEqual(compat.driver_check(None)["status"], "warn")


class CollectionTests(unittest.TestCase):
    def collect_on_arm64(self, config, runtime, *, reachable, python_tag="win-arm64"):
        memory = {"total_physical_bytes": 16 * compat.GIB, "available_physical_bytes": 8 * compat.GIB}
        with patch.object(compat, "os", SimpleNamespace(name="nt")), \
                patch.object(compat.platform, "machine", return_value="ARM64"), \
                patch.object(compat.sysconfig, "get_platform", return_value=python_tag):
            return compat.collect(config, runtime, reachable=reachable, memory=memory)

    def test_collect_builds_one_row_per_check_with_injected_facts(self):
        config = {"port": 8082, "runtime_dir": "/nowhere", "models": [{"id": "self", "path": __file__}]}
        checks = self.collect_on_arm64(config, {"files": [], "verified": True}, reachable=True)
        self.assertEqual([value["name"] for value in checks],
            ["Windows on ARM64", "Memory", "Runtime files", "Model files", "Helper server", "NPU driver"])
        self.assertEqual(len(compat.table(checks).splitlines()), len(checks))

    def test_collect_allows_warnings_on_native_arm64(self):
        checks = self.collect_on_arm64({"port": 8082, "models": []}, None, reachable=False)
        self.assertFalse(compat.failed(checks))
        self.assertIn("warn", [row["status"] for row in checks])

    def test_collect_prioritizes_emulated_python_failure_over_warnings(self):
        checks = self.collect_on_arm64({"port": 8082, "models": []}, None,
                                       reachable=False, python_tag="win-amd64")
        self.assertTrue(compat.failed(checks))
        self.assertTrue(compat.first_action(checks).startswith("Fix first: ARM64 Python"))

    def test_probe_endpoint_does_not_raise_on_a_closed_port(self):
        self.assertIs(compat.probe_endpoint(1, timeout=.2), False)


class SummaryTests(unittest.TestCase):
    def test_a_failure_comes_before_a_warning_and_an_ok(self):
        checks = [compat.entry("ok", "ok", "fine"), compat.entry("warn", "warn", "unload the model"),
                  compat.entry("fail", "fail", "reinstall the runtime")]
        self.assertTrue(compat.first_action(checks).startswith("Fix first: fail"))
        self.assertIs(compat.failed(checks), True)

    def test_warnings_are_named_but_do_not_fail_the_check(self):
        checks = [compat.entry("ok", "ok", "fine"), compat.entry("warn", "warn", "close an app")]
        self.assertTrue(compat.first_action(checks).startswith("Fix first: warn"))
        self.assertIs(compat.failed(checks), False)

    def test_all_clear_reports_no_blocking_problem(self):
        self.assertIn("No blocking problem", compat.first_action([compat.entry("ok", "ok", "fine")]))
        self.assertIn("No blocking problem", compat.first_action([]))

    def test_table_aligns_status_and_name_columns(self):
        lines = compat.table([compat.entry("Memory", "ok", "8.0 GiB free."),
                              compat.entry("Runtime files", "fail", "Reinstall.")]).splitlines()
        self.assertTrue(lines[0].startswith("OK    Memory"))
        self.assertTrue(lines[1].startswith("FAIL  Runtime files"))
        self.assertEqual(lines[0].index("8.0 GiB"), lines[1].index("Reinstall"))


if __name__ == "__main__":
    unittest.main()
