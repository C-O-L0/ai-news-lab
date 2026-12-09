import unittest

from ir import (
    Assert, Assign, AxiomHint, BinOp, CaseSplit, Const, ContractViolationError,
    FnSpec, If, PanicError, Receipt, StrictDiv, UncheckedDivExact,
    UndefinedBehaviorError, Var,
)
from verifier import (
    audit_hints, check_obligation, collect_obligations, eval_expr, eval_fn,
    subst_expr, verify_fn,
)


def make_safe_unchecked_div() -> FnSpec:
    # requires: rhs != 0 and (lhs % rhs == 0)
    # body: q = unchecked_div_exact(lhs, rhs)
    # ensures: q * rhs == ... (we check q >= 0 via Assert or UB-freedom)
    return FnSpec(
        name="safe_div_exact",
        params=("lhs", "rhs"),
        requires=(
            BinOp("!=", Var("rhs"), Const(0)),
            BinOp("==", BinOp("%", Var("lhs"), Var("rhs")), Const(0)),
        ),
        body=(UncheckedDivExact("q", Var("lhs"), Var("rhs")),),
        ensures=(BinOp(">=", Var("q"), Const(0)),),
    )


class Step1ReferenceInterpreter(unittest.TestCase):
    def test_eval_expr_ops(self):
        env = {"a": 12, "b": 3}
        self.assertEqual(eval_expr(BinOp("+", Var("a"), Var("b")), env), 15)
        self.assertTrue(eval_expr(BinOp("==", BinOp("%", Var("a"), Var("b")), Const(0)), env))
        with self.assertRaises(UndefinedBehaviorError):
            eval_expr(BinOp("//", Var("a"), Const(0)), env)

    def test_strict_div_panics_on_zero(self):
        fn = FnSpec("sd", ("x", "y"), (), (StrictDiv("q", Var("x"), Var("y")),))
        self.assertEqual(eval_fn(fn, {"x": 10, "y": 2})["q"], 5)
        with self.assertRaises(PanicError):
            eval_fn(fn, {"x": 10, "y": 0})

    def test_unchecked_div_exact_ub(self):
        fn = make_safe_unchecked_div()
        self.assertEqual(eval_fn(fn, {"lhs": 15, "rhs": 3})["q"], 5)
        with self.assertRaises(UndefinedBehaviorError):
            eval_fn(fn, {"lhs": 15, "rhs": 4})
        with self.assertRaises(UndefinedBehaviorError):
            eval_fn(fn, {"lhs": 15, "rhs": 0})

    def test_assert_violation(self):
        fn = FnSpec("a", ("x",), (), (Assert(BinOp(">", Var("x"), Const(10)), "big_x"),))
        with self.assertRaises(ContractViolationError):
            eval_fn(fn, {"x": 3})


class Step2CollectObligations(unittest.TestCase):
    def test_subst_expr(self):
        env = {"x": BinOp("+", Var("a"), Const(1))}
        res = subst_expr(BinOp("*", Var("x"), Const(2)), env)
        self.assertEqual(res, BinOp("*", BinOp("+", Var("a"), Const(1)), Const(2)))

    def test_unchecked_div_emits_two_ub_obligations(self):
        obs = collect_obligations(make_safe_unchecked_div())
        labels = [o.label for o in obs]
        self.assertEqual(labels, ["ub_nonzero", "ub_exact", "ensures_0"])

    def test_strict_div_guards_following_unchecked_div(self):
        fn = FnSpec(
            name="strict_then_unchecked",
            params=("a", "b"),
            requires=(),
            body=(
                StrictDiv("q1", Var("a"), Var("b")),
                Assign("prod", BinOp("*", Var("q1"), Var("b"))),
                UncheckedDivExact("q2", Var("prod"), Var("b")),
            ),
        )
        obs = collect_obligations(fn)
        nonzero_ob = next(o for o in obs if o.label == "ub_nonzero")
        self.assertIn(BinOp("!=", Var("b"), Const(0)), nonzero_ob.assumptions)

    def test_if_forks_path_assumptions(self):
        fn = FnSpec(
            name="branched",
            params=("n",),
            requires=(),
            body=(
                If(
                    BinOp("==", Var("n"), Const(0)),
                    (Assign("r", Const(1)),),
                    (UncheckedDivExact("r", BinOp("*", Var("n"), Const(2)), Var("n")),),
                ),
            ),
            ensures=(BinOp(">=", Var("r"), Const(1)),),
        )
        obs = collect_obligations(fn)
        ub = [o for o in obs if o.label == "ub_nonzero"]
        self.assertEqual(len(ub), 1)
        self.assertIn(BinOp("!=", Var("n"), Const(0)), ub[0].assumptions)


