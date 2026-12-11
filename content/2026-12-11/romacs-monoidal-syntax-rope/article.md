# Romacs replaces Emacs's single-threaded core with Rust ropes and O(log n) syntax trees

GNU Emacs users know the dreaded pause: open a multi-megabyte header file, run font-lock across a giant Org buffer, or let an external tool hammer an event loop, and the entire editor freezes until you mash `C-g`. **Romacs** 0.1.0, built by Thanos Apollo and shared on Hacker News, takes a clean-slate shot at solving that bottleneck by moving Emacs's buffer store, syntax scanning, search, and rendering into Rust while keeping Lisp as the programmable control plane.

## What happened

Thanos Apollo explained that he was spending more time inside multi-agent coding UIs than in GNU Emacs because Emacs's single-threaded C core—where redisplay, garbage collection, syntax scanning, and Elisp evaluation share one thread—could not keep up with concurrent coding workflows, terminals, embedded web views, and MCP traffic. Even GNU Emacs's native compilation gave only around a 1.2x improvement on real workloads because Elisp spends most of its time inside runtime primitives rather than the bytecode dispatch loop.

Instead of abandoning Emacs's programmable Lisp model, Romacs splits the architecture:

- **Core data and per-keystroke work move to Rust.** Buffer storage (`romacs-store`), tree-sitter query matching, fuzzy file search, mail indexing, and `wgpu` GPU rendering run in native Rust threads.
- **Reported speedups focus on frame-budget latencies.** According to the post, `syntax-ppss` on the 40K-line `xdisp.c` drops from 108 ms in GNU Emacs to 594 µs (181x), opening a 15 MB C header drops from a 1.84 s freeze to 12.8 ms (144x), fuzzy file-find across 5,000 files drops from 88.2 ms to 2.51 ms (35x), and typing in `xdisp.c` drops from 15.4 ms to 1.04 ms (15x).
- **Compatibility is intentionally scoped.** Romacs drops TTY (`-nw`) support, cuts 600K+ lines of legacy Elisp, targets x86_64 Linux (Wayland/X11 + Vulkan), and tests core Elisp against GNU's ERT suite rather than chasing 100% legacy package parity.

## How it works

The centerpiece of Romacs's editing speed is how it adapts the data structures from `xi-editor` while avoiding `xi-editor`'s main mistake. As the post notes, `xi-editor` proved the power of persistent ropes and monoidal text summaries, but stalled on pushing plugins and UI state across asynchronous JSON-RPC boundaries. Romacs keeps the persistent rope and monoidal summaries inside the same Rust process (`romacs-store`) and hands immutable frame snapshots directly to a `wgpu` render thread.

Why do **monoidal syntax summaries** make syntax queries 181x faster? In a traditional buffer, answering "is line 38,000 inside a block comment or string, and what is its parenthesis depth?" (`syntax-ppss`) often forces a linear rescan from the top of the file—or relies on fragile heuristic caches when someone inserts `/*` near byte 0.

With a rope backed by a balanced tree of text chunks, each leaf chunk precomputes a compact **state-transition table** covering every possible lexer entry state (for example: normal code, inside a string, inside a line comment, inside a block comment):

```text
summary[entry_state] -> (exit_state, net_paren_delta, min_relative_depth)
```

Because state-transition functions compose associatively, internal tree nodes simply compose their left and right children's tables in $O(1)$ time:

1. Start in `entry_state`, apply `left`'s transition to reach `mid_state` with `left_delta`.
2. Look up `right`'s transition starting from `mid_state` to get `exit_state` and `right_delta`.
3. Combine depths: `delta = left_delta + right_delta`, and track the running minimum dip.

When you insert `/*` at the start of a 40,000-line file, only the edited leaf and its $O(\log n)$ ancestors recompute their tables. Every untouched chunk already knows how it behaves when entered in `IN_BLOCK_COMMENT`, so querying any offset folds at most $O(\log n)$ summaries instead of rescanning millions of bytes.

Alongside the buffer tree, Romacs offloads heavy Lisp jobs (network syncs, parsing, search) to isolated worker VMs (`isolate.rs` and `owner_turn.rs`) communicating via frozen snapshots and sealed `memfd` values, and runs crash-isolated services like `libcef` (`romacs-browser`) and agent harnesses (`romacs-agent-host`) out of process over Unix sockets.

## Why it matters

- **Architecture beats interpreter micro-optimization.** On pure-Elisp tight loops, GNU Emacs's native-comp is actually ~3x faster than Romacs's non-JIT interpreter, yet Romacs feels vastly faster overall because real editor freezes come from blocking the main thread on $O(n)$ scans and I/O.
- **Persistent snapshots unlock safe concurrency.** Immutable `O(1)` buffer snapshots let a GPU render thread and background workers read consistent buffer state without locks or races.
- **The Elisp ecosystem trade-off is still hard.** Hacker News commenters noted that Elisp packages assume synchronous, single-threaded execution and global mutable state; isolating workers and dropping legacy C/Elisp assumptions buys speed at the cost of compatibility with untouched Emacs configs.

In the hands-on project, you'll build a pure-Python **persistent rope buffer with monoidal syntax summaries**, proving that arbitrary edits—even splitting `/*` or `\"` right across chunk boundaries—stay 100% equivalent to a full linear scan while querying in $O(\log n)$ steps.

## Sources

- Romacs introduction post by Thanos Apollo: https://thanosapollo.org/posts/romacs-intro/
- Hacker News discussion: https://news.ycombinator.com/item?id=50823234
