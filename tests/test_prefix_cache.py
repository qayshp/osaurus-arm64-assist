"""Unit tests for the prompt-prefix reuse decision, without native hardware."""
import unittest

from osaurus_arm64_assist.engine import Engine, common_prefix_length


class FakeApi:
    def __init__(self, remover=None):
        self.remover = remover
        self.trimmed, self.cleared, self.resets = [], [], 0

    def llama_get_memory(self, context):
        return ("memory", context)

    def llama_memory_clear(self, memory, keep_logits):
        self.cleared.append((memory, keep_logits))

    def llama_perf_context_reset(self, context):
        self.resets += 1

    def memory_seq_rm(self):
        return self.remover


class FakeContext:
    def __init__(self, name):
        self.context = name


def fake_engine(api, cached, secondary=False, prompt_cache=True):
    instance = Engine.__new__(Engine)
    instance.profile = {"prompt_cache": prompt_cache}
    instance.api = api
    instance.primary = FakeContext("primary")
    instance.secondary = FakeContext("secondary") if secondary else None
    instance.cached_tokens = list(cached) if cached is not None else None
    return instance


class PrefixTests(unittest.TestCase):
    def test_common_prefix_length(self):
        self.assertEqual(common_prefix_length(None, [1, 2]), 0)
        self.assertEqual(common_prefix_length([], [1, 2]), 0)
        self.assertEqual(common_prefix_length([1, 2, 3], [1, 2, 3]), 3)
        self.assertEqual(common_prefix_length([1, 2, 3, 4], [1, 2, 9]), 2)
        self.assertEqual(common_prefix_length([1, 2], [5, 6]), 0)
        self.assertEqual(common_prefix_length([1, 2], [1, 2, 3]), 2)


class PrepareContextTests(unittest.TestCase):
    def test_no_cached_prompt_clears(self):
        calls = []
        api = FakeApi(lambda memory, seq, start, end: calls.append((memory, seq, start, end)) or True)
        engine = fake_engine(api, None, secondary=True)
        reuse, _ = engine._prepare_contexts([1, 2, 3])
        self.assertEqual(reuse, 0)
        self.assertEqual(calls, [])
        self.assertEqual([memory for memory, _ in api.cleared], [("memory", "primary"), ("memory", "secondary")])
        self.assertTrue(all(keep for _, keep in api.cleared))

    def test_identical_prompt_keeps_all_but_the_last_token(self):
        calls = []
        api = FakeApi(lambda memory, seq, start, end: calls.append((memory, seq, start, end)) or True)
        engine = fake_engine(api, [1, 2, 3])
        reuse, _ = engine._prepare_contexts([1, 2, 3])
        self.assertEqual(reuse, 2)
        self.assertEqual(calls, [(("memory", "primary"), 0, 2, -1)])
        self.assertEqual(api.cleared, [])

    def test_shared_prefix_is_trimmed_for_every_context(self):
        calls = []
        api = FakeApi(lambda memory, seq, start, end: calls.append((memory, seq, start, end)) or True)
        engine = fake_engine(api, [1, 2, 3, 4], secondary=True)
        reuse, _ = engine._prepare_contexts([1, 2, 9])
        self.assertEqual(reuse, 2)
        self.assertEqual([call[0] for call in calls], [("memory", "primary"), ("memory", "secondary")])
        self.assertTrue(all(call[1:] == (0, 2, -1) for call in calls))
        self.assertEqual(api.cleared, [])

    def test_different_prompt_clears(self):
        calls = []
        api = FakeApi(lambda memory, seq, start, end: calls.append((memory, seq, start, end)) or True)
        engine = fake_engine(api, [5, 6])
        reuse, _ = engine._prepare_contexts([1, 2])
        self.assertEqual(reuse, 0)
        self.assertEqual(calls, [])
        self.assertEqual(len(api.cleared), 1)

    def test_single_token_prompt_is_always_decoded_again(self):
        calls = []
        api = FakeApi(lambda memory, seq, start, end: calls.append((memory, seq, start, end)) or True)
        engine = fake_engine(api, [7])
        reuse, _ = engine._prepare_contexts([7])
        self.assertEqual(reuse, 0)
        self.assertEqual(calls, [])
        self.assertEqual(len(api.cleared), 1)

    def test_switch_off_clears_even_an_identical_prompt(self):
        calls = []
        api = FakeApi(lambda memory, seq, start, end: calls.append((memory, seq, start, end)) or True)
        engine = fake_engine(api, [1, 2, 3], prompt_cache=False)
        reuse, _ = engine._prepare_contexts([1, 2, 3])
        self.assertEqual(reuse, 0)
        self.assertEqual(calls, [])
        self.assertEqual(len(api.cleared), 1)

    def test_missing_symbol_keeps_todays_clear(self):
        api = FakeApi(None)
        engine = fake_engine(api, [1, 2, 3])
        reuse, _ = engine._prepare_contexts([1, 2, 3])
        self.assertEqual(reuse, 0)
        self.assertEqual(len(api.cleared), 1)

    def test_engine_without_the_resolver_clears(self):
        class BareApi:
            def __init__(self):
                self.cleared = []

            def llama_get_memory(self, context):
                return context

            def llama_memory_clear(self, memory, keep_logits):
                self.cleared.append(memory)

            def llama_perf_context_reset(self, context):
                pass

        api = BareApi()
        engine = fake_engine(api, [1, 2, 3])
        reuse, _ = engine._prepare_contexts([1, 2, 3])
        self.assertEqual(reuse, 0)
        self.assertEqual(len(api.cleared), 1)

    def test_refused_trim_clears_every_context(self):
        api = FakeApi(lambda memory, seq, start, end: False)
        engine = fake_engine(api, [1, 2, 3], secondary=True)
        reuse, _ = engine._prepare_contexts([1, 2, 3])
        self.assertEqual(reuse, 0)
        self.assertEqual(len(api.cleared), 2)

    def test_failed_trim_call_clears_instead_of_raising(self):
        def remover(memory, seq, start, end):
            raise OSError("bad ABI")
        api = FakeApi(remover)
        engine = fake_engine(api, [1, 2, 3])
        reuse, _ = engine._prepare_contexts([1, 2, 3])
        self.assertEqual(reuse, 0)
        self.assertEqual(len(api.cleared), 1)

    def test_prepare_clears_the_cached_prompt(self):
        api = FakeApi(lambda memory, seq, start, end: True)
        engine = fake_engine(api, [1, 2, 3])
        engine._prepare_contexts([1, 2, 3])
        self.assertIsNone(engine.cached_tokens)


if __name__ == "__main__":
    unittest.main()