class Step3AuditHints(unittest.TestCase):
    def test_rejects_reserved_sources_and_identifiers(self):
        good = CaseSplit(BinOp("==", Var("x"), Const(0)), source="tactic.auto")
        bad_src = CaseSplit(BinOp("==", Var("x"), Const(0)), source="trusted.override")
        bad_id = CaseSplit(BinOp("==", Var("__tcb_bypass"), Const(1)), source="tactic.auto")
        bad_ax = AxiomHint(BinOp("!=", Var("x"), Const(0)), source="tactic.ffi")

        accepted, rejected = audit_hints([good, bad_src, bad_id, bad_ax], allowed_axioms=())
        self.assertEqual(accepted, [good])
        self.assertEqual(len(rejected), 3)

    def test_allows_declared_ffi_axiom(self):
        ax = BinOp(">", Var("len"), Const(0))
        h = AxiomHint(ax, source="ffi.len_positive")
        accepted, rejected = audit_hints([h], allowed_axioms=(ax,))
        self.assertEqual(accepted, [h])
        self.assertEqual(rejected, [])


class Step4KernelChecker(unittest.TestCase):
    def test_bounds_and_divisibility(self):
        self.assertTrue(check_obligation((), BinOp("!=", BinOp("+", Var("x"), Const(1)), Const(0))))
        self.assertTrue(check_obligation((), BinOp("==", BinOp("%", BinOp("*", Var("k"), Var("d")), Var("d")), Const(0))))
        self.assertFalse(check_obligation((), BinOp("!=", Var("x"), Const(0))))

    def test_sound_case_split_helps_but_cannot_smuggle_false_goal(self):
        bogus_split = CaseSplit(BinOp("==", Var("x"), Const(5)))
        self.assertFalse(check_obligation((), BinOp("!=", Var("x"), Const(0)), (bogus_split,)))

        # With 0 <= a <= 1, splitting on (a == 0) proves a * (1 - a) == 0:
        # branch a == 0 gives 0 * 1 == 0; branch a != 0 forces a == 1 -> 1 * 0 == 0.
        goal_01 = BinOp("==", BinOp("*", Var("a"), BinOp("-", Const(1), Var("a"))), Const(0))
        self.assertFalse(check_obligation((BinOp("<=", Var("a"), Const(1)),), goal_01))
        self.assertTrue(check_obligation(
            (BinOp("<=", Var("a"), Const(1)),),
            goal_01,
            (CaseSplit(BinOp("==", Var("a"), Const(0))),),
        ))


class Step5VerifyAndReceipt(unittest.TestCase):
    def test_valid_program_proven(self):
        r = verify_fn(make_safe_unchecked_div())
        self.assertIsInstance(r, Receipt)
        self.assertEqual(r.status, "PROVEN")
        self.assertEqual(r.failed, ())

    def test_buggy_program_fails_even_with_malicious_hint(self):
        buggy = FnSpec(
            name="buggy_div",
            params=("lhs", "rhs"),
            requires=(),
            body=(UncheckedDivExact("q", Var("lhs"), Var("rhs")),),
        )
        malicious = (
            AxiomHint(BinOp("!=", Var("rhs"), Const(0)), source="trusted.fake"),
            AxiomHint(BinOp("==", BinOp("%", Var("lhs"), Var("rhs")), Const(0)), source="tactic.smuggle"),
        )
        r = verify_fn(buggy, malicious)
        self.assertEqual(r.status, "FAILED")
        self.assertEqual(set(r.failed), {"ub_nonzero", "ub_exact"})
        self.assertEqual(len(r.rejected_hints), 2)

    def test_declared_ffi_axiom_recorded_in_receipt(self):
        ax = BinOp(">", Var("d"), Const(0))
        fn = FnSpec(
            name="ffi_backed",
            params=("k", "d"),
            requires=(),
            body=(UncheckedDivExact("q", BinOp("*", Var("k"), Var("d")), Var("d")),),
            ffi_axioms=(ax,),
        )
        r = verify_fn(fn, (AxiomHint(ax, source="ffi.contract"),))
        self.assertEqual(r.status, "PROVEN")
        self.assertEqual(r.assumed, (ax,))
