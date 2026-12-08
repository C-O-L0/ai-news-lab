# Build a speculative decoding simulator

## Goal

You'll implement greedy speculative decoding over two toy "language models": a target model and a cheaper, slightly wrong draft model. By the end you will have shown that the output is **identical** to plain greedy decoding while using far fewer target-model passes. You'll also measure how the draft length `k` affects cost.

Everything lives in `speculative.py`. The toy models in `toy_models.py` are already written. Check your work with:

```
python3 -m unittest discover tests -v
```

## Steps

### Step 1: Pick the most likely token
Implement `greedy_next(model, context)`. A model is a function that takes a tuple of tokens and returns a dict `{token: probability}`. Return the most likely token. If two tokens tie, return the one that comes first alphabetically, so results are deterministic.

> Hint: `max()` returns the *first* maximal element it sees. Try iterating over `sorted(probs)` with `key=probs.get`.

### Step 2: Draft k tokens
Implement `draft_tokens(draft, context, k)`. Call `greedy_next` on the **draft** model `k` times, appending each guess to a copy of the context, and return the list of `k` guessed tokens.

> Hint: don't mutate the caller's `context`. Start with `ctx = list(context)`.

### Step 3: Verify the draft
Implement `verify(target, context, drafted)`. It returns `(accepted, next_token)`:
- Walk through `drafted`. While the target's greedy choice equals the drafted token, accept it.
- At the first mismatch, stop. `next_token` is the target's own choice at that position.
- If everything was accepted, `next_token` is the target's prediction after the last drafted token (the bonus token).

Example: if the target would say `a b c` and the draft is `a b x y`, you return `(["a", "b"], "c")`.

> Hint: keep a growing `ctx` list. Only append a token to it after it has been accepted.

### Step 4: Generate speculatively
Implement `speculative_generate(target, draft, prompt, n, k)`. Loop until you have `n` new tokens: draft `k` tokens, verify them, and add `accepted + [next_token]` to the output. Update the `Stats` object as you go. Each `verify` call counts as one `target_passes`, and also track `drafted` and `accepted`. Return `(new_tokens, stats)`, with the tokens trimmed to exactly `n`.

The key property: the tokens must equal `greedy_generate(target, prompt, n)`.

> Hint: the last round may overshoot `n`, so slice the result at the end rather than complicating the loop.

### Step 5: Find the best draft length
Implement `estimated_cost(stats, draft_cost)`. It returns `target_passes + draft_cost * drafted`, i.e. the cost in units of one target pass. Then implement `best_k(target, draft, prompt, n, draft_cost, ks=range(1, 9))`, which returns the `k` with the lowest estimated cost. Break ties by choosing the smaller `k`.

> Hint: run `speculative_generate` once per candidate `k` and compare `(cost, k)` tuples with `min()`.

## Stretch goals
- Implement the *sampling* version: accept a drafted token with probability `min(1, p_target / p_draft)`, and on rejection sample from `max(0, p_target - p_draft)` (normalised). Check empirically that the token frequencies match sampling from the target alone.
- Make the draft model "dumber" or "smarter" by editing `DRAFT_BIGRAMS`, and plot acceptance rate against speed-up.
- Swap the toy models for two real models from the same family (e.g. via Ollama or Hugging Face) and measure the real wall-clock speed-up.
