"""Small-TCB formal verifier for a Rust-like MIR subset."""
from __future__ import annotations

from ir import (
    U64_MAX, Assert, Assign, AxiomHint, BinOp, CaseSplit, Const,
    ContractViolationError, Expr, FnSpec, If, Obligation, PanicError, Receipt,
    StrictDiv, UnaryOp, UncheckedDivExact, UndefinedBehaviorError, Var,
    negate_expr,
)

RESERVED_PREFIXES = ("trusted.", "kernel.")


def _check_u64(val: int | bool) -> int | bool:
    if isinstance(val, int) and not isinstance(val, bool):
        if val < 0 or val > U64_MAX:
            raise UndefinedBehaviorError(f"usize out of range: {val}")
    return val


def eval_expr(expr: Expr, env: dict[str, int | bool]) -> int | bool:
    """Evaluate an expression under concrete variable bindings."""
    # TODO (Step 1): evaluate Const, Var, UnaryOp ('not', '-'), and BinOp
    # (+, -, *, //, %, ==, !=, >, >=, <, <=); raise UndefinedBehaviorError on div/mod by 0.
    raise NotImplementedError


def eval_fn(fn_spec: FnSpec, inputs: dict[str, int]) -> dict[str, int | bool]:
    """Execute fn_spec on concrete inputs under Rust-like abstract machine rules."""
    # TODO (Step 1): bind params (checking 0..U64_MAX), execute Assign, StrictDiv,
    # UncheckedDivExact, If, and Assert statements, and return the final env.
    raise NotImplementedError


def subst_expr(expr: Expr, env: dict[str, Expr]) -> Expr:
    """Substitute variable names using symbolic environment env."""
    # TODO (Step 2): recursively replace Var(name) with env.get(name, Var(name)).
    raise NotImplementedError


def collect_obligations(fn_spec: FnSpec) -> list[Obligation]:
    """Lower MIR statements across all paths into explicit proof obligations."""
    # TODO (Step 2): walk fn_spec.body symbolically, emitting ub_nonzero/ub_exact for
    # UncheckedDivExact, adding rhs != 0 after StrictDiv, forking If branches,
    # emitting Assert obligations, and emitting ensures_<i> at path exits.
    raise NotImplementedError


def audit_hints(hints: tuple[object, ...] | list[object], allowed_axioms: tuple[Expr, ...] = ()) -> tuple[list[object], list[str]]:
    """Fail-closed boundary auditor: reject reserved-namespace or undeclared axioms."""
    # TODO (Step 3): validate CaseSplit/AxiomHint objects against RESERVED_PREFIXES,
    # '__tcb_' identifiers, and allowed_axioms; return (accepted, rejected_reasons).
    raise NotImplementedError


def check_obligation(assumptions: tuple[Expr, ...], goal: Expr, case_splits: tuple[CaseSplit, ...] = ()) -> bool:
    """Small TCB kernel checker with sound CaseSplit branching."""
    # TODO (Step 4): derive interval bounds, non-zero facts, and divisibility facts from
    # assumptions to decide goal, soundly trying CaseSplit(cond) if needed.
    raise NotImplementedError


def verify_fn(fn_spec: FnSpec, hints: tuple[object, ...] | list[object] = ()) -> Receipt:
    """Verify fn_spec inside the TCB using only audited hints."""
    # TODO (Step 5): audit hints, collect obligations, verify each obligation with
    # accepted CaseSplits and AxiomHints, and return a Receipt.
    raise NotImplementedError
