import unittest

from curve_params import BASE_POINT, IDENTITY, L, P
from ed448 import (
    clamp_scalar, clear_cofactor, goldilocks_reduce, is_in_prime_subgroup,
    is_on_curve, mod_inv, point_add, public_key, scalar_mult, shared_secret,
)


class Step1GoldilocksField(unittest.TestCase):
    def test_goldilocks_reduce_identities(self):
        self.assertEqual(goldilocks_reduce(0), 0)
        self.assertEqual(goldilocks_reduce(P), 0)
        self.assertEqual(goldilocks_reduce(1 << 448), (1 << 224) + 1)
        self.assertEqual(goldilocks_reduce(-1), P - 1)
        big = ((1 << 448) - 5) * ((1 << 448) - 9)
        self.assertEqual(goldilocks_reduce(big), big % P)

    def test_mod_inv(self):
        a = (1 << 300) + 123456789
        inv = mod_inv(a)
        self.assertEqual(goldilocks_reduce(a * inv), 1)
        with self.assertRaises(ZeroDivisionError):
            mod_inv(P)


class Step2EdwardsAddition(unittest.TestCase):
    def test_base_and_identity_on_curve(self):
        self.assertTrue(is_on_curve(IDENTITY))
        self.assertTrue(is_on_curve(BASE_POINT))
        self.assertFalse(is_on_curve((1, 1)))
        self.assertFalse(is_on_curve((P, 1)))

    def test_complete_addition_laws(self):
        # Neutral element, doubling, commutativity, inverse
        self.assertEqual(point_add(BASE_POINT, IDENTITY), BASE_POINT)
        neg_b = ((P - BASE_POINT[0]) % P, BASE_POINT[1])
        self.assertEqual(point_add(BASE_POINT, neg_b), IDENTITY)
        b2 = point_add(BASE_POINT, BASE_POINT)
        b3 = point_add(b2, BASE_POINT)
        self.assertEqual(b3, point_add(BASE_POINT, b2))
        self.assertTrue(is_on_curve(b3))


class Step3ScalarMult(unittest.TestCase):
    def test_small_and_order_L(self):
        self.assertEqual(scalar_mult(0, BASE_POINT), IDENTITY)
        self.assertEqual(scalar_mult(1, BASE_POINT), BASE_POINT)
        self.assertEqual(scalar_mult(3, BASE_POINT), point_add(point_add(BASE_POINT, BASE_POINT), BASE_POINT))
        self.assertEqual(scalar_mult(L, BASE_POINT), IDENTITY)

    def test_negative_scalar_rejected(self):
        with self.assertRaises(ValueError):
            scalar_mult(-1, BASE_POINT)


class Step4CofactorAndTorsion(unittest.TestCase):
    def test_torsion_points_annihilated_and_rejected(self):
        order2 = (0, P - 1)
        order4 = (1, 0)
        for t in (order2, order4):
            self.assertTrue(is_on_curve(t))
            self.assertFalse(is_in_prime_subgroup(t))
            self.assertEqual(clear_cofactor(t), IDENTITY)

    def test_base_point_in_prime_subgroup(self):
        self.assertTrue(is_in_prime_subgroup(BASE_POINT))
        self.assertTrue(is_in_prime_subgroup(clear_cofactor(BASE_POINT)))


class Step5KeyExchange(unittest.TestCase):
    def test_clamp_scalar_bits(self):
        raw = bytes([0xFF] * 56)
        k = clamp_scalar(raw)
        self.assertEqual(k & 3, 0)
        self.assertEqual((k >> 447) & 1, 1)
        with self.assertRaises(ValueError):
            clamp_scalar(b"short")

    def test_diffie_hellman_agreement_and_torsion_defense(self):
        alice = bytes(range(56))
        bob = bytes(range(100, 156))
        pub_a = public_key(alice)
        pub_b = public_key(bob)
        self.assertEqual(shared_secret(alice, pub_b), shared_secret(bob, pub_a))

        # Small-subgroup torsion point must be rejected
        with self.assertRaises(ValueError):
            shared_secret(alice, (1, 0))
        with self.assertRaises(ValueError):
            shared_secret(alice, (123, 456))
