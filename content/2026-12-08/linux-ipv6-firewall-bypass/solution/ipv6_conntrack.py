"""Simplified IPv6 extension-header parser and stateful firewall simulator."""

PROTO_UDP = 17
PROTO_HOPOPT = 0
PROTO_DSTOPTS = 60


def build_packet(ext_headers, dst_port, payload=b""):
    """Build a minimal IPv6 + extension headers + UDP packet."""
    first_next = ext_headers[0][0] if ext_headers else PROTO_UDP
    base = bytearray(40)
    base[0] = 0x60  # IPv6 version 6
    base[6] = first_next

    chunks = [bytes(base)]
    for i, (hdr_type, body) in enumerate(ext_headers):
        nxt = ext_headers[i + 1][0] if i + 1 < len(ext_headers) else PROTO_UDP
        raw = bytes([nxt, 0]) + bytes(body)
        pad = (-len(raw)) % 8
        total = len(raw) + pad
        if total < 8:
            pad += 8 - total
            total = 8
        hdr = bytes([nxt, (total // 8) - 1]) + bytes(body) + (b"\x00" * pad)
        chunks.append(hdr)

    udp = bytearray(8)
    udp[2:4] = dst_port.to_bytes(2, "big")
    chunks.append(bytes(udp))
    chunks.append(bytes(payload))
    return b"".join(chunks)


def find_transport_offset(packet, simulate_u8_bug=False):
    """Walk IPv6 extension headers and return (protocol, byte_offset)."""
    if len(packet) < 40:
        raise ValueError("packet shorter than IPv6 base header")
    next_hdr = packet[6]
    offset = 40
    while next_hdr != PROTO_UDP:
        if offset + 2 > len(packet):
            raise ValueError("truncated extension header")
        next_hdr = packet[offset]
        hdr_len = (packet[offset + 1] + 1) * 8
        offset += hdr_len
    if simulate_u8_bug:
        offset &= 0xFF
    return next_hdr, offset


def parse_udp_dst_port(packet, offset):
    """Return the 16-bit big-endian UDP destination port at offset."""
    if offset + 4 > len(packet):
        raise ValueError("truncated UDP header")
    return int.from_bytes(packet[offset + 2 : offset + 4], "big")


def firewall_allows(packet, allowed_ports, simulate_u8_bug=False):
    """Return True if the firewall allows this packet to pass."""
    _, offset = find_transport_offset(packet, simulate_u8_bug=simulate_u8_bug)
    port = parse_udp_dst_port(packet, offset)
    return port in allowed_ports


def craft_bypass_packet(spoofed_port, real_port):
    """Craft a packet that tricks the u8-buggy firewall into seeing spoofed_port."""
    # Place spoofed_port at bytes 42..44 (offset 40 + 2), inside the 1st ext header.
    # Base (40) + ext1 (128) + ext2 (128) = 296; 296 & 0xFF == 40!
    first_body = spoofed_port.to_bytes(2, "big") + b"\x00" * 124
    second_body = b"\x00" * 126
    return build_packet(
        [(PROTO_HOPOPT, first_body), (PROTO_DSTOPTS, second_body)],
        dst_port=real_port,
        payload=b"secret",
    )
