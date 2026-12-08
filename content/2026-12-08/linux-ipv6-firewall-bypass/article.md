# A 21-year-old u8 integer overflow in Linux IPv6 conntrack lets crafted packets bypass firewalls

A single 8-bit unsigned integer (`u8`) sitting inside Linux's IPv6 connection tracking code for over two decades turned out to be a deterministic firewall bypass. Disclosed as **CVE-2026-139281** (CVSS 9.1) by researchers at France's ANSSI, the bug affects Linux kernels from 2.6.15 (January 2006) all the way through 7.3.x whenever IPv6 connection tracking is enabled.

## What happened

When a Linux host runs a stateful `iptables` or `nftables` firewall over IPv6, the kernel loads `nf_defrag_ipv6` so Netfilter can reassemble fragmented IPv6 packets before inspecting them. Inside `nf_conntrack_reasm.c`, a helper function named `find_prev_fhdr()` walks the chain of IPv6 extension headers to find the Fragment header and records the byte offset of the previous header's `Next Header` field.

That offset was stored in a `u8` (range 0–255). If an attacker chains enough IPv6 extension headers to push the Fragment header past byte 255, the `u8` counter silently wraps around modulo 256. No crash occurs and no authentication is needed. Because the attacker controls the exact header layout, the wrap is completely deterministic — there is no race condition and no guessing.

## How it works

IPv6 packets start with a fixed 40-byte base header, followed by zero or more variable-length **extension headers** (Hop-by-Hop Options, Destination Options, Routing, Fragment, and so on) chained together like a linked list via each header's `next_hdr` byte. Finally comes the transport header (TCP or UDP) and payload.

```
[ 40B IPv6 Base ] -> [ Ext Hdr 1 (len L1) ] -> [ Ext Hdr 2 (len L2) ] -> ... -> [ Fragment Hdr ] -> [ UDP/TCP ]
```

When Netfilter reassembles a fragmented packet, it needs to stitch the reassembled payload back together and update the `Next Header` field right before the Fragment header so the rest of the stack sees a clean, unfragmented packet. `find_prev_fhdr()` walks the chain to locate that `Next Header` byte offset.

If the total offset before the Fragment header is, say, 260 bytes, storing it in a `u8` truncates `260 & 0xFF = 4`. From that point on, connection tracking and the actual IPv6 delivery path disagree on where the transport header begins:

```python
# Buggy u8 truncation:
prev_offset = (offset) & 0xFF   # 260 becomes 4!

# Conntrack parses the transport tuple from the wrong offset (e.g., crafted
# bytes inside an extension header that look like UDP port 53 / DNS),
# while the kernel delivers the real payload to UDP port 9999.
```

As a result, a stateful firewall rule that allows UDP port 53 (DNS) and drops everything else can be tricked: `conntrack` logs the packet as allowed DNS traffic, while the kernel's IPv6 stack delivers the real packet to a blocked internal port such as UDP 9999.

## Why it matters

- **Blast radius is huge.** Almost any Linux server, VM, or container running IPv6 with stateful `iptables` or `nftables` loads `nf_defrag_ipv6` automatically.
- **No PoC yet, but trivial to weaponize.** At the time of disclosure, no public exploit or in-the-wild abuse was reported, but deterministic header-layout bugs rarely stay unexploited for long once patches reveal the exact line changed.
- **Patching and workarounds.** Fixes have landed in stable branches `5.10.275`, `5.15.226`, `6.1.193`, `6.6.163`, `6.12.119`, `6.18.65`, `7.3.6`, and mainline `7.4-rc1`. Where immediate kernel upgrades aren't possible, operators can disable IPv6 if unused or drop IPv6 fragments at the network border.
- **A classic systems lesson.** Fixed-width integer types (`u8`, `u16`) save a few bytes in structs, but when used for packet offsets that an untrusted sender can stretch, silent wraparound turns a parser discrepancy into a full security boundary bypass.

In the mini project below, you'll build a tiny IPv6 extension-header parser and stateful firewall simulator, reproduce the `u8` wraparound bypass with a crafted packet, and then fix the parser so the firewall blocks it.

## Sources

- Orca Security advisory on CVE-2026-139281: https://orca.security/resources/blog/21-year-old-linux-kernel-flaw-enables-firewall-bypass-via-crafted-ipv6-packets/
- Hacker News discussion: https://news.ycombinator.com/item?id=50800830
