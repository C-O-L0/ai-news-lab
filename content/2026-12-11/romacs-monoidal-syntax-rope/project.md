# Build a persistent rope buffer with monoidal syntax summaries

## Goal

Romacs eliminates editor freezes on huge files by storing text in a persistent rope whose tree nodes cache **monoidal finite-state syntax summaries**, turning $O(n)$ syntax scans into $O(\log n)$ tree folds. You will implement this data structure in `syntax_rope.py`: a lexer state-transition table per chunk, an associative `compose` operator, an AVL-balanced persistent rope with `O(1)` snapshots, and an `O(log n)` prefix query that matches a full linear scan at every byte offset.

Check your work with:

```
python3 -m unittest discover tests -v
```

## Steps

### Step 1: Summarize a single text chunk across all entry states
Implement `_scan_from(text, entry_state)` and `summarize_chunk(text)`.
- The lexer has 7 states (defined in `STATES`) so multi-character tokens (`/*`, `*/`, `//`, `\"`) remain exact even when split across chunk boundaries:
  - `NORMAL`, `AFTER_SLASH`, `IN_STRING`, `IN_STRING_ESC`, `IN_LINE_COMMENT`, `IN_BLOCK_COMMENT`, `IN_BLOCK_STAR`.
- In `NORMAL` (or `AFTER_SLASH` when the next character is neither `/` nor `*`):
  - `(`, `[`, `{` increment `delta` by `1`
  - `)`, `]`, `}` decrement `delta` by `1` (updating `min_delta = min(min_delta, delta)`)
  - `"` enters `IN_STRING`, `/` enters `AFTER_SLASH`.
- `summarize_chunk(text)` runs `_scan_from(text, state)` for every `state in STATES` and returns a `ChunkSummary`.

> Hint: When in `AFTER_SLASH` and the character is neither `/` nor `*`, handle that character using the same logic as `NORMAL`—so `"/("` increments depth by 1 and ends in `NORMAL`.

### Step 2: Compose two summaries associatively
Implement `compose(left, right)`. For each `s in STATES`:
- Look up `l = left.transitions[s]`
- Look up `r = right.transitions[l.exit_state]`
- Emit `StateTransition(exit_state=r.exit_state, delta=l.delta + r.delta, min_delta=min(l.min_delta, l.delta + r.min_delta))`

Verify that `compose` is associative (`compose(compose(a, b), c) == compose(a, compose(b, c))`) and preserves `IDENTITY_SUMMARY`.

> Hint: `min_delta` tracks the lowest relative depth reached anywhere in `left` or `right` relative to the start of `left`.

### Step 3: Build a balanced rope and query any offset in O(log n)
Implement `from_text(text, chunk_size=32)` and `RopeBuffer.query_at(offset, entry_state=NORMAL)`:
- `from_text` splits `text` into chunks of at most `chunk_size` characters and builds a balanced binary tree of `Leaf` and `Branch` nodes (each `Branch` stores `length`, `height`, and `summary = compose(left.summary, right.summary)`).
- `query_at(offset, entry_state)` walks from the root: when `offset >= left.length`, it applies `left.summary.transitions[state]` in $O(1)$ without descending into `left`, and continues into `right` with `offset - left.length`. At a `Leaf`, it scans `leaf.text[:offset]`. Return `(final_state, paren_depth)`.

> Hint: Clamp `offset` to `[0, self.length]`. Remember to count visited tree nodes if you add instrumentation, or keep recursion clean and shallow.

### Step 4: Implement persistent split, join, and replace
Implement `split_at(node, offset)`, `join_trees(left, right)`, and `RopeBuffer.replace(start, end, new_text)`:
- `split_at` splits a tree at `offset` into `(left_node, right_node)` without mutating existing nodes.
- `join_trees` concatenates two trees while keeping AVL balance (`abs(left.height - right.height) <= 1` via single/double rotations).
- `RopeBuffer.replace(start, end, new_text)` returns a **new** `RopeBuffer` snapshot leaving the original `RopeBuffer` completely unchanged.

> Hint: A clean way to write AVL `join_trees(left, right)` is to rebalance with `_balance_node` whenever `abs(h(left) - h(right)) > 1` while descending the taller subtree.

### Step 5: Fast balance & unmatched-closing check
Implement `RopeBuffer.has_unmatched_close(entry_state=NORMAL)` using the root summary in $O(1)$ time (`root.summary.transitions[entry_state].min_delta < 0`), and verify that `query_at` on a 2,000-chunk buffer visits only $O(\log N)$ nodes while matching `linear_scan` after edits.

> Hint: Check `root.summary.transitions[entry_state].min_delta < 0`—no traversal needed!

## Stretch goals
- Add line-count monoid fields (`newlines`, `last_line_len`) to `StateTransition` so `(line, column)` lookups also run in $O(\log n)$.
- Extend the lexer states to support raw strings or `#`-style Python comments.
- Benchmark `replace` + `query_at` vs. full-buffer linear scanning as buffer size grows from 1 KB to 512 KB.
