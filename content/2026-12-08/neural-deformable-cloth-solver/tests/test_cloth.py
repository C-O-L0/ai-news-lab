import unittest

from cloth_solver import (
    energy_gradient,
    incremental_potential,
    solve_step,
    truncate_penetration,
)


class Step1Potential(unittest.TestCase):
    def test_zero_at_rest(self):
        x = [0.0, 1.0]
        e = incremental_potential(x, x, [(0, 1, 1.0, 100.0)], mass=1.0, dt=0.1)
        self.assertAlmostEqual(e, 0.0)

    def test_stretched_spring_and_inertia(self):
        # inertial: 0.5 * 1 / 0.01 * (0 + 0.25) = 12.5
        # elastic:  0.5 * 10 * (1.5 - 1.0)^2 = 1.25
        e = incremental_potential([0.0, 1.5], [0.0, 1.0], [(0, 1, 1.0, 10.0)], mass=1.0, dt=0.1)
        self.assertAlmostEqual(e, 13.75)


class Step2Gradient(unittest.TestCase):
    def test_matches_finite_difference(self):
        x = [0.2, 1.7, 3.1]
        x_tilde = [0.1, 1.5, 2.9]
        springs = [(0, 1, 1.0, 50.0), (1, 2, 1.0, 80.0)]
        g = energy_gradient(x, x_tilde, springs, mass=1.0, dt=0.1)
        eps = 1e-6
        for i in range(len(x)):
            xp, xm = list(x), list(x)
            xp[i] += eps
            xm[i] -= eps
            fd = (
                incremental_potential(xp, x_tilde, springs, 1.0, 0.1)
                - incremental_potential(xm, x_tilde, springs, 1.0, 0.1)
            ) / (2 * eps)
            self.assertAlmostEqual(g[i], fd, places=5)


class Step3Penetration(unittest.TestCase):
    def test_clamps_to_floor_without_mutating(self):
        x = [1.0, 0.1]
        out = truncate_penetration(x, [-0.2, -0.5], floor_y=0.0)
        self.assertEqual(out, [0.8, 0.0])
        self.assertEqual(x, [1.0, 0.1])


class Step4Solver(unittest.TestCase):
    def test_reduces_energy_and_respects_floor_and_pins(self):
        x0 = [2.0, 1.0, 0.2]
        # Gravity pulls vertices down
        x_tilde = [1.5, 0.5, -0.8]
        springs = [(0, 1, 1.0, 200.0), (1, 2, 1.0, 200.0)]
        e0 = incremental_potential(x0, x_tilde, springs, mass=1.0, dt=0.1)
        x_final, energies = solve_step(x0, x_tilde, springs, mass=1.0, dt=0.1, iters=40, floor_y=0.0, pinned=[0])
        self.assertEqual(len(energies), 40)
        self.assertEqual(x_final[0], 2.0)  # pinned
        self.assertTrue(all(v >= 0.0 for v in x_final))  # zero penetration
        self.assertLess(energies[-1], e0)  # energy decreased


if __name__ == "__main__":
    unittest.main()
