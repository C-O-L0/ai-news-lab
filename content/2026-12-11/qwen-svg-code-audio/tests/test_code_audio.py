import math
import unittest
import xml.etree.ElementTree as ET

from code_audio import (
    HOP_SIZE,
    SAMPLE_RATE,
    WINDOW_SIZE,
    build_multimedia_svg,
    dct_type2,
    decode_audio,
    encode_audio,
    encode_window,
    format_cosine_elements,
    idct_type2,
    parse_cosine_elements,
)


def sine_wave(freq_hz: float, duration_sec: float, amp: float = 0.5, sr: int = SAMPLE_RATE) -> list[float]:
    n = int(round(duration_sec * sr))
    return [amp * math.sin(2.0 * math.pi * freq_hz * i / sr) for i in range(n)]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    n = min(len(a), len(b))
    dot = sum(a[i] * b[i] for i in range(n))
    na = math.sqrt(sum(a[i] * a[i] for i in range(n)))
    nb = math.sqrt(sum(b[i] * b[i] for i in range(n)))
    return dot / (na * nb) if na > 0 and nb > 0 else 0.0


class Step1DCT(unittest.TestCase):
    def test_roundtrip_arbitrary_frame(self):
        frame = [math.sin(0.3 * i) + 0.4 * math.cos(1.1 * i) for i in range(32)]
        coeffs = dct_type2(frame)
        reconstructed = idct_type2(coeffs)
        for orig, rec in zip(frame, reconstructed):
            self.assertAlmostEqual(orig, rec, places=6)

    def test_dc_concentrates_in_bin_zero(self):
        coeffs = dct_type2([1.0] * 16)
        self.assertAlmostEqual(coeffs[0], 4.0, places=6)
        for c in coeffs[1:]:
            self.assertAlmostEqual(c, 0.0, places=6)


class Step2EncodeWindow(unittest.TestCase):
    def test_silence_returns_empty_bins(self):
        gain_db, bins = encode_window([0.0] * 64)
        self.assertLessEqual(gain_db, -100)
        self.assertEqual(bins, [])

    def test_top_k_limits_and_sorts_bins(self):
        sig = sine_wave(500.0, 256 / SAMPLE_RATE, amp=0.6)
        gain_db, bins = encode_window(sig, top_k=4)
        self.assertGreater(gain_db, -40)
        self.assertTrue(1 <= len(bins) <= 4)
        indices = [b for b, _ in bins]
        self.assertEqual(indices, sorted(indices))


class Step3CosineXML(unittest.TestCase):
    def test_format_and_parse_roundtrip(self):
        windows = [
            (-20, [(50, -9)]),
            (-120, []),
            (-6, [(3, 14), (12, -5)]),
        ]
        xml = format_cosine_elements(windows, sample_rate=1000, hop_size=32)
        self.assertIn('at="0.000s"', xml)
        self.assertIn('gainOffsetDb="-20"', xml)
        self.assertIn('bins="50:-9"', xml)

        parsed = parse_cosine_elements(xml)
        self.assertEqual(len(parsed), 3)
        self.assertAlmostEqual(parsed[0][0], 0.0, places=3)
        self.assertEqual(parsed[0][1:], (-20, [(50, -9)]))
        self.assertAlmostEqual(parsed[1][0], 0.032, places=3)
        self.assertEqual(parsed[1][2], [])
        self.assertEqual(parsed[2][2], [(3, 14), (12, -5)])


class Step4OverlapAdd(unittest.TestCase):
    def test_sine_wave_roundtrip_similarity(self):
        orig = sine_wave(440.0, 0.08, amp=0.5)
        xml = encode_audio(orig, sample_rate=SAMPLE_RATE, window_size=WINDOW_SIZE, hop_size=HOP_SIZE)
        decoded = decode_audio(xml, sample_rate=SAMPLE_RATE, window_size=WINDOW_SIZE, hop_size=HOP_SIZE)
        self.assertGreaterEqual(len(decoded), len(orig))
        # Trim edges slightly where window taper touches zero
        margin = WINDOW_SIZE // 2
        sim = cosine_similarity(orig[margin:-margin], decoded[margin : len(orig) - margin])
        self.assertGreater(sim, 0.96)

    def test_two_tone_preserves_dominant_frequencies(self):
        s1 = sine_wave(500.0, 0.06, amp=0.4)
        s2 = sine_wave(1500.0, 0.06, amp=0.3)
        mix = [a + b for a, b in zip(s1, s2)]
        xml = encode_audio(mix, top_k=10)
        decoded = decode_audio(xml)
        sim = cosine_similarity(mix[128:-128], decoded[128 : len(mix) - 128])
        self.assertGreater(sim, 0.94)


class Step5MultimediaSVG(unittest.TestCase):
    def test_svg_contains_all_four_modalities(self):
        sig = sine_wave(440.0, 0.05, amp=0.5)
        svg = build_multimedia_svg(sig, title="A4 Tone <demo>")
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        tags = {elem.tag.split("}")[-1] for elem in root.iter()}
        for required in ("path", "linearGradient", "animateTransform", "text", "cosine"):
            self.assertIn(required, tags)
        parsed = parse_cosine_elements(svg)
        self.assertGreater(len(parsed), 0)
        decoded = decode_audio(svg)
        self.assertGreater(cosine_similarity(sig[128:-128], decoded[128 : len(sig) - 128]), 0.94)


if __name__ == "__main__":
    unittest.main()
