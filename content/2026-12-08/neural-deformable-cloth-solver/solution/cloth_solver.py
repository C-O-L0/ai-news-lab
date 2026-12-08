"""Implicit-Euler spring-mass incremental potential and iterative solver."""


def incremental_potential(x, x_tilde, springs, mass, dt):
    """Return E(x) = inertial energy + elastic spring energy."""
    inv_dt2 = mass / (dt * dt)
    inertial = 0.5 * inv_dt2 * sum((xi - xt) ** 2 for xi, xt in zip(x, x_tilde))
    elastic = sum(0.5 * k * (abs(x[i] - x[j]) - rest) ** 2 for i, j, rest, k in springs)
    return inertial + elastic


def energy_gradient(x, x_tilde, springs, mass, dt):
    """Return dE/dx as a list of floats."""
    inv_dt2 = mass / (dt * dt)
    grad = [inv_dt2 * (xi - xt) for xi, xt in zip(x, x_tilde)]
    for i, j, rest, k in springs:
        diff = x[i] - x[j]
        dist = abs(diff)
        if dist > 1e-12:
            sign = 1.0 if diff >= 0 else -1.0
            f = k * (dist - rest) * sign
            grad[i] += f
            grad[j] -= f
    return grad


def truncate_penetration(x, step, floor_y=0.0):
    """Apply step and clamp any vertex that would penetrate below floor_y."""
    return [max(floor_y, xi + si) for xi, si in zip(x, step)]


def solve_step(x0, x_tilde, springs, mass, dt, iters=30, floor_y=0.0, pinned=()):
    """Iteratively minimize incremental potential with diagonal preconditioning and floor clamping."""
    pinned_set = set(pinned)
    inv_dt2 = mass / (dt * dt)
    diag = [inv_dt2 for _ in x0]
    for i, j, _, k in springs:
        diag[i] += k
        diag[j] += k

    x = list(x0)
    energies = []
    for _ in range(iters):
        g = energy_gradient(x, x_tilde, springs, mass, dt)
        step = [0.0 if i in pinned_set else -0.5 * g[i] / diag[i] for i in range(len(x))]
        x = truncate_penetration(x, step, floor_y=floor_y)
        for i in pinned_set:
            x[i] = x0[i]
        energies.append(incremental_potential(x, x_tilde, springs, mass, dt))
    return x, energies
