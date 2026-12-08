"""Two toy 'language models' over a tiny vocabulary.

A model is a function: context (tuple of tokens) -> {token: probability}.
The target model is the 'big, correct' one; the draft model is a cheaper
approximation that agrees most of the time but not always.
"""

TARGET_BIGRAMS = {
    "<s>": {"the": 0.8, "a": 0.2},
    "the": {"cat": 0.6, "dog": 0.4},
    "a": {"dog": 0.7, "cat": 0.3},
    "cat": {"sat": 0.7, "ran": 0.3},
    "dog": {"ran": 0.8, "sat": 0.2},
    "sat": {"on": 0.9, ".": 0.1},
    "ran": {"to": 0.9, ".": 0.1},
    "on": {"a": 0.6, "the": 0.4},
    "to": {"the": 0.7, "a": 0.3},
    ".": {"the": 0.5, "a": 0.5},
}

# The draft is the same bigram table with a couple of 'mistakes'.
DRAFT_BIGRAMS = {**TARGET_BIGRAMS,
                 "on": {"the": 0.55, "a": 0.45},
                 "dog": {"sat": 0.6, "ran": 0.4}}


def target_model(context):
    """Bigram model that also ends a sentence every 8th token."""
    if len(context) % 8 == 7:
        return {".": 0.9, "the": 0.1}
    last = context[-1] if context else "<s>"
    return dict(TARGET_BIGRAMS[last])


def draft_model(context):
    """Cheaper approximation: plain bigrams, no sentence-length rule."""
    last = context[-1] if context else "<s>"
    return dict(DRAFT_BIGRAMS[last])
