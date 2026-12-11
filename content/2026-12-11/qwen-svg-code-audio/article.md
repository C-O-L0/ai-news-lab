# Qwen-SVG turns images, motion, and audio into editable SVG code

Most multimodal AI systems map images and sound into continuous latent spaces and decode them straight to pixels or raw audio samples. Qwen-SVG takes a different route: it represents visuals, animation, text, and sound together in one human-readable SVG document written entirely as code.

## What happened

Researchers from the Qwen team published **Qwen-SVG** (alongside an arXiv preprint, *Qwen-SVG: Unified Vision-Language-Audio Generation via Pure Code Representation*), demonstrating a unified format that packs static scenes, animations, typography, and synthesized audio into a single `.svg` file. When opened in a standard web browser, the browser renders the vector graphics and text natively while an embedded JavaScript decoder reconstructs the audio track on the fly.

On Hacker News, the release sparked discussion both for its technical ambition and for what it leaves open. Practitioners praised the prospect of AI-generated graphics you can actually open in Inkscape and edit by hand—replacing mangled text or tweaking colors without re-rolling a diffusion model—while one commenter noted that the public repository primarily showcases the unified code format and examples rather than releasing standalone model weights or a full reusable runtime library yet.

## How it works

Qwen-SVG splits multimodal output into four composable layers, all living inside standard SVG markup:

- **CodeImage** builds objects out of `<path>` outlines, basic shapes, `<linearGradient>` shading, opacity, and `<g>` groups. Because each part of a scene sits in its own group, individual petals, cups, or layers remain inspectable and editable.
- **CodeVideo** animates those grouped elements with `<animateTransform>` and CSS `@keyframes`. In the project's butterfly example, separate keyframe rules drive wingbeats, body posture, and flight path independently.
- **CodeLanguage** handles text in two ways: editable `<text>` elements for multilingual typesetting and subtitles, and `<path>` ink/median stroke traces inside `<g>` groups for calligraphy.
- **CodeAudio** is the most surprising piece. Rather than embedding an MP3 blob, it represents sound as sparse frequency-domain code using `<cosine>` and `<band>` elements.

For audio, Qwen-SVG slices a waveform into short overlapping windows—for example, at a 16 kHz sample rate with a 64 ms window and 32 ms hop—and transforms each window using **C-DCT**, a modified discrete cosine transform (MDCT) variant. Instead of storing every frequency bin, it writes only the significant quantized bin indices and coefficients, plus a per-window gain offset in decibels:

```xml
<cosine at="9.536s" gainOffsetDb="-20" bins="50:-9"/>
```

Low-level background texture or unvoiced energy is captured separately in `<band>` elements. To play the file back, a small JavaScript decoder iterates through the windows, synthesizes each window's waveform from its cosine coefficients and noise bands, and sums overlapping windows back together (overlap-add). According to the repository, 107 lines of this code representation reconstruct 73,168 audio samples in one speech example.

Notice the structural parallel across modalities: **CodeImage** draws a curve from a weighted sum of Bezier control points, and **CodeAudio** reconstructs a waveform from a weighted sum of windowed cosine basis functions. Editing a coordinate reshapes a line in space; editing a coefficient alters an oscillation in time.

## Why it matters

- **Editability beats black-box regeneration.** Diffusion models produce impressive pixels, yet fixing one misspelled word or shifting one object often requires another expensive generation pass. Vector code exposes semantic handles—groups, gradients, keyframes, and text nodes—that both humans and downstream tools can patch deterministically.
- **One medium for reasoning and execution.** Because LLMs are already strong at writing and modifying structured code, mapping perception into declarative XML and transform parameters lets a language model reuse code-editing and tool-use habits instead of treating vision and audio as opaque blobs.
- **Expressive ceilings are real.** The authors explicitly acknowledge that SVG cannot capture photographic or acoustic complexity everywhere; sparse cosine code and vector gradients trade perceptual fidelity on dense natural scenes for compactness and interpretability.
- **Watch the security boundary.** Embedding `<script>` tags inside `.svg` files is powerful for browser playback, but in production apps user- or model-generated SVGs with JavaScript must be sandboxed or stripped before serving from a trusted origin.

In the accompanying project, you will build a pure-Python **CodeAudio + SVG synthesizer** that transforms audio signals into quantized `<cosine>` elements, reconstructs waveforms via overlap-add synthesis, and packages the visual waveform and audio markup into a single animated SVG file.

## Sources

- Qwen-SVG GitHub repository: https://github.com/QwenLM/Qwen-SVG
- Zhang et al., *Qwen-SVG: Unified Vision-Language-Audio Generation via Pure Code Representation*: https://arxiv.org/abs/2612.15631
- Hacker News discussion: https://news.ycombinator.com/item?id=50837516
