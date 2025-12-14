import argparse
import json
import math
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle  # noqa: E402


Point = Tuple[float, float]


def normalize_description(text: str) -> str:
    """Remove simple LaTeX delimiters and extra backslashes to improve parsing."""
    cleaned = text.replace("\\(", "(").replace("\\)", ")")
    cleaned = cleaned.replace("$", "")
    cleaned = cleaned.replace("\\", "")
    return cleaned


def extract_points(text: str) -> List[Tuple[str, Point]]:
    """Extract labeled points like A(1,2) from text."""
    pattern = r"([A-Z])\s*\(\s*([-+]?\d*\.?\d+)\s*,\s*([-+]?\d*\.?\d+)\s*\)"
    out: List[Tuple[str, Point]] = []
    for label, x_str, y_str in re.findall(pattern, text):
        try:
            out.append((label, (float(x_str), float(y_str))))
        except ValueError:
            continue
    return out


def extract_circle(text: str) -> Optional[Tuple[Point, float]]:
    """Extract a circle definition like 'center O(1,2) radius 3' or 'centered at (1,2) with radius of 3'."""
    center_match = re.search(
        r"center(?:ed)?\s+(?:at\s+)?[A-Z]?\s*\(\s*([-+]?\d*\.?\d+)\s*,\s*([-+]?\d*\.?\d+)\s*\)", text, re.I
    )
    radius_match = re.search(r"radius(?:\s+of|\s*=)?\s*([-+]?\d*\.?\d+)", text, re.I)
    if center_match and radius_match:
        try:
            cx, cy = float(center_match.group(1)), float(center_match.group(2))
            r = float(radius_match.group(1))
            return (cx, cy), r
        except ValueError:
            return None
    return None


def extract_circle_from_equation(text: str) -> Optional[Tuple[Point, float]]:
    """Parse circle from equation forms like (x-h)^2 + (y-k)^2 = r^2 or x^2 + y^2 + Dx + Ey + F = 0."""
    # Centered at origin: x^2 + y^2 = r^2
    origin_form = re.search(r"x\s*\^?\s*2\s*\+\s*y\s*\^?\s*2\s*=\s*([-+]?\d*\.?\d+)", text, re.I)
    if origin_form:
        try:
            r_sq = float(origin_form.group(1))
            if r_sq > 0:
                return (0.0, 0.0), math.sqrt(r_sq)
        except ValueError:
            pass

    eq_form = re.search(
        r"\(x\s*([-+]\s*\d*\.?\d+)?\)\s*\^\s*2\s*\+\s*\(y\s*([-+]\s*\d*\.?\d+)?\)\s*\^\s*2\s*=\s*([-+]?\d*\.?\d+)",
        text,
        re.I,
    )
    if eq_form:
        try:
            h_raw, k_raw, r_sq_raw = eq_form.groups()
            h = -float(h_raw.replace(" ", "")) if h_raw else 0.0
            k = -float(k_raw.replace(" ", "")) if k_raw else 0.0
            r_sq = float(r_sq_raw)
            if r_sq > 0:
                return (h, k), math.sqrt(r_sq)
        except ValueError:
            pass

    gen_form = re.search(
        r"x\s*\^?\s*2[^=]*y\s*\^?\s*2[^=]*([+-]\s*\d*\.?\d+)\s*x[^=]*([+-]\s*\d*\.?\d+)\s*y[^=]*([+-]\s*\d*\.?\d+)\s*=\s*0",
        text,
        re.I,
    )
    if gen_form:
        try:
            d_raw, e_raw, f_raw = gen_form.groups()
            d, e, f = float(d_raw.replace(" ", "")), float(e_raw.replace(" ", "")), float(f_raw.replace(" ", ""))
            h = -d / 2
            k = -e / 2
            r_sq = h * h + k * k - f
            if r_sq > 0:
                return (h, k), math.sqrt(r_sq)
        except ValueError:
            pass
    return None


