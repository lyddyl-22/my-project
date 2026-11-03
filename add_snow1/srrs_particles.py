"""Particle-level SRRS snow synthesis with bounded visible flake sizes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class ParticleTier:
    name: str
    size_range: tuple[int, int]
    opacity_range: tuple[float, float]
    blur_sigma_range: tuple[float, float]
    target_coverage: float
    spacing: int
    source: str


DEFAULT_TIERS = (
    ParticleTier("near", (9, 11), (0.40, 0.65), (0.70, 1.10), 0.014, 4, "big"),
    ParticleTier("mid", (6, 10), (0.55, 0.80), (0.30, 0.70), 0.020, 3, "mixed"),
    ParticleTier("far", (2, 5), (0.75, 0.95), (0.00, 0.30), 0.020, 2, "small"),
)


def _trim_patch(alpha: np.ndarray, threshold: float = 0.01) -> np.ndarray | None:
    ys, xs = np.nonzero(alpha > threshold)
    if xs.size == 0:
        return None
    return alpha[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]


def extract_particle_templates(
    mask_paths: list[Path], threshold: float = 0.05, min_area: int = 2
) -> list[np.ndarray]:
    templates: list[np.ndarray] = []
    halo_kernel = np.ones((3, 3), dtype=np.uint8)
    for path in mask_paths:
        mask = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if mask is None:
            raise RuntimeError(f"Could not read SRRS mask: {path}")
        alpha = mask.astype(np.float32) / 255.0
        binary = (alpha > threshold).astype(np.uint8)
        count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
        for label in range(1, count):
            area = int(stats[label, cv2.CC_STAT_AREA])
            if area < min_area:
                continue
            x = int(stats[label, cv2.CC_STAT_LEFT])
            y = int(stats[label, cv2.CC_STAT_TOP])
            width = int(stats[label, cv2.CC_STAT_WIDTH])
            height = int(stats[label, cv2.CC_STAT_HEIGHT])
            component = (labels == label).astype(np.uint8)
            support = cv2.dilate(component, halo_kernel, iterations=1)
            x0 = max(0, x - 1)
            y0 = max(0, y - 1)
            x1 = min(alpha.shape[1], x + width + 1)
            y1 = min(alpha.shape[0], y + height + 1)
            patch = alpha[y0:y1, x0:x1] * support[y0:y1, x0:x1]
            patch = _trim_patch(patch)
            if patch is not None and float(patch.max()) > threshold:
                templates.append(patch.astype(np.float32))
    if not templates:
        names = ", ".join(path.name for path in mask_paths)
        raise RuntimeError(f"No usable snow particles extracted from: {names}")
    return templates


def _visible_bbox(alpha: np.ndarray, threshold: float) -> tuple[int, int]:
    ys, xs = np.nonzero(alpha > threshold)
    if xs.size == 0:
        return 0, 0
    return int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)


def _resize_to_visible_size(
    patch: np.ndarray, target_size: int, threshold: float
) -> np.ndarray | None:
    width, height = _visible_bbox(patch, threshold)
    if width == 0 or height == 0:
        return None
    scale = target_size / max(width, height)
    output_width = max(1, int(round(patch.shape[1] * scale)))
    output_height = max(1, int(round(patch.shape[0] * scale)))
    interpolation = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
    resized = cv2.resize(
        patch, (output_width, output_height), interpolation=interpolation
    ).astype(np.float32)
    return np.clip(resized, 0.0, 1.0)


def prepare_particle(
    template: np.ndarray,
    tier: ParticleTier,
    rng: np.random.Generator,
    visible_threshold: float,
) -> np.ndarray | None:
    target_size = int(rng.integers(tier.size_range[0], tier.size_range[1] + 1))
    patch = _resize_to_visible_size(template, target_size, 0.05)
    if patch is None:
        return None
    opacity = float(rng.uniform(*tier.opacity_range))
    patch *= opacity
    sigma = float(rng.uniform(*tier.blur_sigma_range))
    if sigma > 0.0:
        padding = max(1, int(np.ceil(3.0 * sigma)))
        patch = cv2.copyMakeBorder(
            patch, padding, padding, padding, padding, cv2.BORDER_CONSTANT, value=0
        )
        patch = cv2.GaussianBlur(
            patch,
            (0, 0),
            sigmaX=sigma,
            sigmaY=sigma,
            borderType=cv2.BORDER_CONSTANT,
        )
    width, height = _visible_bbox(patch, visible_threshold)
    if width == 0 or height == 0:
        return None
    if width > tier.size_range[1] or height > tier.size_range[1]:
        patch = _resize_to_visible_size(patch, tier.size_range[1], visible_threshold)
        if patch is None:
            return None
    return _trim_patch(np.clip(patch, 0.0, 1.0))


def _place_tier(
    canvas: np.ndarray,
    blocked: np.ndarray,
    templates: list[np.ndarray],
    tier: ParticleTier,
    rng: np.random.Generator,
    visible_threshold: float,
    density_field: np.ndarray,
) -> dict[str, object]:
    height, width = canvas.shape
    target_pixels = int(np.ceil(tier.target_coverage * canvas.size))
    visible_pixels = 0
    placed = 0
    attempts = 0
    max_attempts = max(20_000, target_pixels * 20)

    while visible_pixels < target_pixels and attempts < max_attempts:
        attempts += 1
        template = templates[int(rng.integers(len(templates)))]
        particle = prepare_particle(template, tier, rng, visible_threshold)
        if particle is None:
            continue
        particle_height, particle_width = particle.shape
        if particle_height > height or particle_width > width:
            continue
        x = int(rng.integers(0, width - particle_width + 1))
        y = int(rng.integers(0, height - particle_height + 1))
        center_x = min(width - 1, x + particle_width // 2)
        center_y = min(height - 1, y + particle_height // 2)
        if float(rng.random()) > float(density_field[center_y, center_x]):
            continue
        visible = particle > visible_threshold
        count = int(visible.sum())
        if count == 0:
            continue
        if np.any(blocked[y : y + particle_height, x : x + particle_width] & visible):
            continue
        region = canvas[y : y + particle_height, x : x + particle_width]
        np.maximum(region, particle, out=region)
        padding = tier.spacing
        padded = cv2.copyMakeBorder(
            visible.astype(np.uint8),
            padding,
            padding,
            padding,
            padding,
            cv2.BORDER_CONSTANT,
            value=0,
        )
        kernel = np.ones((2 * padding + 1, 2 * padding + 1), dtype=np.uint8)
        padded = cv2.dilate(padded, kernel, iterations=1).astype(bool)
        x0 = max(0, x - padding)
        y0 = max(0, y - padding)
        x1 = min(width, x + particle_width + padding)
        y1 = min(height, y + particle_height + padding)
        patch_x0 = x0 - (x - padding)
        patch_y0 = y0 - (y - padding)
        patch_x1 = patch_x0 + (x1 - x0)
        patch_y1 = patch_y0 + (y1 - y0)
        blocked[y0:y1, x0:x1] |= padded[patch_y0:patch_y1, patch_x0:patch_x1]
        visible_pixels += count
        placed += 1

    if visible_pixels < target_pixels:
        raise RuntimeError(
            f"Could not place enough {tier.name} particles: "
            f"{visible_pixels}/{target_pixels} visible pixels after {attempts} attempts"
        )
    return {
        "name": tier.name,
        "source": tier.source,
        "size_range_pixels": list(tier.size_range),
        "opacity_range": list(tier.opacity_range),
        "blur_sigma_range_pixels": list(tier.blur_sigma_range),
        "spacing_pixels": tier.spacing,
        "target_coverage": tier.target_coverage,
        "realized_pre_cfa_coverage": float(visible_pixels / canvas.size),
        "particle_count": placed,
        "placement_attempts": attempts,
    }


def synthesize_particle_alpha(
    shape: tuple[int, int],
    small_mask_paths: list[Path],
    big_mask_paths: list[Path],
    rng: np.random.Generator,
    visible_threshold: float = 0.10,
    tiers: tuple[ParticleTier, ...] = DEFAULT_TIERS,
) -> tuple[np.ndarray, list[dict[str, object]], dict[str, int]]:
    small_templates = extract_particle_templates(small_mask_paths)
    big_templates = extract_particle_templates(big_mask_paths)
    mixed_templates = small_templates + big_templates
    template_sets = {
        "small": small_templates,
        "big": big_templates,
        "mixed": mixed_templates,
    }
    canvas = np.zeros(shape, dtype=np.float32)
    blocked = np.zeros(shape, dtype=bool)
    coarse_height = max(3, int(np.ceil(shape[0] / 96)))
    coarse_width = max(3, int(np.ceil(shape[1] / 96)))
    coarse_density = rng.random((coarse_height, coarse_width), dtype=np.float32)
    density_field = cv2.resize(
        coarse_density, (shape[1], shape[0]), interpolation=cv2.INTER_CUBIC
    )
    density_field = cv2.GaussianBlur(
        density_field, (0, 0), sigmaX=32.0, sigmaY=32.0
    )
    density_field -= float(density_field.min())
    density_field /= max(float(density_field.max()), 1e-6)
    density_field = 0.30 + 0.70 * density_field
    tier_reports: list[dict[str, object]] = []
    for tier in tiers:
        tier_reports.append(
            _place_tier(
                canvas,
                blocked,
                template_sets[tier.source],
                tier,
                rng,
                visible_threshold,
                density_field,
            )
        )
    return (
        canvas,
        tier_reports,
        {
            "small": len(small_templates),
            "big": len(big_templates),
            "mixed": len(mixed_templates),
        },
    )
