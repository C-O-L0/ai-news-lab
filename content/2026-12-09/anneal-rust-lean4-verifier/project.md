# Build a small-TCB contract verifier for a Rust-like MIR

## Goal

You will build a miniature formal verifier inspired by Google's Anneal. Using a tiny Rust-like intermediate representation with `strict_div` and `unchecked_div_exact`, you will extract undefined-behavior and contract proof obligations, enforce a fail-closed boundary check on untrusted proof hints, and check every obligation inside a small Trusted Computing Base (TCB) kernel that emits an auditable receipt.

Work in `verifier.py` (the IR nodes and sample programs in `ir.py` are already provided). Check your work with:

```
python3 -m unittest discover tests -v
```

## Steps

### Step 1: Implement the reference interpreter
Implement `eval_expr(expr, env)` and `eval_fn(fn_spec, inputs)` in `verifier.py`. This acts as our reference abstract machine (like Miri in Anneal):
- Evaluate `Const`, `Var`, `BinOp` (`+`, `-`, `*`, `//`, `%`, `==`, `!=`, `>`, `>=`, `<`, `<=`), and `UnaryOp` (`not`, `-`).
- In `eval_fn`, bind `fn_spec.params` to `inputs` (checking every integer stays within `0 <= v <= U64_MAX`, raising `UndefinedBehaviorError` on overflow/underflow).
- On `StrictDiv(target, lhs, rhs)`: if `rhs == 0`, raise `PanicError` (safe Rust panics rather than causing UB). Otherwise store `lhs // rhs`.
- On `UncheckedDivExact(target, lhs, rhs)`: if `rhs == 0` or `lhs % rhs != 0`, raise `UndefinedBehaviorError`. Otherwise store `lhs // rhs`.
- On `Assert(cond, label)`: raise `ContractViolationError` if `cond` evaluates to false.

> Hint: For `If(cond, then_body, else_body)`, write a recursive helper `exec_block(stmts, env)` so nested blocks share one code path.

### Step 2: Lower MIR statements into proof obligations
Implement `subst_expr(expr, env)` and `collect_obligations(fn_spec)`. Walk every execution path of `fn_spec.body` keeping `(path_assumptions, sym_env)` where `sym_env` maps each variable to a symbolic expression over the function's input parameters:
- Initialize `sym_env` with `{p: Var(p) for p in fn_spec.params}` and `path_assumptions` with `list(fn_spec.requires)`.
- On `Assign(target, expr)`: update `sym_env[target] = subst_expr(expr, sym_env)`.
- On `UncheckedDivExact(target, lhs, rhs)`: emit two `Obligation` objects—one `ub_nonzero` with goal `BinOp("!=", slhs_or_rhs, Const(0))` (specifically `srhs != 0`), and one `ub_exact` with goal `BinOp("==", BinOp("%", slhs, srhs), Const(0))`—then bind `sym_env[target] = BinOp("//", slhs, srhs)`.
- On `StrictDiv(target, lhs, rhs)`: no UB obligation is emitted; instead append `BinOp("!=", srhs, Const(0))` to `path_assumptions` (the non-panic continuation) and bind `sym_env[target]`.
- On `If(cond, then_body, else_body)`: fork `(list(assumptions), dict(sym_env))` into both branches, adding `scond` to the `then` branch and `negate_expr(scond)` to the `else` branch.
- On `Assert(cond, label)`: emit an `Obligation(label, tuple(assumptions), subst_expr(cond, sym_env))`.
- At the end of each path, emit one `Obligation(f"ensures_{i}", tuple(assumptions), subst_expr(post, sym_env))` for each postcondition in `fn_spec.ensures`.

> Hint: Copy `assumptions` and `sym_env` when forking an `If` so one branch never leaks into the other.

### Step 3: Enforce boundary auditing on untrusted hints
Implement `audit_hints(hints, allowed_axioms)`. Anneal isolates untrusted Lean proof scripts so they cannot override kernel rules or sneak in unverified axioms:
- Each hint is either `CaseSplit(cond, source)` or `AxiomHint(claim, source)`.
- Reject any hint whose `source` starts with a reserved TCB prefix (`"trusted."` or `"kernel."`), or whose `cond`/`claim` references a reserved identifier starting with `"__tcb_"`.
- Reject any `AxiomHint` unless its `claim` is explicitly present in `allowed_axioms` (e.g., declared FFI assumptions).
- Return `(accepted_hints, rejected_reasons)` where every accepted `CaseSplit` is safe to pass to the kernel and every accepted `AxiomHint` is recorded as an explicit assumption.

> Hint: Keep the check default-deny: handle known hint types explicitly and reject anything else.

### Step 4: Build the small TCB kernel checker
Implement `check_obligation(assumptions, goal, case_splits=())`. Derive conservative bounds and algebraic facts from `assumptions` (starting every parameter with `[0, U64_MAX]`):
- Extract lower/upper bounds (`x > c`, `x >= c`, `x < c`, `x <= c`, `x == c`), non-zero facts (`x != 0`), and exact divisibility facts (`(a * b) % c == 0` when `a == c`, `b == c`, or `a % c == 0` / `b % c == 0`, plus concrete constants).
- Evaluate interval bounds `[lo, hi]` for compound `+`, `-`, `*` expressions so expressions like `x + 1` on `usize` automatically satisfy `lo >= 1` (and therefore `!= 0`).
- Support `CaseSplit(cond)` hints soundly: if `goal` does not already hold directly, try splitting on each unused `CaseSplit`—returning `True` only if **both** `assumptions + (cond,)` and `assumptions + (negate_expr(cond),)` prove `goal`. That way an adversarial or buggy `CaseSplit` can never make a false theorem pass!

> Hint: Remember to check `lo >= 1 or hi <= -1` (or `!= 0` in the non-zero set) when deciding `expr != 0`.

### Step 5: Verify programs and issue auditable receipts
Implement `verify_fn(fn_spec, hints=())`. Run `audit_hints(hints, fn_spec.ffi_axioms)` and `collect_obligations(fn_spec)`. Add any accepted `AxiomHint` claims to the effective assumptions, run `check_obligation` on every obligation (using accepted `CaseSplit`s), and return a `Receipt`:
- `status`: `"PROVEN"` if `failed` is empty, `"FAILED"` otherwise.
- `proven`: tuple of labels for obligations that passed.
- `assumed`: tuple of `AxiomHint` claims actually accepted from `fn_spec.ffi_axioms`.
- `failed`: tuple of labels for obligations that did not pass.
- `rejected_hints`: tuple of rejection reason strings from `audit_hints`.

> Hint: Even if `rejected_hints` is non-empty, keep verifying using only the `accepted` hints—an adversarial hint should never break a genuinely provable function or bless a buggy one.

## Stretch goals
- Extend `check_obligation` with simple linear congruence propagation (`(a + b) % k == 0` when `a % k == 0` and `b % k == 0`).
- Add a random differential tester that generates random `FnSpec` programs and compares `eval_fn` against `verify_fn` (any `PROVEN` program must never raise `UndefinedBehaviorError` or `ContractViolationError` on valid `requires` inputs).
- Support a bounded `While` loop with an explicit user-supplied `invariant` annotation.
