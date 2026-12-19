"""Plot the measured per-process CLI time for each target on one ARM64 host."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "experiments/phase-4/linux-arm64.json"
FIGURE = ROOT / "docs/media/timings.svg"


def render(data):
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="370" viewBox="0 0 1120 370" role="img">',
        '<title>Elapsed audit time on Linux ARM64, excluding warmups</title>',
        '<rect width="1120" height="370" rx="16" fill="#f5f7fd"/>',
        '<g font-family="Arial, Helvetica, sans-serif" fill="#15253f">',
    ]

    def label(x, y, value, size=17, bold=400, anchor="start"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{bold}" '
                   f'text-anchor="{anchor}">{value}</text>')

    label(26, 42, "CLI audit time (ms)", 25, 700)
    label(26, 72, "Linux ARM64 host   /   Two ELF files per process")
    for tick in [3.5, 4.0, 4.5, 5.0, 5.5]:
        y = 286 - (tick - 3.5) * 90
        label(55, y + 6, f"{tick:.1f}", anchor="end")
        svg.append(f'<path d="M68 {y}H672" stroke="#cdd5e7" stroke-width="1.4"/>')
    for n in [1, 10, 20, 30, 40]:
        label(76 + (n - 1) * 15, 313, n, anchor="middle")
    label(370, 346, "Measured run per target", anchor="middle")
    for x, name in [(720, "Target"), (884, "Median"), (1000, "P95")]:
        label(x, 123, name, 19, 700)
    for i, (key, color) in enumerate([("amd64", "#4b51b3"), ("arm64", "#007765")]):
        record = data["targets"][key]
        points = [(76 + n * 15, 286 - (row["ns"] / 1e6 - 3.5) * 90)
                  for n, row in enumerate(record["samples"])]
        if data["runtime_arch"] != "arm64" or len(points) != 40 or any(
                not 106 <= y <= 286 for _, y in points):
            raise ValueError("Review figure limits for the new dataset")
        vertices = " ".join(f"{x},{y:.2f}" for x, y in points)
        svg.append(f'<polyline points="{vertices}" fill="none" stroke="{color}" stroke-width="2"/>')
        row_y = 171 + i * 51
        for x, y in points + [(729, row_y - 6)]:
            radius = 7 if x == 729 else 3
            if i == 0:
                svg.append(f'<circle cx="{x}" cy="{y:.2f}" r="{radius}" fill="{color}"/>')
            else:
                svg.append(f'<rect x="{x-radius}" y="{y-radius:.2f}" width="{2*radius}" '
                           f'height="{2*radius}" fill="{color}"/>')
        label(749, row_y, key.upper(), 19, 700)
        for x, field in [(884, "median_ns"), (1000, "p95_ns")]:
            label(x, row_y, f'{record["summary"][field] / 1e6:.3f}', 20)
    label(720, 282, "40 runs per target, 2 warmups excluded")
    label(720, 311, "Target sizes differ. Reports use tmpfs.")
    return "\n".join(svg + ["</g>", "</svg>", ""])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = render(json.loads(DATA.read_bytes())).encode()
    if args.check:
        if FIGURE.read_bytes() != expected:
            raise SystemExit("Regenerate with python3 -I tools/readme_chart.py")
    else:
        FIGURE.write_bytes(expected)
