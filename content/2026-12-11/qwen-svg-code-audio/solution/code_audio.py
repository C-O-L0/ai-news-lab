"""CodeAudio and unified SVG synthesizer modeled on Qwen-SVG."""
from __future__ import annotations

import functools
import math
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

SAMPLE_RATE = 16000
WINDOW_SIZE = 256
HOP_SIZE = 128


def hann_window(n: int) -> list[float]:
    """Return a periodic Hann window of length n."""
    if n <= 0:
        raise ValueError("window size must be positive")
    return [0.5 * (1.0 - math.cos(2.0 * math.pi * i / n)) for i in range(n)]


@functools.lru_cache(maxsize=16)
def _dct_basis(n: int) -> tuple[tuple[float, ...], ...]:
    """Precompute orthonormal DCT-II basis rows for length n."""
    rows = []
    for k in range(n):
        scale = math.sqrt(1.0 / n) if k == 0 else math.sqrt(2.0 / n)
        row = tuple(
            scale * math.cos(math.pi * (i + 0.5) * k / n)
            for i in range(n)
        )
        rows.append(row)
    return tuple(rows)


def dct_type2(frame: list[float] | tuple[float, ...]) -> list[float]:
    """Compute the orthonormal Type-II Discrete Cosine Transform of frame."""
    n = len(frame)
    if n == 0:
        return []
    basis = _dct_basis(n)
    return [sum(x * b for x, b in zip(frame, row)) for row in basis]


def idct_type2(coeffs: list[float] | tuple[float, ...]) -> list[float]:
    """Compute the orthonormal inverse DCT-II (DCT-III) of coeffs."""
    n = len(coeffs)
    if n == 0:
        return []
    basis = _dct_basis(n)
    out = [0.0] * n
    for c, row in zip(coeffs, basis):
        if c == 0.0:
            continue
        for i, b in enumerate(row):
            out[i] += c * b
    return out


def encode_window(
    samples: list[float] | tuple[float, ...],
    top_k: int = 8,
    quant_scale: float = 16.0,
) -> tuple[int, list[tuple[int, int]]]:
    """Window samples, run DCT-II, and quantize the top_k cosine bins."""
    n = len(samples)
    win = hann_window(n)
    windowed = [s * w for s, w in zip(samples, win)]
    coeffs = dct_type2(windowed)
    rms = math.sqrt(sum(c * c for c in coeffs) / n)
    if rms < 1e-9:
        return -120, []

    gain_db = round(20.0 * math.log10(rms))
    gain = 10.0 ** (gain_db / 20.0)
    ranked = sorted(range(n), key=lambda i: abs(coeffs[i]), reverse=True)[:top_k]
    bins: list[tuple[int, int]] = []
    for idx in sorted(ranked):
        q = round((coeffs[idx] / gain) * quant_scale)
        if q != 0:
            bins.append((idx, q))
    return gain_db, bins


def format_cosine_elements(
    windows: list[tuple[int, list[tuple[int, int]]]],
    sample_rate: int = SAMPLE_RATE,
    hop_size: int = HOP_SIZE,
) -> str:
    """Serialize encoded windows into Qwen-SVG <cosine .../> XML lines."""
    lines = []
    for idx, (gain_db, bins) in enumerate(windows):
        t = idx * hop_size / sample_rate
        bins_str = " ".join(f"{b}:{q}" for b, q in bins)
        lines.append(
            f'<cosine at="{t:.3f}s" gainOffsetDb="{gain_db}" bins="{bins_str}"/>'
        )
    return "\n".join(lines)


def parse_cosine_elements(
    xml_text: str,
) -> list[tuple[float, int, list[tuple[int, int]]]]:
    """Parse <cosine> elements from an XML fragment or full SVG document."""
    stripped = xml_text.strip()
    if not stripped:
        return []
    try:
        root = ET.fromstring(stripped)
    except ET.ParseError:
        root = ET.fromstring(f"<root>{stripped}</root>")

    parsed: list[tuple[float, int, list[tuple[int, int]]]] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag != "cosine":
            continue
        at_raw = elem.attrib["at"].strip()
        time_sec = float(at_raw[:-1] if at_raw.endswith("s") else at_raw)
        gain_db = int(elem.attrib["gainOffsetDb"])
        bins_raw = elem.attrib.get("bins", "").strip()
        bins: list[tuple[int, int]] = []
        if bins_raw:
            for item in bins_raw.split():
                b_str, q_str = item.split(":")
                bins.append((int(b_str), int(q_str)))
        parsed.append((time_sec, gain_db, bins))
    parsed.sort(key=lambda item: item[0])
    return parsed


