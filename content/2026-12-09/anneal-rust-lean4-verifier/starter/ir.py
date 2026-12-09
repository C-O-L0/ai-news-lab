"""Tiny Rust-like MIR AST, contracts, and sample programs."""
from __future__ import annotations

from dataclasses import dataclass

U64_MAX = (1 << 64) - 1


class UndefinedBehaviorError(Exception):
    """Raised by the reference interpreter on undefined behavior."""


class PanicError(Exception):
    """Raised by safe operations such as strict_div(x, 0)."""


class ContractViolationError(Exception):
    """Raised when an explicit Assert fails at runtime."""


# --- Expressions ------------------------------------------------------------

@dataclass(frozen=True)
class Const:
    value: int | bool


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class BinOp:
    op: str
    left: object
    right: object


@dataclass(frozen=True)
class UnaryOp:
    op: str
    operand: object


Expr = Const | Var | BinOp | UnaryOp


def negate_expr(expr: Expr) -> Expr:
    """Return a clean logical negation of a boolean expression."""
    flip = {"==": "!=", "!=": "==", "<": ">=", ">=": "<", "<=": ">", ">": "<="}
    if isinstance(expr, BinOp) and expr.op in flip:
        return BinOp(flip[expr.op], expr.left, expr.right)
    if isinstance(expr, UnaryOp) and expr.op == "not":
        return expr.operand
    if isinstance(expr, Const) and isinstance(expr.value, bool):
        return Const(not expr.value)
    return UnaryOp("not", expr)


# --- Statements -------------------------------------------------------------

@dataclass(frozen=True)
class Assign:
    target: str
    expr: Expr


@dataclass(frozen=True)
class StrictDiv:
    target: str
    lhs: Expr
    rhs: Expr


@dataclass(frozen=True)
class UncheckedDivExact:
    target: str
    lhs: Expr
    rhs: Expr


@dataclass(frozen=True)
class If:
    cond: Expr
    then_body: tuple[object, ...]
    else_body: tuple[object, ...] = ()


@dataclass(frozen=True)
class Assert:
    cond: Expr
    label: str


Stmt = Assign | StrictDiv | UncheckedDivExact | If | Assert


# --- Function spec, hints, obligations, receipt -----------------------------

@dataclass(frozen=True)
class FnSpec:
    name: str
    params: tuple[str, ...]
    requires: tuple[Expr, ...]
    body: tuple[Stmt, ...]
    ensures: tuple[Expr, ...] = ()
    ffi_axioms: tuple[Expr, ...] = ()


@dataclass(frozen=True)
class CaseSplit:
    cond: Expr
    source: str = "tactic.split"


@dataclass(frozen=True)
class AxiomHint:
    claim: Expr
    source: str = "tactic.axiom"


@dataclass(frozen=True)
class Obligation:
    label: str
    assumptions: tuple[Expr, ...]
    goal: Expr


@dataclass(frozen=True)
class Receipt:
    fn_name: str
    status: str
    proven: tuple[str, ...]
    assumed: tuple[Expr, ...]
    failed: tuple[str, ...]
    rejected_hints: tuple[str, ...]
