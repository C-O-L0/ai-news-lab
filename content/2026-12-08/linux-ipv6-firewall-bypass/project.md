# Reproduce and patch the IPv6 u8 offset wrap firewall bypass

## Goal

You'll build a simplified IPv6 extension-header parser and stateful firewall simulator in `ipv6_conntrack.py`. First you'll implement packet construction and header walking, then reproduce how a `u8` offset wraparound causes the firewall to inspect a spoofed port while the kernel delivers to a blocked port, and finally implement the patched offset calculation that closes the bypass.

Check your work with:

```
python3 -m unittest discover tests -v
```

## Steps

### Step 1: Build an IPv6 packet with extension headers
Implement `build_packet(ext_headers, dst_port, payload=b"")`.
- The base IPv6 header is 40 bytes: byte 6 is `next_hdr` (the type of the first extension header, or `PROTO_UDP = 17` if `ext_headers` is empty). Other base header bytes can be `0`.
- Each item in `ext_headers` is a `(hdr_type, body_bytes)` tuple. An extension header is encoded as: `[next_hdr (1 byte), length_units (1 byte), body_bytes...]`, where total header length is `(length_units + 1) * 8` bytes (pad `body_bytes` with `0` bytes to a multiple of 8, minimum 8 bytes total).
- After the last extension header comes an 8-byte UDP header where bytes 2..4 are `dst_port` in big-endian (`dst_port.to_bytes(2, "big")`), followed by `payload`.

> Hint: chain `next_hdr` values so each header points to the next header's type, and the last header points to `PROTO_UDP`.

### Step 2: Walk extension headers to find the transport offset
Implement `find_transport_offset(packet, simulate_u8_bug=False)`.
- Start at `offset = 40` with `next_hdr = packet[6]`.
- While `next_hdr != PROTO_UDP`: read `next_hdr = packet[offset]` and `hdr_len = (packet[offset + 1] + 1) * 8`, then advance `offset += hdr_len`.
- If `simulate_u8_bug` is `True`, truncate `offset` to 8 bits (`offset & 0xFF`).
- Return `(next_hdr, offset)`.

> Hint: raise `ValueError` if `offset + 2 > len(packet)` so malformed packets don't index out of bounds.

### Step 3: Parse the UDP destination port at an offset
Implement `parse_udp_dst_port(packet, offset)`.
- Read the 2-byte big-endian destination port at `packet[offset + 2 : offset + 4]`.
- Raise `ValueError` if `offset + 4 > len(packet)`.

> Hint: `int.from_bytes(packet[offset + 2 : offset + 4], "big")`.

### Step 4: Simulate the firewall decision
Implement `firewall_allows(packet, allowed_ports, simulate_u8_bug=False)`.
- Find the transport offset using `find_transport_offset(packet, simulate_u8_bug=simulate_u8_bug)`.
- Parse the UDP destination port at that offset and return `port in allowed_ports`.

> Hint: this is 3 lines of code once Steps 2 and 3 work.

### Step 5: Craft a bypass packet
Implement `craft_bypass_packet(spoofed_port, real_port)`.
- Build a packet whose *real* UDP destination port is `real_port` (e.g. `9999`), but whose extension headers push the real transport offset past 255 bytes so that `offset & 0xFF` lands inside a controlled byte region containing `spoofed_port` (e.g. `53`) at bytes `wrapped + 2 .. wrapped + 4`.
- With `simulate_u8_bug=True`, `firewall_allows(pkt, {spoofed_port}, simulate_u8_bug=True)` must return `True`, while `firewall_allows(pkt, {spoofed_port}, simulate_u8_bug=False)` returns `False` and the real delivered port is `real_port`.

> Hint: a 40-byte base header plus three 72-byte extension headers puts the real UDP header at offset `40 + 216 = 256`, which wraps to `0` (`& 0xFF`) — or push it to `256 + 40 = 296` so it wraps to `40`, right inside the first extension header where you control bytes `42..44`!

## Stretch goals
- Add support for the IPv6 Fragment header (`PROTO_FRAG = 44`, fixed 8-byte length) and reassemble two fragments before running conntrack.
- Add a maximum extension-header chain length check (like modern hardened firewalls) and test how it stops parser-confusion attacks.
