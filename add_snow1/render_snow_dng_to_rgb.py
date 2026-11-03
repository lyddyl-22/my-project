"""Render snow DNG files with the supplied OpenCV source-match ISP."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, required=True, help="Folder containing sceneXXXX/vis_raw_snow_raw.dng.")
    parser.add_argument("--output-root", type=Path, required=True, help="Folder for RGB PNG files and reports.")
    parser.add_argument("--isp-root", type=Path, required=True, help="Folder containing render_bayer_dng.py.")
    parser.add_argument("--exposure-ev", type=float, default=0.0)
    parser.add_argument("--tone-map", choices=("none", "filmic"), default="none")
    parser.add_argument(
        "--require-dng-color",
        action="store_true",
        help="Fail if a snow DNG still falls back to identity camera RGB.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    renderer = args.isp_root / "render_bayer_dng.py"
    if not renderer.is_file():
        raise FileNotFoundError(f"Cannot find ISP renderer: {renderer}")

    input_paths = sorted(args.input_root.glob("scene*/vis_raw_snow_raw.dng"))
    if not input_paths:
        raise FileNotFoundError(f"No snow DNG files found under {args.input_root}")

    for input_path in input_paths:
        scene = input_path.parent.name
        output_path = args.output_root / scene / "vis_raw_snow_opencv_source_match.png"
        report_path = output_path.with_suffix(".json")
        if output_path.exists() or report_path.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {output_path}")
        command = [
            sys.executable,
            str(renderer),
            "--input",
            str(input_path),
            "--output",
            str(output_path),
            "--report",
            str(report_path),
            "--exposure-ev",
            str(args.exposure_ev),
            "--tone-map",
            args.tone_map,
        ]
        subprocess.run(command, check=True, cwd=args.isp_root)
        if args.require_dng_color:
            report = json.loads(report_path.read_text(encoding="utf-8"))
            if not report.get("has_dng_color_matrix", False):
                raise RuntimeError(
                    f"Renderer used identity camera RGB for {input_path}; "
                    "supply --color-profile or --reference-root to add_snow_to_dng.py."
                )


if __name__ == "__main__":
    main()
