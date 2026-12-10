"""Real loopback HTTP contracts backed by a fake manager, never a model/DLL."""
import http.client
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

from osaurus_arm64_assist.lifecycle import MemoryPressure, WorkerFailure
from osaurus_arm64_assist.idle_policy import IdlePolicy
from osaurus_arm64_assist import server
from osaurus_arm64_assist.server import AssistServer, reply_status


class FakeManager:
    def __init__(self):
        self.config = {
            "api_key": "synthetic-test-only-key-not-a-credential",
            "models_source": "fixed",
            "models": [{"id": "synthetic-cpu", "mode": "cpu", "context": 2048},
                       {"id": "hidden", "mode": "npu", "enabled": False, "context": 4096}],
        }
        self.lock = threading.Lock()
        self.child = self.job = self.active_profile = self.last_metrics = None
        self.requests = []
        self.failure = None
        self.pause = False
        self.entered, self.release = threading.Event(), threading.Event()
        self.unloaded = False

    def refresh(self):
        return self.config

    def _stop(self):
        self.unloaded = True

    def generate(self, profile, request):
        self.requests.append((profile, request))
        if self.failure == "native":
            raise WorkerFailure("Synthetic worker stopped")
        if self.failure == "memory_pressure":
            raise MemoryPressure()
        if self.failure == "invalid":
            raise ValueError("Synthetic invalid model output")
        if request["tools"] and request["tool_choice"] != "none":
            text = "<tool_call>raw native tool text must be buffered</tool_call>"
            message = {"role": "assistant", "content": None, "tool_calls": [{
                "id": "call_synthetic", "type": "function", "function": {
                    "name": "lookup", "arguments": json.dumps({"query": "café"}, ensure_ascii=False)}}]}
            finish = "tool_calls"
        elif request["response_format"]["type"] == "json_object":
            text = '{"city":"東京"}'
            message, finish = {"role": "assistant", "content": text}, "stop"
        else:
            text = "café 你好."
            message, finish = {"role": "assistant", "content": text}, "stop"
        self.entered.set()
        yield {"type": "token", "text": text[:3]}
        if self.pause and not self.release.wait(5):
            raise WorkerFailure("Synthetic test wait timed out")
        yield {"type": "token", "text": text[3:]}
        finished = {"type": "done", "text": text, "message": message, "finish_reason": finish,
                    "usage": {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16},
                    "metrics": {"request_seconds": .12},
                    "assist": {"requested_mode": profile["mode"], "actual_mode": profile["mode"],
                               "cold_load": False, "load_seconds_this_request": 0, "metrics": {}}}
        self.last_metrics = finished["assist"]
        yield finished