def encode_audio(
    samples: list[float] | tuple[float, ...],
    sample_rate: int = SAMPLE_RATE,
    window_size: int = WINDOW_SIZE,
    hop_size: int = HOP_SIZE,
    top_k: int = 8,
    quant_scale: float = 16.0,
) -> str:
    """Slice a waveform into overlapping frames and encode them as <cosine> XML."""
    if not samples:
        return ""
    buf = list(samples)
    if len(buf) < window_size:
        buf.extend([0.0] * (window_size - len(buf)))
    else:
        rem = (len(buf) - window_size) % hop_size
        if rem:
            buf.extend([0.0] * (hop_size - rem))

    windows = []
    for start in range(0, len(buf) - window_size + 1, hop_size):
        frame = buf[start : start + window_size]
        windows.append(encode_window(frame, top_k=top_k, quant_scale=quant_scale))
    return format_cosine_elements(windows, sample_rate=sample_rate, hop_size=hop_size)


def decode_audio(
    xml_text: str,
    sample_rate: int = SAMPLE_RATE,
    window_size: int = WINDOW_SIZE,
    hop_size: int = HOP_SIZE,
    quant_scale: float = 16.0,
) -> list[float]:
    """Reconstruct a time-domain waveform via overlap-add from <cosine> XML."""
    events = parse_cosine_elements(xml_text)
    if not events:
        return []

    win = hann_window(window_size)
    max_start = max(round(t * sample_rate) for t, _, _ in events)
    total_len = max_start + window_size
    out = [0.0] * total_len
    weight_sum = [0.0] * total_len

    for time_sec, gain_db, bins in events:
        start = round(time_sec * sample_rate)
        gain = 10.0 ** (gain_db / 20.0)
        coeffs = [0.0] * window_size
        for bin_idx, q in bins:
            if 0 <= bin_idx < window_size:
                coeffs[bin_idx] = (q / quant_scale) * gain
        frame = idct_type2(coeffs)
        for i in range(window_size):
            pos = start + i
            out[pos] += frame[i] * win[i]
            weight_sum[pos] += win[i] * win[i]

    return [
        (val / w if w > 1e-9 else 0.0)
        for val, w in zip(out, weight_sum)
    ]


def build_multimedia_svg(
    samples: list[float] | tuple[float, ...],
    title: str = "WaveAudio",
    sample_rate: int = SAMPLE_RATE,
    window_size: int = WINDOW_SIZE,
    hop_size: int = HOP_SIZE,
) -> str:
    """Build a unified SVG combining CodeImage, CodeVideo, CodeLanguage, and CodeAudio."""
    width, height = 640, 200
    mid_y = height / 2
    duration = max(len(samples) / sample_rate, 0.1)

    num_pts = min(len(samples), 120) if samples else 2
    step = max(len(samples) // num_pts, 1) if samples else 1
    sampled = [samples[i] for i in range(0, len(samples), step)][:num_pts] if samples else [0.0, 0.0]
    peak = max((abs(s) for s in sampled), default=1.0) or 1.0

    coords = []
    for i, s in enumerate(sampled):
        x = 20.0 + (width - 40.0) * (i / max(len(sampled) - 1, 1))
        y = mid_y - (s / peak) * 60.0
        coords.append(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}")
    path_d = " ".join(coords)

    cosine_xml = encode_audio(
        samples,
        sample_rate=sample_rate,
        window_size=window_size,
        hop_size=hop_size,
    )
    indented_audio = "\n".join(f"    {line}" for line in cosine_xml.splitlines())

    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        "  <defs>",
        '    <linearGradient id="waveGrad" x1="0%" y1="0%" x2="100%" y2="0%">',
        '      <stop offset="0%" stop-color="#38bdf8"/>',
        '      <stop offset="100%" stop-color="#a855f7"/>',
        "    </linearGradient>",
        "  </defs>",
        f'  <rect width="{width}" height="{height}" rx="12" fill="#0f172a"/>',
        '  <g id="code-language">',
        f'    <text x="20" y="30" fill="#e2e8f0" font-family="monospace" font-size="16">{escape(title)}</text>',
        "  </g>",
        '  <g id="code-image">',
        f'    <path d="{path_d}" fill="none" stroke="url(#waveGrad)" stroke-width="2.5" stroke-linecap="round"/>',
        "  </g>",
        '  <g id="code-video">',
        '    <line x1="20" y1="45" x2="20" y2="175" stroke="#facc15" stroke-width="2">',
        f'      <animateTransform attributeName="transform" type="translate" from="0 0" to="{width - 40} 0" dur="{duration:.2f}s" repeatCount="indefinite"/>',
        "    </line>",
        "  </g>",
        '  <g id="code-audio" style="display:none">',
        indented_audio,
        "  </g>",
        "</svg>",
    ])
