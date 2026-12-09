# Anneal: Google’s Lean 4 formal verifier for unsafe Rust

Safe Rust gives developers an unusually strong compile-time guarantee: if a program passes the borrow checker and type system, it is free of memory-safety undefined behavior. That promise stops at the boundary of `unsafe` blocks and says nothing about higher-level behavioral invariants. Google has now open-sourced **Anneal**, an alpha-stage formal verifier for Rust built on the **Lean 4** proof assistant that aims to check both `unsafe` code and developer-written specifications inside a small, auditable Trusted Computing Base.

## What happened

Anneal surfaced on Hacker News via its [GitHub repository](https://github.com/google/anneal), where one of its developers noted the release arrived slightly ahead of their planned announcement. The repository ships a `cargo anneal` CLI, documentation detailing its threat model and assurance architecture, and bundled agent skills (`cargo anneal skill`) for writing specs and auditing proof boundaries.

The project targets two gaps in Rust's type system. First, `unsafe` functions expose preconditions that types cannot express. The README contrasts safe `usize::strict_div`—which panics if `rhs == 0`—against `usize::unchecked_div_exact`, which triggers undefined behavior whenever `rhs == 0` or `self % rhs != 0`. Any pair of `usize` values type-checks, yet only a subset is legal. Second, even safe Rust cannot verify functional contracts such as "this parser preserves message length" or "this allocator never returns overlapping regions."

Anneal asks for three artifacts: the Rust program, a specification of its intended behavior, and a proof that the program meets that specification. When run, it emits a human-readable receipt categorizing what was proven, what was assumed (such as FFI or inline assembly outside the Rust Abstract Machine), and what failed.

## How it works

Formal verifiers often fail in practice for a mundane reason: if the verifier itself is huge and complex, bugs in the verifier can silently bless broken code. Anneal's central design choice is to separate **proof discovery** from **proof checking** and lock all soundness-critical logic inside a compact Trusted Computing Base (`trusted/`):

1. **Compiler-to-MIR capture.** Anneal lowers `rustc`'s Mid-level Intermediate Representation (MIR) alongside the exact compilation flags, target layout, and crate scope so the verifier reasons about what the compiler actually compiles.
2. **Mechanized Rust MIR semantics.** MIR constructs are mapped onto formal Lean 4 data types and operational rules.
3. **Boundary and specification auditing.** Proof search in Lean uses untrusted tactics, libraries, and macros. Before Lean elaborates anything, Anneal runs default-deny syntactic pre-flight checks and OS sandboxing so an adversarial or buggy proof script cannot exploit Lean macros, namespaces, or compiler overrides to smuggle a false theorem past the kernel.
4. **Orchestration and receipt integrity.** Inputs, compiler settings, specs, and Lean kernel results are bound together into an auditable receipt, bounding human review to the stated specs and the TCB audit log.

To avoid circular "we tested our own model against our own tests" validation, the Anneal team grounds its MIR semantics against external authorities. Blocking CI proves formal refinement and fault-equivalence theorems linking Anneal's MIR semantics to a pinned `lean-miri` reference model and `MiniRust`, backed by differential fuzzing against real `rustc` and `Miri`. The repository also runs continuous mutation testing and agent-driven red-teaming against its own `trusted/` guards to verify that broken code fails closed.

In conceptual Python, that kernel-vs-tactic split looks like this:

```python
# Untrusted code may propose hints, lemmas, or case splits,
# but only the small kernel decides whether an obligation holds.
audited_hints, rejected = audit_boundary(untrusted_hints, allowed_axioms)
obligations = lower_to_obligations(program_ir)
receipt = kernel_verify(obligations, audited_hints, allowed_axioms)
```

## Why it matters

- **A clearer division of labor for AI-assisted verification.** As Hacker News commenters noted, LLMs are increasingly good at searching for proofs and translating tricky code into equivalent verifiable forms, while humans and small proof kernels excel at checking the final proof artifact. Separating untrusted proof generation from a tiny Lean 4 kernel fits that workflow directly.
- **Alpha caveats apply.** The maintainers explicitly warn that Anneal is alpha software: right now it is "a useful oracle for program bugginess," not yet a final oracle for correctness. Specifications currently live out-of-line in Lean modules (`tools/anneal-spec/`) rather than inline Rust attributes, and FFI or inline assembly still have to be axiomatized.
- **How it compares to peers.** Commenters also pointed to [Aeneas](https://github.com/AeneasVerif/aeneas), another Rust-to-Lean verification toolchain. Aeneas focuses primarily on pure/functional translation of safe Rust using borrow-checker guarantees, whereas Anneal explicitly tackles `unsafe` MIR semantics and adversarial proof-boundary isolation from the start.

In the mini project below, you will build a miniature version of Anneal's architecture in pure Python: a Rust-like IR with `unchecked_div_exact`, path-sensitive proof-obligation extraction, a fail-closed boundary auditor, and a small TCB kernel that emits verification receipts.

## Sources

- Anneal repository and assurance documentation: https://github.com/google/anneal
- Hacker News discussion: https://news.ycombinator.com/item?id=50818064
- Aeneas (related Rust-to-Lean verification project mentioned in discussion): https://github.com/AeneasVerif/aeneas
