"""Simplified IPv6 extension-header parser and stateful firewall simulator."""

PROTO_UDP = 17
PROTO_HOPOPT = 0
PROTO_DSTOPTS = 60


def build_packet(ext_headers, dst_port, payload=b""):
    """Build a minimal IPv6 + extension headers + UDP packet."""
    # TODO (Step 1): construct the 40-byte base header, padded 8-byte-aligned
    # extension headers, and 8-byte UDP header with big-endian dst_port.
    raise NotImplementedError


def find_transport_offset(packet, simulate_u8_bug=False):
    """Walk IPv6 extension headers and return (protocol, byte_offset)."""
    # TODO (Step 2): walk extension headers starting at offset 40 until PROTO_UDP.
    # If simulate_u8_bug is True, mask offset with 0xFF.
    raise NotImplementedError


def parse_udp_dst_port(packet, offset):
    """Return the 16-bit big-endian UDP destination port at offset."""
    # TODO (Step 3): read bytes [offset+2 : offset+4] as big-endian int.
    raise NotImplementedError


def firewall_allows(packet, allowed_ports, simulate_u8_bug=False):
    """Return True if the firewall allows this packet to pass."""
    # TODO (Step 4): combine find_transport_offset and parse_udp_dst_port.
    raise NotImplementedError


def craft_bypass_packet(spoofed_port, real_port):
    """Craft a packet that tricks the u8-buggy firewall into seeing spoofed_port."""
    # TODO (Step 5): chain extension headers past 255 bytes so offset & 0xFF
    # points at bytes containing spoofed_port while the real UDP port is real_port.
    raise NotImplementedError
