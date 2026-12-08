import unittest

from speculative import (Stats, best_k, draft_tokens, estimated_cost, greedy_generate,
                         greedy_next, speculative_generate, verify)
from toy_models import draft_model, target_model


def const(probs):
    return lambda ctx: dict(probs)


class Step1GreedyNext(unittest.TestCase):
    def test_picks_most_likely(self):
        self.assertEqual(greedy_next(const({"a": 0.2, "b": 0.7, "c": 0.1}), []), "b")

    def test_ties_alphabetical(self):
        self.assertEqual(greedy_next(const({"z": 0.5, "m": 0.5}), []), "m")

    def test_uses_context(self):
        self.assertEqual(greedy_next(target_model, ["the"]), "cat")


class Step2Draft(unittest.TestCase):
    def test_k_tokens(self):
        self.assertEqual(draft_tokens(draft_model, ["the"], 3), ["cat", "sat", "on"])

    def test_does_not_mutate_context(self):
        ctx = ["the"]
        draft_tokens(draft_model, ctx, 2)
        self.assertEqual(ctx, ["the"])


class Step3Verify(unittest.TestCase):
    def test_partial_accept(self):
        # target after "the cat sat on" says "a"; draft says "the"
        self.assertEqual(verify(target_model, ["the"], ["cat", "sat", "on", "the"]),
                         (["cat", "sat", "on"], "a"))

    def test_first_token_rejected(self):
        self.assertEqual(verify(target_model, ["the"], ["dog"]), ([], "cat"))

    def test_all_accepted_gives_bonus(self):
        self.assertEqual(verify(target_model, ["the"], ["cat", "sat"]), (["cat", "sat"], "on"))


class Step4Generate(unittest.TestCase):
    def test_identical_to_greedy(self):
        for k in (1, 3, 5):
            for prompt in (["the"], ["a", "dog"], []):
                toks, _ = speculative_generate(target_model, draft_model, prompt, 30, k)
                self.assertEqual(toks, greedy_generate(target_model, prompt, 30), (k, prompt))

    def test_fewer_target_passes(self):
        _, stats = speculative_generate(target_model, draft_model, ["the"], 40, 4)
        self.assertIsInstance(stats, Stats)
        self.assertLess(stats.target_passes, 40)
        self.assertGreater(stats.acceptance_rate, 0)
        self.assertLess(stats.acceptance_rate, 1)

    def test_perfect_draft(self):
        toks, stats = speculative_generate(target_model, target_model, ["the"], 20, 4)
        self.assertEqual(stats.accepted, stats.drafted)
        self.assertEqual(stats.target_passes, 4)  # 5 tokens per pass


class Step5Cost(unittest.TestCase):
    def test_estimated_cost(self):
        self.assertAlmostEqual(estimated_cost(Stats(target_passes=10, drafted=40, accepted=30), 0.1), 14.0)

    def test_best_k_is_cheapest(self):
        for dc in (0.01, 0.2, 0.6):
            k = best_k(target_model, draft_model, ["the"], 40, dc)
            costs = {kk: estimated_cost(speculative_generate(target_model, draft_model, ["the"], 40, kk)[1], dc)
                     for kk in range(1, 9)}
            self.assertEqual(costs[k], min(costs.values()))
            self.assertEqual(k, min(kk for kk, c in costs.items() if c == costs[k]))

    def test_expensive_draft_prefers_short(self):
        self.assertEqual(best_k(target_model, draft_model, ["the"], 40, 5.0), 1)


if __name__ == "__main__":
    unittest.main()
