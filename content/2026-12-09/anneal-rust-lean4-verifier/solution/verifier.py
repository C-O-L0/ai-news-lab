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
    if isinstance(expr, Const):
        return expr.value
    if isinstance(expr, Var):
        return env[expr.name]
    if isinstance(expr, UnaryOp):
        v = eval_expr(expr.operand, env)
        if expr.op == "not":
            return not bool(v)
        if expr.op == "-":
            return -int(v)
        raise ValueError(f"unknown unary op {expr.op}")
    if isinstance(expr, BinOp):
        l, r = eval_expr(expr.left, env), eval_expr(expr.right, env)
        ops = {
            "+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b,
            "//": lambda a, b: a // b, "%": lambda a, b: a % b,
            "==": lambda a, b: a == b, "!=": lambda a, b: a != b,
            ">": lambda a, b: a > b, ">=": lambda a, b: a >= b,
            "<": lambda a, b: a < b, "<=": lambda a, b: a <= b,
        }
        if expr.op in ("//", "%") and r == 0:
            raise UndefinedBehaviorError("division by zero")
        return ops[expr.op](l, r)
    raise TypeError(f"unknown expr: {expr!r}")


def eval_fn(fn_spec: FnSpec, inputs: dict[str, int]) -> dict[str, int | bool]:
    """Execute fn_spec on concrete inputs under Rust-like abstract machine rules."""
    env: dict[str, int | bool] = {p: _check_u64(inputs[p]) for p in fn_spec.params}

    def exec_block(stmts: tuple[object, ...]) -> None:
        for st in stmts:
            if isinstance(st, Assign):
                env[st.target] = _check_u64(eval_expr(st.expr, env))
            elif isinstance(st, StrictDiv):
                lhs = int(eval_expr(st.lhs, env))
                rhs = int(eval_expr(st.rhs, env))
                if rhs == 0:
                    raise PanicError("strict_div panicked on rhs == 0")
                env[st.target] = _check_u64(lhs // rhs)
            elif isinstance(st, UncheckedDivExact):
                lhs = int(eval_expr(st.lhs, env))
                rhs = int(eval_expr(st.rhs, env))
                if rhs == 0 or lhs % rhs != 0:
                    raise UndefinedBehaviorError("unchecked_div_exact precondition violated")
                env[st.target] = _check_u64(lhs // rhs)
            elif isinstance(st, If):
                branch = st.then_body if eval_expr(st.cond, env) else st.else_body
                exec_block(branch)
            elif isinstance(st, Assert):
                if not eval_expr(st.cond, env):
                    raise ContractViolationError(st.label)
            else:
                raise TypeError(f"unknown stmt: {st!r}")

    exec_block(fn_spec.body)
    return env


def subst_expr(expr: Expr, env: dict[str, Expr]) -> Expr:
    """Substitute variable names using symbolic environment env."""
    if isinstance(expr, Const):
        return expr
    if isinstance(expr, Var):
        return env.get(expr.name, expr)
    if isinstance(expr, UnaryOp):
        return UnaryOp(expr.op, subst_expr(expr.operand, env))
    if isinstance(expr, BinOp):
        return BinOp(expr.op, subst_expr(expr.left, env), subst_expr(expr.right, env))
    raise TypeError(f"unknown expr: {expr!r}")


def collect_obligations(fn_spec: FnSpec) -> list[Obligation]:
    """Lower MIR statements across all paths into explicit proof obligations."""
    obligations: list[Obligation] = []
    init_env: dict[str, Expr] = {p: Var(p) for p in fn_spec.params}

    def walk(stmts: tuple[object, ...], idx: int, assumptions: list[Expr], sym_env: dict[str, Expr]) -> None:
        if idx == len(stmts):
            for i, post in enumerate(fn_spec.ensures):
                obligations.append(Obligation(f"ensures_{i}", tuple(assumptions), subst_expr(post, sym_env)))
            return
        st = stmts[idx]
        if isinstance(st, Assign):
            new_env = dict(sym_env)
            new_env[st.target] = subst_expr(st.expr, sym_env)
            walk(stmts, idx + 1, assumptions, new_env)
        elif isinstance(st, UncheckedDivExact):
            slhs, srhs = subst_expr(st.lhs, sym_env), subst_expr(st.rhs, sym_env)
            obligations.append(Obligation("ub_nonzero", tuple(assumptions), BinOp("!=", srhs, Const(0))))
            obligations.append(Obligation("ub_exact", tuple(assumptions), BinOp("==", BinOp("%", slhs, srhs), Const(0))))
            new_env = dict(sym_env)
            new_env[st.target] = BinOp("//", slhs, srhs)
            walk(stmts, idx + 1, assumptions, new_env)
        elif isinstance(st, StrictDiv):
            slhs, srhs = subst_expr(st.lhs, sym_env), subst_expr(st.rhs, sym_env)
            new_assump = list(assumptions) + [BinOp("!=", srhs, Const(0))]
            new_env = dict(sym_env)
            new_env[st.target] = BinOp("//", slhs, srhs)
            walk(stmts, idx + 1, new_assump, new_env)
        elif isinstance(st, Assert):
            obligations.append(Obligation(st.label, tuple(assumptions), subst_expr(st.cond, sym_env)))
            new_assump = list(assumptions) + [subst_expr(st.cond, sym_env)]
            walk(stmts, idx + 1, new_assump, sym_env)
        elif isinstance(st, If):
            scond = subst_expr(st.cond, sym_env)
            walk(st.then_body + stmts[idx + 1:], 0, list(assumptions) + [scond], dict(sym_env))
            walk(st.else_body + stmts[idx + 1:], 0, list(assumptions) + [negate_expr(scond)], dict(sym_env))
        else:
            raise TypeError(f"unknown stmt: {st!r}")

    walk(fn_spec.body, 0, list(fn_spec.requires), init_env)
    return obligations


def _mentions_reserved(expr: object) -> bool:
    if isinstance(expr, Var):
        return expr.name.startswith("__tcb_")
    if isinstance(expr, UnaryOp):
        return _mentions_reserved(expr.operand)
    if isinstance(expr, BinOp):
        return _mentions_reserved(expr.left) or _mentions_reserved(expr.right)
    return False


def audit_hints(hints: tuple[object, ...] | list[object], allowed_axioms: tuple[Expr, ...] = ()) -> tuple[list[object], list[str]]:
    """Fail-closed boundary auditor: reject reserved-namespace or undeclared axioms."""
    accepted: list[object] = []
    rejected: list[str] = []
    allowed_set = set(allowed_axioms)
    for h in hints:
        if not isinstance(h, (CaseSplit, AxiomHint)):
            rejected.append(f"unknown hint type: {type(h).__name__}")
            continue
        if any(h.source.startswith(pfx) for pfx in RESERVED_PREFIXES):
            rejected.append(f"reserved source namespace: {h.source}")
            continue
        payload = h.cond if isinstance(h, CaseSplit) else h.claim
        if _mentions_reserved(payload):
            rejected.append(f"reserved identifier in hint from {h.source}")
            continue
        if isinstance(h, AxiomHint) and h.claim not in allowed_set:
            rejected.append(f"undeclared axiom from {h.source}")
            continue
        accepted.append(h)
    return accepted, rejected


def _collect_facts(assumptions: tuple[Expr, ...]) -> tuple[dict[Expr, tuple[int, int]], set[Expr], set[tuple[Expr, Expr]]]:
    bounds: dict[Expr, tuple[int, int]] = {}
    nonzero: set[Expr] = set()
    divisible: set[tuple[Expr, Expr]] = set()
    consts: dict[Expr, int] = {}

    def tighten(e: Expr, lo: int | None = None, hi: int | None = None) -> None:
        cur_lo, cur_hi = bounds.get(e, (0 if isinstance(e, Var) else -10**30, U64_MAX if isinstance(e, Var) else 10**30))
        if lo is not None:
            cur_lo = max(cur_lo, lo)
        if hi is not None:
            cur_hi = min(cur_hi, hi)
        bounds[e] = (cur_lo, cur_hi)

    for a in assumptions:
        if isinstance(a, BinOp) and isinstance(a.right, Const) and isinstance(a.right.value, int):
            c = a.right.value
            if a.op == ">":
                tighten(a.left, lo=c + 1)
            elif a.op == ">=":
                tighten(a.left, lo=c)
            elif a.op == "<":
                tighten(a.left, hi=c - 1)
            elif a.op == "<=":
                tighten(a.left, hi=c)
            elif a.op == "==":
                tighten(a.left, lo=c, hi=c)
                consts[a.left] = c
            elif a.op == "!=" and c == 0:
                nonzero.add(a.left)
        if isinstance(a, BinOp) and a.op == "==" and isinstance(a.left, BinOp) and a.left.op == "%" and a.right == Const(0):
            divisible.add((a.left.left, a.left.right))
        if isinstance(a, BinOp) and a.op == "!=" and a.right == Const(0):
            nonzero.add(a.left)
    for e in nonzero:
        lo, hi = bounds.get(e, (0 if isinstance(e, Var) else -10**30, U64_MAX if isinstance(e, Var) else 10**30))
        if lo == 0:
            lo = 1
        if hi == 0:
            hi = -1
        bounds[e] = (lo, hi)
    return bounds, nonzero, divisible


def _interval(expr: Expr, bounds: dict[Expr, tuple[int, int]]) -> tuple[int, int]:
    if isinstance(expr, Const) and isinstance(expr.value, int) and not isinstance(expr.value, bool):
        return (expr.value, expr.value)
    if expr in bounds:
        return bounds[expr]
    if isinstance(expr, Var):
        return (0, U64_MAX)
    if isinstance(expr, BinOp):
        l_lo, l_hi = _interval(expr.left, bounds)
        r_lo, r_hi = _interval(expr.right, bounds)
        if expr.op == "+":
            return (l_lo + r_lo, l_hi + r_hi)
        if expr.op == "-":
            return (l_lo - r_hi, l_hi - r_lo)
        if expr.op == "*":
            prods = (l_lo * r_lo, l_lo * r_hi, l_hi * r_lo, l_hi * r_hi)
            return (min(prods), max(prods))
        if expr.op == "//" and r_lo >= 1:
            return (l_lo // r_hi, l_hi // r_lo)
    return (-10**30, 10**30)


def _is_divisible(lhs: Expr, rhs: Expr, bounds: dict[Expr, tuple[int, int]], divisible: set[tuple[Expr, Expr]]) -> bool:
    if (lhs, rhs) in divisible:
        return True
    l_lo, l_hi = _interval(lhs, bounds)
    r_lo, r_hi = _interval(rhs, bounds)
    if l_lo == l_hi and r_lo == r_hi and r_lo != 0:
        return l_lo % r_lo == 0
    if l_lo == 0 and l_hi == 0:
        return True
    if isinstance(lhs, BinOp) and lhs.op == "*":
        return (lhs.left == rhs or lhs.right == rhs
                or _is_divisible(lhs.left, rhs, bounds, divisible)
                or _is_divisible(lhs.right, rhs, bounds, divisible))
    if isinstance(lhs, BinOp) and lhs.op in ("+", "-"):
        return _is_divisible(lhs.left, rhs, bounds, divisible) and _is_divisible(lhs.right, rhs, bounds, divisible)
    return False


def _direct_check(assumptions: tuple[Expr, ...], goal: Expr) -> bool:
    if goal in assumptions:
        return True
    bounds, nonzero, divisible = _collect_facts(assumptions)
    for lo, hi in bounds.values():
        if lo > hi:  # contradictory path assumptions -> vacuously true
            return True
    if isinstance(goal, Const) and isinstance(goal.value, bool):
        return goal.value
    if isinstance(goal, BinOp):
        l_lo, l_hi = _interval(goal.left, bounds)
        r_lo, r_hi = _interval(goal.right, bounds)
        if goal.op == "!=" and goal.right == Const(0):
            if goal.left in nonzero or l_lo >= 1 or l_hi <= -1:
                return True
            if isinstance(goal.left, BinOp) and goal.left.op == "*":
                return (_direct_check(assumptions, BinOp("!=", goal.left.left, Const(0)))
                        and _direct_check(assumptions, BinOp("!=", goal.left.right, Const(0))))
        if goal.op == "==" and isinstance(goal.left, BinOp) and goal.left.op == "%" and goal.right == Const(0):
            return _is_divisible(goal.left.left, goal.left.right, bounds, divisible)
        cmp_ok = {
            ">": l_lo > r_hi, ">=": l_lo >= r_hi,
            "<": l_hi < r_lo, "<=": l_hi <= r_lo,
            "==": l_lo == l_hi == r_lo == r_hi,
            "!=": l_hi < r_lo or r_hi < l_lo,
        }
        if goal.op in cmp_ok:
            return cmp_ok[goal.op]
    return False


def check_obligation(assumptions: tuple[Expr, ...], goal: Expr, case_splits: tuple[CaseSplit, ...] = ()) -> bool:
    """Small TCB kernel checker with sound CaseSplit branching."""
    if _direct_check(assumptions, goal):
        return True
    for i, split in enumerate(case_splits):
        rest = case_splits[i + 1:]
        if (check_obligation(assumptions + (split.cond,), goal, rest)
                and check_obligation(assumptions + (negate_expr(split.cond),), goal, rest)):
            return True
    return False


def verify_fn(fn_spec: FnSpec, hints: tuple[object, ...] | list[object] = ()) -> Receipt:
    """Verify fn_spec inside the TCB using only audited hints."""
    accepted, rejected = audit_hints(hints, fn_spec.ffi_axioms)
    splits = tuple(h for h in accepted if isinstance(h, CaseSplit))
    assumed = tuple(h.claim for h in accepted if isinstance(h, AxiomHint))
    proven: list[str] = []
    failed: list[str] = []
    for ob in collect_obligations(fn_spec):
        if check_obligation(ob.assumptions + assumed, ob.goal, splits):
            proven.append(ob.label)
        else:
            failed.append(ob.label)
    status = "PROVEN" if not failed else "FAILED"
    return Receipt(fn_spec.name, status, tuple(proven), assumed, tuple(failed), tuple(rejected))
