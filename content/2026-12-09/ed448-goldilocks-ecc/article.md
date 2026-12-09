# Ed448 and the Goldilocks prime: why cryptographers look beyond P-384

Discussions about elliptic-curve key sizes have sharpened recently after rumors that 256-bit curves may offer closer to $n/3$ bits of security (~85 bits) rather than the textbook $n/2$ (128 bits). While many teams treat NIST's 384-bit curve P-384 as the obvious fallback, mathematician John D. Cook points out why **Ed448**—built over Mike Hamburg's "Goldilocks" prime—is often a cleaner, faster, and safer alternative.

## What happened

In his post, Cook traces why the conversation around larger curves has heated up. Most deployed elliptic-curve cryptography (ECC) today, including Curve25519 and secp256k1, operates over roughly 256-bit fields. If any analytical advance lowers effective security from 128 bits toward 85 bits, 256-bit curves move uncomfortably close to expensive brute-force territory.

According to Cook, shifting to NIST P-384 carries two well-known reservations. First, P-384 was designed by the NSA, leaving lingering mistrust around provenance even after researchers at Anthropic reverse-engineered how several of its parameters were chosen. Second, P-384 is not a "Safe Curve": its Short Weierstrass form has edge cases in point addition and doubling that make constant-time, bug-free implementations delicate. (On Hacker News, commenters added important policy context: the NSA's CNSA 2.0 guidance actually targets post-quantum schemes like ML-KEM and ML-DSA for National Security Systems rather than pushing a general migration to P-384, and hybrid TLS 1.3 RFC 10024 pairs ML-KEM with P-256 and X25519.)

Cook's technical pitch is for **Ed448**, standardized by NIST in SP 800-186 and FIPS 186-5 as well as IETF RFCs 7748 and 8032. Despite using 448-bit keys (~224-bit classical security), Ed448 implementations run faster than P-384 in software while meeting Safe Curve criteria.

## How it works

Ed448 owes both its name and its speed to its underlying prime field:

$$p = 2^{448} - 2^{224} - 1$$

Set $\phi = 2^{224}$. Then $p = \phi^2 - \phi - 1$, the exact polynomial whose root defines the golden ratio $\phi^2 - \phi - 1 = 0$. Modulo $p$, that gives the identity:

$$2^{448} \equiv 2^{224} + 1 \pmod p$$

That sparse relation makes modular reduction remarkably cheap. Whenever a multiplication produces bits at or above $2^{448}$, folding the upper limb back down requires only shifts and additions rather than general big-integer division—and splitting 448 bits into two symmetric 224-bit halves pairs naturally with Karatsuba multiplication:

```python
# Reduce z >= 0 modulo p = 2^448 - 2^224 - 1 using 2^448 == 2^224 + 1 (mod p)
while z >= (1 << 448):
    z = (z & ((1 << 448) - 1)) + (z >> 448) + ((z >> 448) << 224)
if z >= P:
    z -= P
```

Hamburg also chose 448 bits as a "Goldilocks" size: large enough to give generous headroom beyond 256-bit and 384-bit curves, yet compact enough to map cleanly onto 64-bit and SIMD word widths.

On the curve side, Ed448 is an untwisted Edwards curve, $x^2 + y^2 = 1 + d x^2 y^2 \pmod p$ with $d = -39081$. Because $d$ is non-square modulo $p$, the unified point-addition formula has **no exceptional inputs**: the exact same arithmetic handles adding two distinct points, doubling a point, and adding the neutral point $(0, 1)$, which eliminates entire classes of branch-based side channels.

## Why it matters

- **Implementation safety beats marginal key size.** As Cook emphasizes, cryptography is broken far more often by subtle implementation bugs than by raw mathematical breakthroughs. Complete Edwards addition formulas remove the point-at-infinity and doubling special cases that trip up Weierstrass curve implementations.
- **Mind the cofactor of 4.** Hacker News commenters highlighted a crucial trade-off: unlike prime-order NIST curves (cofactor 1), Ed448 has a cofactor of $h = 4$. Protocols that skip cofactor clearing or subgroup checks can leak low bits of secret scalars via small-order torsion points, echoing Monero's 2017 Ed25519 cofactor-8 vulnerability.
- **Ecosystem support lags theory.** Several practitioners noted that despite being standardized in FIPS 186-5 and RFC 8032, Ed448 still lacks support in OpenSSH servers, Let's Encrypt, major browsers, and WireGuard, limiting where developers can deploy it today.

In the mini project below, you will implement Ed448's Goldilocks shift-add modular reduction, complete Edwards curve addition, projective scalar multiplication, cofactor-4 clearing against torsion-point attacks, and a Diffie-Hellman key exchange using the real RFC 8032 curve parameters.

## Sources

- John D. Cook, *Ed448 – Goldilocks and Elliptic Curve Cryptography*: https://www.johndcook.com/blog/2026/12/06/ed448/
- Hacker News discussion: https://news.ycombinator.com/item?id=50788503
- RFC 8032, *Edwards-Curve Digital Signature Algorithm (EdDSA)*: https://www.rfc-editor.org/rfc/rfc8032.txt