class ServerContractTests(unittest.TestCase):
    def setUp(self):
        self.manager = FakeManager()
        self.server = AssistServer(("127.0.0.1", 0), self.manager, "synthetic-instance")
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=.01), daemon=True)
        self.thread.start()
        self.connections = []

    def tearDown(self):
        self.manager.release.set()
        for connection in self.connections:
            connection.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def connection(self):
        value = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        self.connections.append(value)
        return value

    def headers(self, **changes):
        value = {"Authorization": "Bearer " + self.manager.config["api_key"], "Content-Type": "application/json"}
        value.update(changes)
        return value

    def body(self, **changes):
        value = {"model": "synthetic-cpu", "messages": [{"role": "user", "content": "Synthetic test."}],
                 "max_tokens": 32, "temperature": 0}
        value.update(changes)
        return value

    def post(self, body=None, connection=None, headers=None, path="/v1/chat/completions"):
        connection = connection or self.connection()
        data = json.dumps(self.body() if body is None else body, ensure_ascii=False).encode("utf-8")
        connection.request("POST", path, body=data, headers=self.headers() if headers is None else headers)
        response = connection.getresponse()
        return response, response.read()

    @staticmethod
    def events(data):
        lines = [line[6:] for line in data.decode("utf-8").splitlines() if line.startswith("data: ")]
        return [json.loads(line) for line in lines if line != "[DONE]"], lines[-1]

    def test_models_require_auth_and_advertise_actual_context_only(self):
        connection = self.connection()
        connection.request("GET", "/v1/models", headers=self.headers())
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        body = json.loads(response.read())
        self.assertEqual([entry["id"] for entry in body["data"]], ["synthetic-cpu"])
        self.assertEqual(body["data"][0]["context_length"], 2048)
        self.assertEqual(body["data"][0]["max_model_len"], 2048)
        connection.request("GET", "/v1/models")
        response = connection.getresponse()
        self.assertEqual(response.status, 401)
        self.assertEqual(json.loads(response.read())["error"]["type"], "authentication_error")

    def test_last_reply_reports_native_handoff_and_sanitizes_fallback(self):
        hybrid = {"actual_mode": "hybrid", "load_seconds_this_request": 19.888,
                  "metrics": {"state_bytes": 64744644}}
        self.assertEqual(reply_status(hybrid), "Hexagon → CPU · load 19.89 s")
        self.assertEqual(reply_status({**hybrid, "metrics": {"state_bytes": 0}, "load_seconds_this_request": 0}),
                         "Hexagon · load 0 s")
        self.assertEqual(reply_status({"actual_mode": "cpu", "load_seconds_this_request": 1.5,
                                       "fallback_reason": "C:\\private\\worker.log"}),
                         "CPU · accelerator failed to load · load 1.50 s")

    def test_completed_native_reply_stays_available_after_benchmark_metrics(self):
        response, data = self.post(self.body(stream=True))
        self.assertEqual(response.status, 200, data)
        self.assertTrue(self.manager.lock.acquire(timeout=1))
        try:
            self.manager.last_metrics = {"benchmark": True}
        finally:
            self.manager.lock.release()
        connection = self.connection()
        connection.request("GET", "/health", headers=self.headers())
        response = connection.getresponse()
        self.assertEqual(json.loads(response.read())["last_reply"], "CPU · load 0 s")

    def test_public_health_names_only_the_ready_live_model(self):
        self.manager.active_profile = "raptor-hybrid"
        self.manager.ready = {"model_label": "Raptor-0.7-4B-Q6_K"}
        for alive, expected in ((True, "Raptor-0.7-4B-Q6_K"), (False, None)):
            with self.subTest(alive=alive):
                self.manager.child = SimpleNamespace(is_alive=lambda: alive)
                connection = self.connection()
                connection.request("GET", "/health")
                health = json.loads(connection.getresponse().read())
                self.assertEqual(health["active_model_label"], expected)
                self.assertEqual(health["model_ready"], alive)

    def test_public_health_reports_worker_memory_only_for_a_live_worker(self):
        self.manager.child = SimpleNamespace(is_alive=lambda: True, pid=77)
        with mock.patch("osaurus_arm64_assist.server.worker_status",
                        return_value={"pid": 77, "working_set_bytes": 4096}) as status:
            connection = self.connection()
            connection.request("GET", "/health")
            health = json.loads(connection.getresponse().read())
        self.assertEqual(health["worker"], {"pid": 77, "working_set_bytes": 4096})
        status.assert_called_once_with(self.manager.child)
        self.manager.child = None
        connection = self.connection()
        connection.request("GET", "/health")
        self.assertIsNone(json.loads(connection.getresponse().read())["worker"])

    def test_public_health_includes_only_safe_idle_policy_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            policy_config = {"idle_source": "osaurus", "idle_seconds": 300,
                "osaurus_url": "http://127.0.0.1:1444", "api_key": "private-fixture-api-key",
                "runtime_dir": "private-fixture-runtime-path"}
            policy = self.manager.idle_policy = IdlePolicy(Path(folder)/"config.json", lambda: policy_config, autostart=False)
            try:
                connection = self.connection()
                connection.request("GET", "/health")
                response = connection.getresponse()
                raw = response.read().decode("utf-8")
                self.assertEqual(response.status, 200)
                metadata = json.loads(raw)["idle_policy"]
                self.assertEqual(metadata, {"mode": "osaurus", "seconds": 300, "status": "fallback",
                    "error": None, "setting": "idleUnloadSeconds"})
                for private in (policy_config["api_key"], policy_config["runtime_dir"], policy_config["osaurus_url"],
                        self.manager.config["api_key"], folder):
                    self.assertNotIn(private, raw)
                self.assertIsNone(policy._thread, "health test must not start a watcher or contact real Osaurus")
            finally:
                policy.close()

    def test_persistent_connection_success_then_error_then_success(self):
        connection = self.connection()
        connection.request("GET", "/health")
        first = connection.getresponse()
        self.assertEqual(first.status, 200)
        self.assertEqual(json.loads(first.read())["instance_id"], "synthetic-instance")
        bad, data = self.post(self.body(messages=[]), connection=connection)
        self.assertEqual(bad.status, 400)
        self.assertIn("application/json", bad.getheader("Content-Type"))
        self.assertIn("error", json.loads(data))
        good, data = self.post(connection=connection)
        self.assertEqual(good.status, 200)
        self.assertEqual(json.loads(data)["choices"][0]["message"]["content"], "café 你好.")

    def test_forbidden_origin_post_returns_403(self):
        response, _ = self.post(headers=self.headers(Origin="https://untrusted.invalid"))
        self.assertEqual(response.status, 403)
        self.assertEqual(self.manager.requests, [])

    def test_bad_auth_with_unread_body_closes_connection_and_server_recovers(self):
        connection = self.connection()
        try:
            response, data = self.post(connection=connection, headers={"Content-Type": "application/json"})
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError,
                http.client.RemoteDisconnected, http.client.IncompleteRead):
            # Authorization is checked before reading an untrusted request body.
            # Closing with unread bytes can produce a Windows TCP reset before
            # the client receives all of the 401. Both outcomes reject this
            # transport; do not require production to drain unauthenticated data.
            connection.close()
        else:
            self.assertEqual(response.status, 401)
            self.assertEqual(response.getheader("Connection"), "close")
            self.assertTrue(response.will_close)
            self.assertIn("error", json.loads(data))
        self.assertIsNone(connection.sock, "the rejected TCP transport cannot remain reusable")
        self.assertEqual(self.manager.requests, [], "unauthenticated bytes must never reach inference")

        fresh = self.connection()
        fresh.request("GET", "/health")
        healthy = fresh.getresponse()
        self.assertEqual(healthy.status, 200)
        self.assertEqual(json.loads(healthy.read())["instance_id"], "synthetic-instance")
        self.assertEqual(self.manager.requests, [])
        response, data = self.post(connection=fresh)
        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(data)["choices"][0]["message"]["content"], "café 你好.")
        self.assertEqual(len(self.manager.requests), 1, "only the fresh authenticated request may run")

    def test_nonstream_unicode_and_usage(self):
        response, data = self.post()
        self.assertEqual(response.status, 200)
        result = json.loads(data)
        self.assertEqual(result["object"], "chat.completion")
        self.assertEqual(result["choices"][0]["message"], {"role": "assistant", "content": "café 你好."})
        self.assertEqual(result["usage"], {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16})
        self.assertGreaterEqual(result["assist"]["api_seconds"], 0)

    def test_stream_unicode_usage_and_terminal_marker(self):
        response, data = self.post(self.body(stream=True, stream_options={"include_usage": True}))
        self.assertEqual(response.status, 200)
        self.assertIn("text/event-stream", response.getheader("Content-Type"))
        events, marker = self.events(data)
        self.assertEqual(marker, "[DONE]")
        deltas = [event["choices"][0]["delta"] for event in events if event["choices"]]
        self.assertEqual(deltas[0], {"role": "assistant"})
        self.assertEqual("".join(delta.get("content", "") for delta in deltas), "café 你好.")
        self.assertEqual(events[-1]["choices"], [])
        self.assertEqual(events[-1]["usage"]["total_tokens"], 16)
        self.assertEqual(events[-2]["choices"][0]["finish_reason"], "stop")
        self.assertEqual(len({event["id"] for event in events}), 1)

    def tools(self):
        return [{"type": "function", "function": {"name": "lookup", "parameters": {
            "type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}}]

    def test_nonstream_tool_result_is_structured(self):
        response, data = self.post(self.body(tools=self.tools()))
        self.assertEqual(response.status, 200)
        choice = json.loads(data)["choices"][0]
        self.assertEqual(choice["finish_reason"], "tool_calls")
        self.assertIsNone(choice["message"]["content"])
        call = choice["message"]["tool_calls"][0]
        self.assertEqual(call["type"], "function")
        self.assertEqual(call["function"]["name"], "lookup")
        self.assertEqual(json.loads(call["function"]["arguments"]), {"query": "café"})

    def test_stream_tool_result_buffers_native_markup(self):
        response, data = self.post(self.body(stream=True, tools=self.tools()))
        self.assertEqual(response.status, 200)
        events, marker = self.events(data)
        self.assertEqual(marker, "[DONE]")
        self.assertNotIn(b"raw native tool text", data)
        call_chunks = [event["choices"][0]["delta"]["tool_calls"] for event in events
                       if event["choices"] and event["choices"][0]["delta"].get("tool_calls")]
        self.assertEqual(len(call_chunks), 1)
        self.assertEqual(call_chunks[0][0]["index"], 0)
        self.assertEqual(json.loads(call_chunks[0][0]["function"]["arguments"]), {"query": "café"})
        self.assertEqual(events[-1]["choices"][0]["finish_reason"], "tool_calls")

    def test_stream_json_object_is_emitted_as_complete_validated_text(self):
        response, data = self.post(self.body(stream=True, response_format={"type": "json_object"}))
        self.assertEqual(response.status, 200)
        events, marker = self.events(data)
        contents = [event["choices"][0]["delta"]["content"] for event in events
                    if event["choices"] and event["choices"][0]["delta"].get("content")]
        self.assertEqual(marker, "[DONE]")
        self.assertEqual(len(contents), 1)
        self.assertEqual(json.loads(contents[0]), {"city": "東京"})

    def test_preview_reservation_waits_for_idle_then_pauses_new_chat(self):
        reservation = {"token": "00000000-aaaa-bbbb-cccc-111111111111"}
        with self.manager.lock:
            response, _ = self.post(reservation, path="/admin/update/reserve")
            self.assertEqual(response.status, 409)
        response, body = self.post(reservation, path="/admin/update/reserve")
        self.assertEqual((response.status, json.loads(body)), (200, {"reserved": True}))
        response, _ = self.post()
        self.assertEqual(response.status, 503)
        response, _ = self.post({"token": "ffffffff-aaaa-bbbb-cccc-111111111111"}, path="/admin/update/release")
        self.assertEqual(response.status, 409)
        response, body = self.post(reservation, path="/admin/update/release")
        self.assertEqual((response.status, json.loads(body)), (200, {"reserved": False}))
        response, _ = self.post()
        self.assertEqual(response.status, 200)

    def test_busy_request_returns_429_while_health_remains_responsive(self):
        self.manager.pause = True
        result = []

        def first_request():
            try:
                connection = self.connection()
                response, data = self.post(connection=connection)
                result.append((response.status, json.loads(data)))
            except Exception as error:
                result.append(error)

        caller = threading.Thread(target=first_request, daemon=True)
        caller.start()
        self.assertTrue(self.manager.entered.wait(2))
        connection = self.connection()
        connection.request("GET", "/health")
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        self.assertTrue(json.loads(response.read())["busy"])
        response, data = self.post()
        self.assertEqual(response.status, 429)
        self.assertEqual(response.getheader("Retry-After"), "1")
        self.assertEqual(json.loads(data)["error"]["type"], "rate_limit_error")
        self.manager.release.set()
        caller.join(2)
        self.assertFalse(caller.is_alive())
        self.assertEqual(result[0][0], 200)
        self.assertEqual(len(self.manager.requests), 1)

    def test_inference_queue_is_off_by_default(self):
        with self.manager.lock:
            self.assertFalse(server.acquire_inference(self.manager))

    def test_configured_queue_waits_for_the_running_reply(self):
        self.manager.config["queue_seconds"] = 1
        result = []
        with self.manager.lock:
            waiter = threading.Thread(target=lambda: result.append(server.acquire_inference(self.manager)),
                                      daemon=True)
            waiter.start()
            waiter.join(0.2)
            self.assertEqual(result, [])
        waiter.join(2)
        self.assertEqual(result, [True])
        self.manager.lock.release()

    def test_unknown_and_disabled_models_do_not_start_worker(self):
        for model in ("does-not-exist", "hidden"):
            with self.subTest(model=model):
                response, data = self.post(self.body(model=model))
                self.assertEqual(response.status, 404)
                self.assertIn("error", json.loads(data))
        self.assertEqual(self.manager.requests, [])

    def test_nan_payload_is_rejected_before_inference(self):
        response, data = self.post(self.body(temperature=float("nan")))
        self.assertEqual(response.status, 400)
        self.assertIn("Non-finite", json.loads(data)["error"]["message"])
        self.assertEqual(self.manager.requests, [])

    def test_oversized_content_length_is_rejected_without_reading_body(self):
        connection = self.connection()
        connection.request("POST", "/v1/chat/completions", body=b"", headers={
            **self.headers(), "Content-Length": str(4*1024*1024 + 1)})
        response = connection.getresponse()
        self.assertEqual(response.status, 400)
        self.assertEqual(response.getheader("Connection"), "close")
        response.read()
        self.assertEqual(self.manager.requests, [])

    def test_native_failure_returns_service_unavailable(self):
        self.manager.failure = "native"
        response, data = self.post()
        self.assertEqual(response.status, 503)
        self.assertEqual(json.loads(data)["error"]["type"], "native_worker_error")

    def test_memory_pressure_rejects_before_stream_and_allows_retry(self):
        self.manager.failure = "memory_pressure"
        response, data = self.post(self.body(stream=True))
        self.assertEqual(response.status, 503)
        self.assertIn("application/json", response.getheader("Content-Type"))
        self.assertEqual(json.loads(data)["error"]["code"], "memory_pressure")
        self.manager.failure = None
        response, _ = self.post()
        self.assertEqual(response.status, 200)

    def test_invalid_model_output_returns_json_error_before_stream_headers(self):
        self.manager.failure = "invalid"
        response, data = self.post(self.body(stream=True, tools=self.tools()))
        self.assertEqual(response.status, 400)
        self.assertIn("application/json", response.getheader("Content-Type"))
        self.assertIn("error", json.loads(data))


if __name__ == "__main__":
    unittest.main()
