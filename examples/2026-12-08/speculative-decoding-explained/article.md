# Speculative decoding: how LLMs get 2-3x faster without changing a single output token

Large language models generate text one token at a time, and every token needs a full forward pass through billions of parameters. Speculative decoding is one of the most widely deployed tricks for speeding that up. It's now standard in inference servers like vLLM, TensorRT-LLM and llama.cpp. The surprising part is that it makes generation faster *without changing what the model outputs*. Here's how.

## What happened

The technique was described in two papers published around the same time: *Fast Inference from Transformers via Speculative Decoding* (Leviathan, Kalman and Matias, Google) and *Accelerating Large Language Model Decoding with Speculative Sampling* (Chen et al., DeepMind). Both report speed-ups of roughly 2–3x on large models with no loss in output quality. Since then the idea has spread into nearly every serious inference stack. It has also grown variants: Medusa adds extra prediction heads, EAGLE drafts from the model's own hidden states, and lookahead decoding needs no draft model at all.

## How it works

The key observation is that, for a big model on modern hardware, **checking** several tokens costs about the same as **generating** one. Autoregressive decoding is usually limited by memory bandwidth, not compute. Each step has to stream all the model weights from GPU memory just to produce a single token. If you hand the model five candidate tokens at once, it can score all five positions in one forward pass for nearly the same cost.

Speculative decoding exploits this with two models:

1. A small, fast **draft model** guesses the next *k* tokens, one at a time. That's cheap because the model is tiny.
2. The large **target model** runs *once* over the context plus all *k* drafted tokens. That gives it its own prediction at every position.
3. Walk through the drafted tokens from left to right. While the target agrees with the draft, **accept** the token. At the first disagreement, throw away the rest of the draft and use the target's own token instead.
4. If every drafted token was accepted, you also get one **bonus token** for free: the target's prediction for the position after the last draft.

In the greedy case, the rule is simple to state in code:

```python
accepted = []
for tok in drafted:
    want = target_argmax(context + accepted)
    if want != tok:
        return accepted + [want]      # correct the first mistake, stop
    accepted.append(tok)
return accepted + [target_argmax(context + accepted)]  # bonus token
```

Every verification pass therefore produces **at least one** token, exactly what plain decoding would have produced, and up to *k + 1* tokens when the draft is good. Because every emitted token is one the target model itself would have chosen, the output is identical to running the target model alone. With sampling instead of greedy decoding, the papers use a slightly cleverer rule. Accept a drafted token with probability `min(1, p_target / p_draft)`, and on rejection resample from an adjusted distribution. This provably preserves the target model's output distribution.

## Why it matters

- **Latency is the user experience.** For chat and coding assistants, tokens per second is what users feel. A 2x speed-up with zero quality loss is rare in ML engineering.
- **The speed-up depends on the acceptance rate.** If the draft agrees with the target 80% of the time, you average several tokens per expensive pass. If it agrees 20% of the time, you pay for the draft and gain little. Easy, predictable text (boilerplate code, common phrases) speeds up the most.
- **Choosing *k* is a trade-off.** A longer draft means more potential tokens per pass, but also more wasted draft work after an early rejection. The best *k* depends on how cheap the draft is relative to the target.
- **It works best when there is spare compute.** In heavily batched serving, the GPU is already busy, so verifying extra tokens isn't free and the gains shrink. This is one reason providers tune speculation per workload.
- **It's a correctness-preserving optimisation**, like a CPU's branch prediction. Guess, verify cheaply, and roll back on a miss. That framing is a useful mental model for many systems tricks.

The project below has you build the greedy version end to end. You'll verify for yourself that the output matches plain decoding exactly, and measure how the acceptance rate and *k* affect the speed-up.

## Sources

- Leviathan, Kalman, Matias, *Fast Inference from Transformers via Speculative Decoding*: https://arxiv.org/abs/2211.17192
- Chen et al., *Accelerating Large Language Model Decoding with Speculative Sampling*: https://arxiv.org/abs/2302.01318
- vLLM documentation on speculative decoding: https://docs.vllm.ai/
