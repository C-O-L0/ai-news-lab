# NeDO: a 110K-parameter learned iterative solver that simulates cloth faster than real time

Cloth simulation has been stuck in a classic trade-off for twenty years: traditional implicit physics solvers (like Newton's method or Vertex Block Descent) are physically reliable but slow on high-resolution meshes, while one-shot neural simulators are fast but drift, cannot be iterated to convergence, and accumulate hundreds of ugly cloth intersections. **Neural Deformable Optimizer (NeDO)** bridges the gap by learning the *iterative update step* inside an ordinary physics optimization loop.

## What happened

Released by Jingyu Zhou, Chenyang Zhou, Junjie Cao, Miles Macklin, and Anka He Chen, NeDO is a ~110K-parameter graph network trained completely unsupervised in under two hours on a single RTX 4090 using just 15 single-layer garment assets and 56 human motion sequences. Within 48 hours of release, developers had already ported the solver to WebGPU/Three.js (running interactive dress-cutting in a browser tab), pure Rust + Vulkan, Blender, and even a Snapchat Lens simulating 750-tetrahedra soft bodies at 30 fps on a phone.

## How it works

In implicit Euler simulation, advancing a deformable mesh from frame $t$ to $t+1$ is formulated as minimizing an **incremental potential** $E(x)$ over all vertex positions $x$:

$$E(x) = \frac{1}{2 h^2} \| M^{1/2} (x - \tilde{x}) \|^2 + U(x)$$

Here $\tilde{x}$ is the inertial prediction (where vertices would go under gravity and velocity alone), $h$ is the timestep, $M$ is the mass matrix, and $U(x)$ is the elastic potential energy (stretching, bending, and contact).

Instead of predicting the final positions $x$ in one black-box forward pass, NeDO acts as a **learned iterative optimizer**:

1. Compute the exact physics gradient $\nabla E(x_k)$ at the current iterate $x_k$.
2. Feed the local mesh state and gradient into a tiny graph network, which outputs a preconditioned update step $\Delta x_k$.
3. Apply the update — and interleave exact numerical safeguards like **penetration truncation** (clamping any move that would cross a barrier) right inside the loop.
4. Repeat for as many iterations as your time budget allows.

Because the incremental potential $E(x)$ itself is the training loss, NeDO needs no teacher solver and no ground-truth simulation dataset. And because every iterate is a normal optimization state, more iterations always buy more accuracy — reaching residuals two orders of magnitude lower than Vertex Block Descent and four orders lower than Newton in the same wall-clock time on a 45K-triangle two-layer outfit.

## Why it matters

- **Hybrid physics + ML beats pure end-to-end.** Keeping the exact physics energy $E(x)$ and collision constraints in the loop gives you zero-intersection guarantees and generalization to unseen multi-layer garments, volumetric soft bodies, and even robotic manipulation without retraining.
- **Tiny models can be huge wins.** At ~110K parameters, the network fits comfortably in GPU cache and runs in WebGPU or mobile shaders.
- **Anytime convergence.** Like a classical solver, you can dial iterations down for 60 fps games or dial them up for film-grade accuracy.

In the mini project below, you'll build the exact implicit-Euler incremental potential for a 1D/2D spring-mass chain in pure Python, implement both plain gradient descent and a diagonal-preconditioned iterative solver (the classical cousin of NeDO's learned preconditioner), and add a floor penetration-truncation step.

## Sources

- NeDO project page: https://zhoujingyu.com/nedo/
- Hacker News discussion: https://news.ycombinator.com/item?id=50803387