def extract_line(text: str) -> Optional[Tuple[Optional[float], Optional[float]]]:
    """Return (m,b) for y = mx + b, or (None, x0) for vertical line x = c."""
    # y = mx + b
    y_line = re.search(r"y\s*=\s*([-+]?\d*\.?\d*)\s*x\s*([-+]\s*\d*\.?\d+)?", text, re.I)
    if y_line:
        try:
            m_raw, b_raw = y_line.groups()
            m = 1.0 if m_raw in ("", "+", None) else float(m_raw.replace(" ", ""))
            b = 0.0 if b_raw is None else float(b_raw.replace(" ", ""))
            return m, b
        except ValueError:
            pass
    # y = c (horizontal)
    y_const = re.search(r"y\s*=\s*([-+]?\d*\.?\d+)", text, re.I)
    if y_const:
        try:
            c = float(y_const.group(1))
            return 0.0, c  # slope 0
        except ValueError:
            pass
    # x = c (vertical)
    x_const = re.search(r"x\s*=\s*([-+]?\d*\.?\d+)", text, re.I)
    if x_const:
        try:
            c = float(x_const.group(1))
            return None, c
        except ValueError:
            pass
    # slope-only mention: "slope 2" -> line through origin with that slope
    slope_only = re.search(r"slope\s*([-+]?\d*\.?\d+)", text, re.I)
    if slope_only:
        try:
            m = float(slope_only.group(1))
            return m, 0.0
        except ValueError:
            pass
    return None


def extract_circle_from_radius_or_area(text: str) -> Optional[Tuple[Point, float]]:
    """Detect circle radius from phrases like 'radius 10' or 'area 100pi'."""
    rad_match = re.search(r"radius\s*([-+]?\d*\.?\d+)", text, re.I)
    if rad_match:
        try:
            r = float(rad_match.group(1))
            if r > 0:
                return (0.0, 0.0), r
        except ValueError:
            pass
    area_match = re.search(r"area\s*([-+]?\d*\.?\d+)\s*(pi|π)", text, re.I)
    if area_match:
        try:
            area_val = float(area_match.group(1))
            r = math.sqrt(area_val)
            if r > 0:
                return (0.0, 0.0), r
        except ValueError:
            pass
    return None


