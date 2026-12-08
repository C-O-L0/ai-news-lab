import unittest

from ipv6_conntrack import (
    PROTO_DSTOPTS,
    PROTO_HOPOPT,
    PROTO_UDP,
    build_packet,
    craft_bypass_packet,
    find_transport_offset,
    firewall_allows,
    parse_udp_dst_port,
)


class Step1BuildPacket(unittest.TestCase):
    def test_no_ext_headers(self):
        pkt = build_packet([], 53, b"hi")
        self.assertEqual(len(pkt), 40 + 8 + 2)
        self.assertEqual(pkt[6], PROTO_UDP)
        self.assertEqual(int.from_bytes(pkt[42:44], "big"), 53)

    def test_with_ext_headers_alignment(self):
        pkt = build_packet([(PROTO_HOPOPT, b"abc")], 9999)
        self.assertEqual(pkt[6], PROTO_HOPOPT)
        self.assertEqual(pkt[40], PROTO_UDP)
        self.assertEqual(pkt[41], 0)  # (0 + 1) * 8 = 8 bytes
        self.assertEqual(len(pkt), 40 + 8 + 8)


class Step2FindOffset(unittest.TestCase):
    def test_walks_chain(self):
        pkt = build_packet([(PROTO_HOPOPT, b"\x00" * 14), (PROTO_DSTOPTS, b"\x00" * 6)], 8080)
        proto, off = find_transport_offset(pkt)
        self.assertEqual(proto, PROTO_UDP)
        self.assertEqual(off, 40 + 16 + 8)

    def test_u8_bug_wraps_past_255(self):
        pkt = build_packet([(PROTO_HOPOPT, b"\x00" * 126), (PROTO_DSTOPTS, b"\x00" * 126)], 9999)
        _, real_off = find_transport_offset(pkt, simulate_u8_bug=False)
        _, buggy_off = find_transport_offset(pkt, simulate_u8_bug=True)
        self.assertEqual(real_off, 296)
        self.assertEqual(buggy_off, 40)


class Step3ParsePort(unittest.TestCase):
    def test_parses_port(self):
        pkt = build_packet([], 443)
        self.assertEqual(parse_udp_dst_port(pkt, 40), 443)

    def test_truncated_raises(self):
        with self.assertRaises(ValueError):
            parse_udp_dst_port(b"\x00" * 42, 40)


class Step4Firewall(unittest.TestCase):
    def test_allows_and_blocks(self):
        self.assertTrue(firewall_allows(build_packet([], 53), {53, 443}))
        self.assertFalse(firewall_allows(build_packet([], 9999), {53, 443}))


class Step5BypassAndFix(unittest.TestCase):
    def test_crafted_packet_bypasses_buggy_firewall_only(self):
        pkt = craft_bypass_packet(spoofed_port=53, real_port=9999)
        _, real_off = find_transport_offset(pkt, simulate_u8_bug=False)
        self.assertGreater(real_off, 255)
        self.assertEqual(parse_udp_dst_port(pkt, real_off), 9999)
        # Buggy firewall is fooled into allowing it
        self.assertTrue(firewall_allows(pkt, {53}, simulate_u8_bug=True))
        # Patched firewall blocks it
        self.assertFalse(firewall_allows(pkt, {53}, simulate_u8_bug=False))


if __name__ == "__main__":
    unittest.main()
