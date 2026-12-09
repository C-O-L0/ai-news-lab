"""Ed448 Goldilocks field arithmetic, complete Edwards curve ops, and cofactor-safe DH."""
from __future__ import annotations

from curve_params import BASE_POINT, D, IDENTITY, L, P

MASK_448 = (1 << 448) - 1
Point = tuple[int, int]


def goldilocks_reduce(z: int) -> int:
    """Reduce z modulo P = 2^448 - 2^224 - 1 using 2^448 == 2^224 + 1 (mod P)."""
    if z < 0:
        r = goldilocks_reduce(-z)
        return 0 if r == 0 else P - r
    while z >= (1 << 448):
        lo = z & MASK_448
        hi = z >> 448
        z = lo + hi + (hi << 224)
    if z >= P:
        z -= P
    return z


def mod_inv(a: int) -> int:
    """Multiplicative inverse modulo P via Fermat's little theorem."""
    r = goldilocks_reduce(a)
    if r == 0:
        raise ZeroDivisionError("cannot invert zero mod P")
    return pow(r, P - 2, P)


def is_on_curve(pt: Point) -> bool:
    """Check x^2 + y^2 == 1 + D * x^2 * y^2 (mod P) with canonical coordinates."""
    x, y = pt
    if not (0 <= x < P and 0 <= y < P):
        return False
    x2 = goldilocks_reduce(x * x)
    y2 = goldilocks_reduce(y * y)
    lhs = goldilocks_reduce(x2 + y2)
    rhs = goldilocks_reduce(1 + goldilocks_reduce(D * goldilocks_reduce(x2 * y2)))
    return lhs == rhs


def point_add(p1: Point, p2: Point) -> Point:
    """Complete untwisted Edwards curve addition (works for doubling and identity)."""
    x1, y1 = p1
    x2, y2 = p2
    t = goldilocks_reduce(D * goldilocks_reduce(x1 * x2) * goldilocks_reduce(y1 * y2))
    x3 = goldilocks_reduce(goldilocks_reduce(x1 * y2 + y1 * x2) * mod_inv(1 + t))
    y3 = goldilocks_reduce(goldilocks_reduce(y1 * y2 - x1 * x2) * mod_inv(1 - t))
    return (x3, y3)


def _proj_add(p1: tuple[int, int, int], p2: tuple[int, int, int]) -> tuple[int, int, int]:
    X1, Y1, Z1 = p1
    X2, Y2, Z2 = p2
    A = goldilocks_reduce(Z1 * Z2)
    B = goldilocks_reduce(A * A)
    C = goldilocks_reduce(X1 * X2)
    D_ = goldilocks_reduce(Y1 * Y2)
    E = goldilocks_reduce(D * goldilocks_reduce(C * D_))
    F = goldilocks_reduce(B - E)
    G = goldilocks_reduce(B + E)
    H = goldilocks_reduce((X1 + Y1) * (X2 + Y2))
    X3 = goldilocks_reduce(A * goldilocks_reduce(F * (H - C - D_)))
    Y3 = goldilocks_reduce(A * goldilocks_reduce(G * (D_ - C)))
    Z3 = goldilocks_reduce(F * G)
    return (X3, Y3, Z3)


def scalar_mult(k: int, pt: Point) -> Point:
    """Compute k * pt using projective complete addition and one inversion."""
    if k < 0:
        raise ValueError("scalar k must be non-negative")
    acc = (0, 1, 1)
    addend = (pt[0], pt[1], 1)
    while k:
        if k & 1:
            acc = _proj_add(acc, addend)
        addend = _proj_add(addend, addend)
        k >>= 1
    inv_z = mod_inv(acc[2])
    return (goldilocks_reduce(acc[0] * inv_z), goldilocks_reduce(acc[1] * inv_z))


def clear_cofactor(pt: Point) -> Point:
    """Multiply by cofactor 4 to annihilate small-order torsion components."""
    return scalar_mult(4, pt)


def is_in_prime_subgroup(pt: Point) -> bool:
    """Return True iff pt is a non-identity point of prime order L."""
    return pt != IDENTITY and is_on_curve(pt) and scalar_mult(L, pt) == IDENTITY


def clamp_scalar(secret_bytes: bytes) -> int:
    """Decode a 56-byte secret scalar, clearing cofactor bits and setting bit 447."""
    if len(secret_bytes) != 56:
        raise ValueError("expected 56-byte scalar")
    k = int.from_bytes(secret_bytes, "little")
    k &= ~3
    k |= 1 << 447
    return k


def public_key(secret_bytes: bytes) -> Point:
    """Derive a public key point from a 56-byte secret scalar."""
    return scalar_mult(clamp_scalar(secret_bytes), BASE_POINT)


def shared_secret(secret_bytes: bytes, peer_pub: Point) -> Point:
    """Compute a cofactor-safe Diffie-Hellman shared point, rejecting torsion keys."""
    if not is_on_curve(peer_pub):
        raise ValueError("peer public key is not on Ed448 curve")
    shared = scalar_mult(clamp_scalar(secret_bytes), peer_pub)
    if shared == IDENTITY:
        raise ValueError("peer public key collapsed to identity (small-subgroup point)")
    return shared
