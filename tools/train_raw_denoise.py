"""Train the bundled NDEX Bayer noise estimator on procedural scenes only.

Run from the repository root with CPU PyTorch 2.10.0 and NumPy 2.4.6.
This offline development script is independent of the application runtime.
"""
from pathlib import Path
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


def examples(batch, n):
    # Random intersecting edges, narrow strokes, fabric and multiscale texture
    # in noise-standard-deviation units. Pack the four sensor phases as planes.
    side = n * 2
    coord = torch.arange(side) - side / 2
    x, y = coord[None, None, None, :], coord[None, None, :, None]

    def rand(channels=1):
        return torch.rand(batch, channels, 1, 1)

    angles = rand(5) * 6.283185
    d = torch.cos(angles) * x + torch.sin(angles) * y + (rand(5) - .5) * side
    widths = .55 + 4 * rand(5)**2
    edges = torch.tanh(d / widths)
    strokes = torch.exp(-(d / widths)**2)
    patterns = torch.sin(d * (rand(5) * 1.25 + .1))
    kind = rand(5)
    shape = torch.where(kind < .55, edges, torch.where(kind < .87, strokes, patterns))
    features = F.pixel_unshuffle(shape, 2).reshape(batch, 5, 4, n, n)
    gains = (1 + .28 * torch.randn(batch, 5, 4, 1, 1)).clamp(.2, 1.8)
    clean = (features * gains * ((rand(5) - .5) * 32 * rand(5)**2).unsqueeze(2)).sum(1)
    for size in (5, 12, 24, 39):
        texture = F.interpolate(torch.randn(batch, 1, size, size), (side, side), mode="bicubic",
                                align_corners=False)
        clean += F.pixel_unshuffle(texture, 2) * (rand()**3 * 2.5)
    clean *= (rand() > .14)
    noise = torch.randn_like(clean) * (.75 + .5 * rand(4))
    data = clean + noise
    residual = data - F.avg_pool2d(data, 5, stride=1, padding=2, count_include_pad=False)
    return residual.clamp(-6, 6).contiguous(memory_format=torch.channels_last), noise


def main():
    torch.manual_seed(4207)
    torch.set_num_threads(4)
    layers = []
    for i in range(6):
        layers.append(nn.Conv2d(4 if i == 0 else 24, 4 if i == 5 else 24, 3, padding=1))
        if i < 5:
            layers.append(nn.ReLU())
    net = nn.Sequential(*layers).to(memory_format=torch.channels_last)
    opt = torch.optim.AdamW(net.parameters(), lr=.0015)
    steps = 4200
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps, eta_min=.00008)
    t = time.perf_counter()
    validation, target = examples(48, 32)
    for step in range(1, steps + 1):
        x, noise = examples(16, 28)
        error = (net(x) - noise)[:, :, 6:-6, 6:-6]
        loss = error.square().mean() + .2 * error.abs().mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        scheduler.step()
        if step % 300 == 0 or step == 1:
            with torch.no_grad():
                mse = (net(validation) - target)[:, :, 7:-7, 7:-7].square().mean()
            print(step, round(time.perf_counter()-t, 2), "validation MSE", round(mse.item(), 5), flush=True)
    params = {f"{key}{i}": getattr(layer, name).detach().numpy()
              for i, layer in enumerate(layers[::2]) for key, name in (("w", "weight"), ("b", "bias"))}
    np.savez(Path("ndex_raw") / "bayer_v1.npz", **params)


if __name__ == "__main__":
    main()
