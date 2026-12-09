import unittest

from router import run_cascade, select_plan, should_switch_root, simulate_session, turn_cost
from sim_data import DEFAULT_MODELS, EFFORT_TABLES, Plan, ToyWorkers, TurnSpec


class Step1TurnCost(unittest.TestCase):
    def test_warm_vs_cold_history(self):
        m = DEFAULT_MODELS["frontier"]  # input=10, cached=1, output=30
        cold = turn_cost(100_000, 1_000, 500, cache_warm=False, model=m)
        warm = turn_cost(100_000, 1_000, 500, cache_warm=True, model=m)
        self.assertAlmostEqual(cold, 1.0 + 0.01 + 0.015)
        self.assertAlmostEqual(warm, 0.1 + 0.01 + 0.015)


class Step2Cascade(unittest.TestCase):
    def test_accepts_good_draft_without_escalation(self):
        t = TurnSpec(1, complexity=6, verifiable=True, new_tokens=1000, task_delta=0.1, expected_gain=0.0, draft_quality=4)
        ans, cost, esc = run_cascade(
            t, 20_000, True,
            DEFAULT_MODELS["mini"], DEFAULT_MODELS["judge"], DEFAULT_MODELS["frontier"],
            ToyWorkers(),
        )
        self.assertFalse(esc)
        self.assertIn("mini", ans)
        self.assertGreater(cost, 0.0)

    def test_escalates_weak_draft(self):
        t = TurnSpec(2, complexity=8, verifiable=True, new_tokens=1000, task_delta=0.1, expected_gain=0.0, draft_quality=1)
        ans, cost_esc, esc = run_cascade(
            t, 20_000, True,
            DEFAULT_MODELS["mini"], DEFAULT_MODELS["judge"], DEFAULT_MODELS["frontier"],
            ToyWorkers(),
        )
        self.assertTrue(esc)
        self.assertIn("repaired:frontier", ans)
        t_good = TurnSpec(2, complexity=8, verifiable=True, new_tokens=1000, task_delta=0.1, expected_gain=0.0, draft_quality=4)
        _, cost_no_esc, _ = run_cascade(
            t_good, 20_000, True,
            DEFAULT_MODELS["mini"], DEFAULT_MODELS["judge"], DEFAULT_MODELS["frontier"],
            ToyWorkers(),
        )
        self.assertGreater(cost_esc, cost_no_esc)


class Step3SelectPlan(unittest.TestCase):
    def test_effort_tiers_pick_expected_plans(self):
        t = TurnSpec(1, complexity=6, verifiable=True, new_tokens=500, task_delta=0.0, expected_gain=0.0)
        p_std, fb1 = select_plan(t, "standard", EFFORT_TABLES, DEFAULT_MODELS, {})
        p_max, fb2 = select_plan(t, "max", EFFORT_TABLES, DEFAULT_MODELS, {})
        self.assertFalse(fb1)
        self.assertFalse(fb2)
        self.assertEqual(p_std, Plan("single", root="mini"))
        self.assertEqual(p_max.pattern, "cascade")

    def test_unhealthy_judge_triggers_fallback(self):
        t = TurnSpec(1, complexity=8, verifiable=True, new_tokens=500, task_delta=0.0, expected_gain=0.0)
        plan, fb = select_plan(t, "high", EFFORT_TABLES, DEFAULT_MODELS, {"judge": False})
        self.assertTrue(fb)
        self.assertEqual(plan.pattern, "single")
        self.assertNotEqual(plan.root, "judge")


class Step4SwitchHysteresis(unittest.TestCase):
    def test_keeps_warm_root_when_penalty_exceeds_gain(self):
        # Switching mid -> frontier on 100k warm history costs 100k*(10 - 0.15)/1M = $0.985
        self.assertFalse(should_switch_root(
            "mid", "frontier", history_tokens=100_000, cache_warm=True,
            task_delta=0.8, expected_gain=0.50, health={}, models=DEFAULT_MODELS,
        ))

    def test_switches_on_large_shift_and_high_gain_or_unhealthy(self):
        self.assertTrue(should_switch_root(
            "mid", "frontier", history_tokens=10_000, cache_warm=True,
            task_delta=0.6, expected_gain=0.50, health={}, models=DEFAULT_MODELS,
        ))
        self.assertTrue(should_switch_root(
            "mid", "frontier", history_tokens=100_000, cache_warm=True,
            task_delta=0.0, expected_gain=0.0, health={"mid": False}, models=DEFAULT_MODELS,
        ))


class Step5SimulateSession(unittest.TestCase):
    def test_session_preserves_cache_and_beats_always_frontier(self):
        turns = [
            TurnSpec(1, complexity=3, verifiable=True, new_tokens=2_000, task_delta=0.1, expected_gain=0.01, context_growth=10_000),
            TurnSpec(2, complexity=6, verifiable=True, new_tokens=2_000, task_delta=0.2, expected_gain=0.05, context_growth=15_000),
            TurnSpec(3, complexity=8, verifiable=False, new_tokens=2_000, task_delta=0.5, expected_gain=0.05, context_growth=15_000),
            TurnSpec(4, complexity=4, verifiable=True, new_tokens=2_000, task_delta=0.1, expected_gain=0.01, context_growth=15_000),
            TurnSpec(5, complexity=6, verifiable=True, new_tokens=2_000, task_delta=0.1, expected_gain=0.01, context_growth=15_000),
        ]
        answers, stats = simulate_session(turns, "max", EFFORT_TABLES, DEFAULT_MODELS, {}, ToyWorkers())
        self.assertEqual(len(answers), 5)
        self.assertEqual(stats.root_switches, 0)
        self.assertGreater(stats.cache_hit_rate, 0.80)
        self.assertGreaterEqual(stats.cascades, 2)

        # Compare against running frontier on every turn
        frontier_cost = sum(
            turn_cost(i * 15_000, t.new_tokens, 600, cache_warm=(i > 0), model=DEFAULT_MODELS["frontier"])
            for i, t in enumerate(turns)
        )
        self.assertLess(stats.total_cost, frontier_cost * 0.5)
