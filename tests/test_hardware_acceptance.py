"""Offline replay of public synthetic answers. Only the admission counters are simulated."""
import contextlib
import io
import json
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "tools"), *sys.path]):
    import hardware_acceptance as client


class HardwareAcceptanceTests(unittest.TestCase):
    def setUp(self):
        receipt = client.ROOT / "evidence/osaurus-1.0.4-revalidation.json"
        sample = json.loads(receipt.read_text(encoding="utf-8"))["raptor_acceptance"]
        self.profile, self.route = sample["profile"], sample["routing_id"]
        self.model = self.profile["id"]
        self.listing = {"id": self.model, "context_length": 8192, "assist": {"mode": "hybrid", "synced": True}}
        self.cases = sample["cases"]
        self.records = [obs["companion_metrics"] for obs in sample["through_app_route_observations"]]
        self.helper, self.app = Mock(), Mock()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.config = Path(self.temp.name) / "config.json"
        self.output = Path(self.temp.name) / "output.json"
        self.config.write_text(json.dumps({"api_key": "PRIVATE_TEST_TOKEN", "models": []}), encoding="utf-8")
        self.secrets = patch.object(client, "SECRETS", [])
        self.secrets.start()
        self.addCleanup(self.secrets.stop)

    def answer(self, index):
        case = self.cases[index]
        data = {"choices": [case["answer"]], "usage": case["usage"], "sse_done": case["case"] == "unicode_sse"}
        if index < 7:
            data["assist"] = {**case["assist"], "metrics": case["stages"]}
        return data, case["client_timing"]

    def snapshot(self, index, **changes):
        return {"instance_id": "PRIVATE_INSTANCE", "inference_sequence": 7 + index, "busy": False,
                "last_request": self.records[index - 1] if index else None, **changes}, {}

    def run_tool(self, *args):
        argv = ["--config", str(self.config), "--model", self.model, "--output", str(self.output), *args]
        with patch.object(client, "Client", side_effect=[self.helper, self.app]), contextlib.redirect_stdout(io.StringIO()):
            code = client.main(argv)
        raw = self.output.read_text(encoding="utf-8")
        self.assertNotIn("PRIVATE_", raw)
        result = json.loads(raw)
        self.assertEqual(code, 0 if result["passed"] else 1)
        return result

    def test_all_fourteen_8k_checks_with_normalized_app_responses(self):
        snapshots = [self.snapshot(i + j) for i in range(7) for j in (0, 1)]
        self.helper.request.side_effect = [({"data": [self.listing]}, {}), *(self.answer(i) for i in range(7)), *snapshots]
        self.app.request.side_effect = [self.answer(i) for i in range(7, 14)]
        result = self.run_tool("--context", "8192", "--osaurus-url", "http://localhost:1337", "--routing-id", self.route)
        self.assertTrue(result["passed"], result["cases"])
        self.assertEqual(len(result["cases"]), 14)
        self.assertEqual([call.args for call in self.helper.request.call_args_list[8:]], [("/metrics",)] * 14)
        for row in result["cases"][7:]:
            self.assertEqual(row["request"]["model"], self.route)
            self.assertTrue(row["contract_checks"]["one_admission"])
            self.assertGreater(row["stages"]["state_bytes"], 0)

    def test_legacy_fixed_2k_and_old_server(self):
        self.config.write_text(json.dumps({"api_key": "PRIVATE_TEST_TOKEN", "models": [
            {"id": self.model, "mode": "hybrid", "path": "test.gguf"}]}), encoding="utf-8")
        replies = [self.answer(0), self.answer(1)]
        for data, _ in replies:
            data["assist"]["context_length"] = 2048
        one, two = ({**record, "context_length": 2048} for record in self.records[:2])
        self.helper.request.side_effect = [({"data": [{"id": self.model, "max_model_len": 2048}]}, {}), *replies,
                                           *(({"last_request": record}, {}) for record in (None, one, one, two))]
        self.app.request.side_effect = [self.answer(7), self.answer(8)]
        result = self.run_tool("--quick", "--osaurus-url", "http://localhost:1337", "--routing-id", self.route)
        self.assertTrue(result["passed"])
        self.assertTrue(result["advertised_context_2048"])
        self.assertTrue(all(row["contract_checks"]["context_2048"] for row in result["cases"]))

    def test_unknown_duplicate_wrong_mode_or_wrong_context_stops_before_inference(self):
        for entries in ([], [self.listing] * 2, [{**self.listing, "context_length": 2048}],
                        [{**self.listing, "assist": {"synced": True, "mode": "osaurus"}}]):
            with self.subTest(entries=entries):
                self.helper.reset_mock()
                self.helper.request.return_value = ({"data": entries}, {})
                self.assertFalse(self.run_tool("--context", "8192")["passed"])
                self.helper.request.assert_called_once_with("/v1/models")

    def test_wrong_inner_model_cannot_start_a_routed_run(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.run_tool("--osaurus-url", "http://localhost:1337", "--routing-id", "provider/raptor")
        self.helper.request.assert_not_called()

    def routed_first(self, before, after):
        self.helper.request.side_effect = [before, after, self.snapshot(1), self.snapshot(2)]
        self.app.request.side_effect = [self.answer(7), self.answer(8)]
        return client.exercise(self.app, "osaurus", self.profile, quick=True,
                               helper=self.helper, routing_id=self.route)[0]

    def test_no_credit_for_stale_ambiguous_or_delegated_metrics_even_with_correct_answer(self):
        first = self.records[0]
        for change in ({"instance_id": "restarted"}, {"inference_sequence": 9},
                       {"last_request": None}, {"last_request": self.records[1]},
                       {"last_request": {**first, "benchmark": True}},
                       {"last_request": {**first, "model": "different"}},
                       {"last_request": {**first, "actual_mode": "osaurus-native"}},
                       {"last_request": {**first, "fallback_reason": "osaurus_residency_policy"}},
                       {"last_request": {**first, "context_length": 2048}},
                       {"last_request": {**first, "metrics": {"state_bytes": 0, "state_transfer_seconds": .1}}}):
            with self.subTest(fields=list(change)):
                row = self.routed_first(self.snapshot(0, last_request=self.records[1]), self.snapshot(1, **change))
                self.assertTrue(row["quality_ok"])
                self.assertFalse(row["passed"])

    def test_busy_or_unidentified_8k_server_cannot_start_inference(self):
        for start in (self.snapshot(0, busy=True), ({"last_request": None}, {})):
            self.helper.request.return_value = start
            rows = client.exercise(self.app, "osaurus", self.profile, quick=True, helper=self.helper, routing_id=self.route)
            self.assertTrue(all(row["failure_category"] == "metrics" for row in rows))
            self.app.request.assert_not_called()

    def test_allow_slot_release_after_stream_completion(self):
        self.helper.request.side_effect = [self.snapshot(1, busy=True), self.snapshot(1)]
        with patch.object(client.time, "sleep") as sleep:
            self.assertFalse(client.snapshot(self.helper, 8192, after=True)["busy"])
        sleep.assert_called_once()

    def test_8k_benchmark_requires_actual_context_and_positive_handoff(self):
        body = {"seed": 42, "repetitions": 1, "warmup": 0, "prompt_tokens": 1, "generated_tokens": 2}
        run = {"assist": dict(self.records[0]), "metrics": dict(self.records[0]["metrics"]), "generated_ids": [3, 4],
               "usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3}}
        result = {"settings": body, "input_ids": [random.Random(42).randrange(32000)], "runs": [run]}
        self.assertTrue(client.benchmark_result(result, body, self.profile)["passed"])
        for field, changes in (("assist", {"context_length": 2048}), ("metrics", {"state_bytes": True}),
                               ("metrics", {"state_transfer_seconds": 0})):
            with patch.dict(run[field], changes):
                self.assertFalse(client.benchmark_result(result, body, self.profile)["passed"])
