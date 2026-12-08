# Build an implicit-Euler spring-mass cloth solver with iterative energy minimization

## Goal

You'll implement the core optimization loop behind implicit-Euler cloth simulation in `cloth_solver.py`: the incremental potential energy $E(x)$, its gradient, an iterative solver with a per-vertex preconditioner, and an interleaved penetration-truncation safeguard that keeps vertices above a floor plane.

Check your work with:

```
python3 -m unittest discover tests -v
```

## Steps

### Step 1: Compute the incremental potential energy
Implement `incremental_potential(x, x_tilde, springs, mass, dt)`.
- `x` and `x_tilde` are lists of floats (1D vertex positions, length `n`).
- `springs` is a list of `(i, j, rest_len, stiffness)` tuples.
- Return the scalar energy:
  - Inertial term: `0.5 * mass / (dt ** 2) * sum((x[i] - x_tilde[i]) ** 2 for i in range(n))`
  - Elastic term: `sum(0.5 * k * (abs(x[i] - x[j]) - L) ** 2 for i, j, L, k in springs)`

> Hint: use `abs(x[i] - x[j])` for the current spring length.

### Step 2: Compute the energy gradient
Implement `energy_gradient(x, x_tilde, springs, mass, dt)`.
- Return a list of `n` floats giving $\partial E / \partial x_i$.
- Inertial gradient for vertex `i`: `(mass / (dt ** 2)) * (x[i] - x_tilde[i])`.
- For each spring `(i, j, L, k)`: let `diff = x[i] - x[j]`, `dist = abs(diff)`. If `dist > 1e-12`, the force magnitude is `k * (dist - L)` and direction is `sign = 1.0 if diff >= 0 else -1.0`; add `k * (dist - L) * sign` to `grad[i]` and subtract it from `grad[j]`.

> Hint: you can double-check your analytical gradient against finite differences `(E(x + eps) - E(x - eps)) / (2 * eps)`.

### Step 3: Interleave penetration truncation
Implement `truncate_penetration(x, step, floor_y=0.0)`.
- Given current positions `x` and a proposed update `step` (so the candidate position is `x[i] + step[i]`), clamp any vertex that would fall below `floor_y` so its new position is `max(floor_y, x[i] + step[i])`.
- Return the new position list without mutating `x`.

> Hint: `[max(floor_y, xi + si) for xi, si in zip(x, step)]`.

### Step 4: Run the preconditioned iterative solver
Implement `solve_step(x0, x_tilde, springs, mass, dt, iters=30, floor_y=0.0, pinned=())`.
- `pinned` is a collection of vertex indices that must not move (keep their step = `0.0`).
- Compute a diagonal preconditioner `diag[i] = mass / (dt ** 2) + sum(k for every spring touching i)` (this is the diagonal of the Hessian — the classical analogue of NeDO's learned per-vertex update scaling).
- For `iters` iterations:
  1. Compute `g = energy_gradient(x, x_tilde, springs, mass, dt)`.
  2. Set `step[i] = 0.0` if `i in pinned` else `-0.5 * g[i] / diag[i]`.
  3. Update `x = truncate_penetration(x, step, floor_y=floor_y)` (keeping pinned vertices fixed at `x0[i]`).
- Return `(x, energies)` where `energies` is the list of `incremental_potential` values after each iteration.

> Hint: the damping factor `0.5` keeps diagonal Jacobi updates unconditionally stable even for very stiff springs.

## Stretch goals
- Compare convergence speed of plain gradient descent (`step = -lr * g`) vs. diagonal preconditioning as you increase spring stiffness `k` by 100x.
- Extend vertex positions from 1D floats to 2D `(x, y)` points and simulate a hanging chain falling onto a floor.
