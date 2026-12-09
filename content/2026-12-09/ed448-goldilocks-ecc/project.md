# Implement Ed448 Goldilocks field and curve arithmetic

## Goal

You will implement the core finite-field and elliptic-curve arithmetic behind Ed448 using the real RFC 8032 parameters. Starting from the Goldilocks prime identity $2^{448} \equiv 2^{224} + 1 \pmod p$, you'll build complete Edwards point addition, projective scalar multiplication, cofactor-4 defense against torsion points, and a working Diffie-Hellman exchange.

Work in `ed448.py` (the curve constants `P`, `D`, `L`, `BASE_POINT`, and `IDENTITY` are provided in `curve_params.py`). Check your work with:

```
python3 -m unittest discover tests -v
```

## Steps

### Step 1: Implement Goldilocks prime reduction and inversion
Implement `goldilocks_reduce(z)` and `mod_inv(a)` in `ed448.py` without using `% P` inside `goldilocks_reduce`'s main fold:
- For `z < 0`, fold `-z` and subtract from `P` (returning `0` if divisible by `P`).
- While `z >= (1 << 448)`, split `lo = z & ((1 << 448) - 1)` and `hi = z >> 448`, and replace `z` with `lo + hi + (hi << 224)`.
- Subtract `P` once if `z >= P` and return `z`.
- In `mod_inv(a)`: raise `ZeroDivisionError` if `goldilocks_reduce(a) == 0`; otherwise use Fermat's little theorem `pow(goldilocks_reduce(a), P - 2, P)`.

> Hint: Because `2 * P > 2^448`, once `z < 2^448` at most one subtraction of `P` is needed to canonicalize into `[0, P)`.

### Step 2: Implement complete Edwards curve addition
Implement `is_on_curve(pt)` and `point_add(p1, p2)` for the untwisted Edwards curve $x^2 + y^2 \equiv 1 + D x^2 y^2 \pmod P$:
- Use `goldilocks_reduce` for field arithmetic.
- In `point_add((x1, y1), (x2, y2))`, implement the unified affine formula:
  - `t = goldilocks_reduce(D * x1 * x2 * y1 * y2)`
  - `x3 = goldilocks_reduce(x1 * y2 + y1 * x2) * mod_inv(1 + t)`
  - `y3 = goldilocks_reduce(y1 * y2 - x1 * x2) * mod_inv(1 - t)`
  - Reduce both coordinates with `goldilocks_reduce`. Notice this works identically whether `p1 == p2`, `p1 == IDENTITY`, or `p1 == -p2`.

> Hint: For `y1 * y2 - x1 * x2`, `goldilocks_reduce` handles negative integers too, so you do not need any extra branch.

### Step 3: Implement fast projective scalar multiplication
Implement `scalar_mult(k, pt)` using projective coordinates `(X, Y, Z)` (so you perform only one `mod_inv` at the very end instead of one per bit!):
- Raise `ValueError` if `k < 0`.
- Initialize `acc = (0, 1, 1)` (the identity) and `addend = (pt[0], pt[1], 1)`.
- While `k > 0`: if `k & 1`, set `acc = _proj_add(acc, addend)`; then double `addend = _proj_add(addend, addend)` and shift `k >>= 1`.
- Convert `acc = (X, Y, Z)` back to affine `(X * inv % P, Y * inv % P)` using `mod_inv(Z)`.

> Hint: In `_proj_add((X1, Y1, Z1), (X2, Y2, Z2))`, compute `A = Z1*Z2`, `B = A^2`, `C = X1*X2`, `D_ = Y1*Y2`, `E = D*C*D_`, `F = B - E`, `G = B + E`, `H = (X1 + Y1)*(X2 + Y2)`, then `X3 = A*F*(H - C - D_)`, `Y3 = A*G*(D_ - C)`, `Z3 = F*G` (reducing with `goldilocks_reduce`).

### Step 4: Clear cofactor 4 and validate the prime subgroup
Ed448 has cofactor `4`, which means the curve contains small-order torsion points such as `(0, P - 1)` (order 2) and `(1, 0)` (order 4). Implement:
- `clear_cofactor(pt)`: return `scalar_mult(4, pt)`.
- `is_in_prime_subgroup(pt)`: return `True` iff `is_on_curve(pt)`, `pt != IDENTITY`, and `scalar_mult(L, pt) == IDENTITY`.

> Hint: Multiplying any curve point by 4 kills every order-2 and order-4 torsion component because `4 * T == IDENTITY`.

### Step 5: Clamp scalars and run Diffie-Hellman key exchange
Implement `clamp_scalar(secret_bytes)` and `shared_secret(secret_bytes, peer_pub)`:
- `clamp_scalar` expects 56 bytes (`len == 56`, representing a 448-bit scalar): decode as little-endian, clear the 2 least-significant bits (`k &= ~3`), and set bit 447 (`k |= 1 << 447`) so the scalar is divisible by the cofactor `4` and has fixed bit length.
- `public_key(secret_bytes)` (already provided or implemented alongside) returns `scalar_mult(clamp_scalar(secret_bytes), BASE_POINT)`.
- `shared_secret(secret_bytes, peer_pub)` must:
  1. Check `is_on_curve(peer_pub)` (raise `ValueError` if not).
  2. Multiply `peer_pub` by the clamped scalar and clear any residual torsion by checking that the resulting shared point is not `IDENTITY` (raise `ValueError` if `peer_pub` is a low-order torsion point!).
  3. Return the resulting `(x, y)` point.

> Hint: Because `clamp_scalar` clears the lowest 2 bits, `k` is already a multiple of 4—if `peer_pub` was a pure torsion point like `(1, 0)`, `scalar_mult(k, peer_pub)` collapses to `IDENTITY`, letting you catch and reject small-subgroup attacks.

## Stretch goals
- Implement RFC 8032 57-byte point compression (`encode_point`) and decompression (`decode_point` using $x \equiv (u/v)^{(p+1)/4} \pmod p$).
- Add pure-Ed448 signing and verification using Python's built-in `hashlib.shake_256`.
- Benchmark `goldilocks_reduce` vs. naive `% P` or implement 224-bit Karatsuba multiplication.
