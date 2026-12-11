# Build a CodeAudio and SVG multimedia synthesizer

## Goal

You will build a pure-Python encoder, XML codec, and overlap-add decoder modeled on **Qwen-SVG's CodeAudio** representation, then combine the audio markup with an animated SVG waveform (`CodeImage` + `CodeVideo` + `CodeLanguage` + `CodeAudio`) in one standalone `.svg` file.

Everything goes in `code_audio.py` using only the Python standard library. To keep pure-Python transforms fast without NumPy, our defaults use `window_size=256` and `hop_size=128` at `sample_rate=16000`. Check your work with:

```
python3 -m unittest discover tests -v
```

## Steps

### Step 1: Implement orthonormal DCT-II and IDCT-II
Implement `dct_type2(frame)` and `idct_type2(coeffs)` in `code_audio.py`. Both take a sequence of `N` floats and return a list of `N` floats using the orthonormal Type-II discrete cosine transform and its inverse (Type-III):

- For `k = 0`: scale factor is `sqrt(1 / N)`
- For `k > 0`: scale factor is `sqrt(2 / N)`
- `X[k] = scale(k) * sum(x[n] * cos(pi * (n + 0.5) * k / N) for n in range(N))`
- `x[n] = sum(scale(k) * X[k] * cos(pi * (n + 0.5) * k / N) for k in range(N))`

> Hint: A helper cached with `@functools.lru_cache` that precomputes the cosine matrix for a given `N` makes repeated transforms dramatically faster.

### Step 2: Quantize a window into sparse cosine bins
Implement `encode_window(samples, top_k=8, quant_scale=16.0)`. Apply a periodic Hann window (`hann_window(len(samples))`) to `samples`, compute its DCT-II coefficients, and compute the RMS energy `rms = sqrt(sum(c * c for c in coeffs) / len(coeffs))`.

- If `rms < 1e-9`, return `(-120, [])` to represent silence.
- Otherwise compute `gain_db = round(20.0 * math.log10(rms))` and `gain = 10.0 ** (gain_db / 20.0)`.
- Pick up to `top_k` bin indices with the largest `abs(coeffs[i])`, quantize each as `round((coeffs[i] / gain) * quant_scale)`, drop any that quantize to `0`, and sort the surviving `(bin_idx, q_coeff)` pairs by `bin_idx`. Return `(gain_db, bins)`.

> Hint: Round and filter zero coefficients after sorting by magnitude so silent high-frequency bins don't clutter the XML.

### Step 3: Serialize and parse `<cosine>` XML elements
Implement `format_cosine_elements(windows, sample_rate=16000, hop_size=128)` and `parse_cosine_elements(xml_text)`:

- `format_cosine_elements` turns a list of `(gain_db, bins)` window tuples into `<cosine at="{t:.3f}s" gainOffsetDb="{gain_db}" bins="..."/>` lines, where `t = idx * hop_size / sample_rate` and `bins` formats `(b, c)` pairs as space-separated `"b:c"` tokens (or `""` for silence).
- `parse_cosine_elements` uses `xml.etree.ElementTree` to parse an XML fragment or full `<svg>` containing `<cosine>` elements anywhere in the tree, returning a list of `(time_sec, gain_db, [(bin_idx, q_coeff), ...])` tuples sorted by `time_sec`.

> Hint: Strip a trailing `"s"` from `at` before converting to `float`, and wrap fragment strings in a temporary `<root>...</root>` if `ET.fromstring` isn't given a single root tag.

### Step 4: Reconstruct audio with overlap-add synthesis
Implement `encode_audio(samples, sample_rate=16000, window_size=256, hop_size=128, top_k=8, quant_scale=16.0)` and `decode_audio(xml_text, sample_rate=16000, window_size=256, hop_size=128, quant_scale=16.0)`:

- `encode_audio` pads `samples` with trailing zeros if needed, slices overlapping frames of length `window_size` every `hop_size` samples, calls `encode_window` on each, and returns the `<cosine .../>` XML string.
- `decode_audio` parses the `<cosine>` elements, reconstructs each window's DCT array by placing `(q / quant_scale) * (10.0 ** (gain_db / 20.0))` at each `bin_idx`, runs `idct_type2`, multiplies by the synthesis Hann window, and overlap-adds into the output buffer at `round(time_sec * sample_rate)` while tracking `weight_sum[pos] += win[i] ** 2`. Finally divide each sample by `weight_sum[pos]` where `weight_sum[pos] > 1e-9`.

> Hint: Dividing by the accumulated squared Hann weights compensates for both the analysis and synthesis windows across overlapping frames and at the signal boundaries.

### Step 5: Assemble a unified multimedia SVG
Implement `build_multimedia_svg(samples, title="WaveAudio", sample_rate=16000, window_size=256, hop_size=128)` to emit a valid standalone `<svg>` string containing:

1. A `<defs><linearGradient ...>` and a `<path>` tracing the downsampled waveform envelope (`CodeImage`)
2. An `<animateTransform>` element sweeping or pulsing a playhead marker across the duration of the clip (`CodeVideo`)
3. A `<text>` element displaying `title` (`CodeLanguage`)
4. A `<g id="code-audio">` group containing the encoded `<cosine .../>` elements (`CodeAudio`)

> Hint: Escape `title` with `xml.sax.saxutils.escape` so arbitrary titles never break XML parsing in tests.

## Stretch goals

- Add `<band at="..." energyDb="..."/>` noise-floor encoding for residual energy lost by keeping only the `top_k` cosine bins, and mix shaped white noise during `decode_audio`.
- Embed a tiny inline `<script>` inside the SVG that decodes `<cosine>` tags using the Web Audio API (`AudioContext`) when clicked in a browser.
- Experiment with `top_k` values (`2`, `4`, `8`, `16`) on a two-tone chord and measure output SNR vs. XML byte size.