def draw_diagram(desc: str, out_path: Path) -> None:
    """Render a simple diagram based on a textual description."""
    desc = normalize_description(desc)
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.set_title("Diagram")

    xs_extents: List[float] = []
    ys_extents: List[float] = []

    points = extract_points(desc)
    circle = extract_circle(desc) or extract_circle_from_equation(desc) or extract_circle_from_radius_or_area(desc)
    if not circle:
        # Fallback: if a center is mentioned without radius, assume radius 3
        center_match = re.search(
            r"center(?:ed)?\s+(?:at\s+)?[A-Z]?\s*\(\s*([-+]?\d*\.?\d+)\s*,\s*([-+]?\d*\.?\d+)\s*\)", desc, re.I
        )
        if center_match:
            try:
                cx, cy = float(center_match.group(1)), float(center_match.group(2))
                circle = ((cx, cy), 3.0)
            except ValueError:
                circle = None
    has_parabola = "parabola" in desc.lower()
    has_line = "line" in desc.lower()
    has_triangle = "triangle" in desc.lower() or ("polygon" in desc.lower() and len(points) >= 3)

    # Plot points
    if points:
        xs, ys = zip(*[p for _, p in points])
        ax.scatter(xs, ys, color="black")
        for label, (x, y) in points:
            ax.text(x + 0.05, y + 0.05, label, fontsize=9)
        xs_extents.extend(xs)
        ys_extents.extend(ys)

    # Triangle/polygon
    if has_triangle and len(points) >= 3:
        poly_pts = [p for _, p in points[:3]] + [points[0][1]]
        ax.plot([p[0] for p in poly_pts], [p[1] for p in poly_pts], color="blue")

    # Line through first two points or from equation
    line_eq = extract_line(desc)
    if line_eq and line_eq[0] is not None:
        m, b = line_eq
        xs_line = [-10, 10]
        ys_line = [m * x + b for x in xs_line]
        ax.plot(xs_line, ys_line, color="green")
        xs_extents.extend(xs_line)
        ys_extents.extend(ys_line)
    elif line_eq and line_eq[0] is None:
        x0 = line_eq[1]
        ax.plot([x0, x0], [-10, 10], color="green")
        xs_extents.extend([x0])
        ys_extents.extend([-10, 10])
    elif has_line and len(points) >= 2:
        (x1, y1), (x2, y2) = points[0][1], points[1][1]
        ax.plot([x1, x2], [y1, y2], color="green")
        xs_extents.extend([x1, x2])
        ys_extents.extend([y1, y2])

    # Circle
    if circle:
        (cx, cy), r = circle
        circ = Circle((cx, cy), r, fill=False, color="purple", linewidth=2)
        ax.add_patch(circ)
        xs_extents.extend([cx - r, cx + r])
        ys_extents.extend([cy - r, cy + r])

    # Parabola sketch (rough)
    if has_parabola:
        xs = [i / 2 for i in range(-10, 11)]
        ys = [x * x for x in xs]
        ax.plot(xs, ys, color="orange")
        xs_extents.extend(xs)
        ys_extents.extend(ys)

    # Fallback text if nothing parsed
    if not any([points, circle, has_parabola, has_line, has_triangle]):
        ax.text(0.5, 0.5, desc, ha="center", va="center", wrap=True, fontsize=9, transform=ax.transAxes)

    # Adjust axes
    ax.set_aspect("equal", adjustable="datalim")
    if xs_extents and ys_extents:
        xmin, xmax = min(xs_extents), max(xs_extents)
        ymin, ymax = min(ys_extents), max(ys_extents)
        xr = xmax - xmin
        yr = ymax - ymin
        pad = max(1.5, 0.2 * max(xr, yr, 1))
        ax.set_xlim(xmin - pad, xmax + pad)
        ax.set_ylim(ymin - pad, ymax + pad)
    else:
        ax.set_xlim(-10, 10)
        ax.set_ylim(-10, 10)

    ax.grid(True, linestyle="--", alpha=0.4)
    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def process_json(input_path: Path, output_dir: Path, updated_json_path: Optional[Path] = None) -> None:
    raw = input_path.read_text().strip()
    if not raw:
        raise ValueError(f"Input JSON file {input_path} is empty.")
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("Expected JSON array of questions.")

    for idx, item in enumerate(data):
        desc = (item or {}).get("diagram_description", "")
        if not desc or not isinstance(desc, str):
            continue
        out_file = output_dir / f"diagram_{idx + 1}.png"
        draw_diagram(desc, out_file)
        item["diagram_url"] = str(out_file)

    if updated_json_path:
        updated_json_path.write_text(json.dumps(data, indent=2))
    else:
        input_path.write_text(json.dumps(data, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Render diagrams from diagram descriptions.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--description", help="Diagram description text to render.")
    group.add_argument("--input-json", help="Path to JSON array containing diagram_description fields.")
    parser.add_argument("--output", help="Output image path (for single description).")
    parser.add_argument("--output-dir", help="Directory to store generated images (for JSON input).", default="diagrams")
    parser.add_argument("--write-updated-json", help="Path to write updated JSON with diagram_url fields.")
    args = parser.parse_args()

    if args.description:
        if not args.output:
            parser.error("--output is required when using --description")
        draw_diagram(args.description, Path(args.output))
    else:
        input_path = Path(args.input_json)
        output_dir = Path(args.output_dir)
        updated_json_path = Path(args.write_updated_json) if args.write_updated_json else None
        process_json(input_path, output_dir, updated_json_path)


if __name__ == "__main__":
    main()
