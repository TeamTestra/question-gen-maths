import argparse
import json
import math
import re
from html import escape
from pathlib import Path
from typing import List, Optional, Tuple


Point = Tuple[float, float]


def normalize_description(text: str) -> str:
    cleaned = text.replace("\\(", "(").replace("\\)", ")")
    cleaned = cleaned.replace("$", "")
    cleaned = cleaned.replace("\\", "")
    return cleaned.strip()


def extract_points(text: str) -> List[Tuple[str, Point]]:
    pattern = r"([A-Z])\s*\(\s*([-+]?\d*\.?\d+)\s*,\s*([-+]?\d*\.?\d+)\s*\)"
    out: List[Tuple[str, Point]] = []
    for label, x_str, y_str in re.findall(pattern, text):
        try:
            out.append((label, (float(x_str), float(y_str))))
        except ValueError:
            continue
    return out


def extract_circle_from_equation(text: str) -> Optional[Tuple[Point, float]]:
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


def extract_circle_from_radius_or_area(text: str) -> Optional[Tuple[Point, float]]:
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


def extract_circle(text: str) -> Optional[Tuple[Point, float]]:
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


def extract_line(text: str) -> Optional[Tuple[Optional[float], Optional[float]]]:
    y_line = re.search(r"y\s*=\s*([-+]?\d*\.?\d*)\s*x\s*([-+]\s*\d*\.?\d+)?", text, re.I)
    if y_line:
        try:
            m_raw, b_raw = y_line.groups()
            m = 1.0 if m_raw in ("", "+", None) else float(m_raw.replace(" ", ""))
            b = 0.0 if b_raw is None else float(b_raw.replace(" ", ""))
            return m, b
        except ValueError:
            pass
    y_const = re.search(r"y\s*=\s*([-+]?\d*\.?\d+)", text, re.I)
    if y_const:
        try:
            c = float(y_const.group(1))
            return 0.0, c
        except ValueError:
            pass
    x_const = re.search(r"x\s*=\s*([-+]?\d*\.?\d+)", text, re.I)
    if x_const:
        try:
            c = float(x_const.group(1))
            return None, c
        except ValueError:
            pass
    slope_only = re.search(r"slope\s*([-+]?\d*\.?\d+)", text, re.I)
    if slope_only:
        try:
            m = float(slope_only.group(1))
            return m, 0.0
        except ValueError:
            pass
    return None


def svg_header() -> str:
    # Fixed coordinate system to avoid zoom issues
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-12 -12 24 24" width="500" height="500">'


def svg_footer() -> str:
    return "</svg>"


def draw_svg(desc: str, out_path: Path) -> None:
    desc = normalize_description(desc)
    points = extract_points(desc)
    circle = extract_circle(desc) or extract_circle_from_equation(desc) or extract_circle_from_radius_or_area(desc)
    if not circle:
        center_match = re.search(
            r"center(?:ed)?\s+(?:at\s+)?[A-Z]?\s*\(\s*([-+]?\d*\.?\d+)\s*,\s*([-+]?\d*\.?\d+)\s*\)", desc, re.I
        )
        if center_match:
            try:
                cx, cy = float(center_match.group(1)), float(center_match.group(2))
                circle = ((cx, cy), 3.0)
            except ValueError:
                circle = None
    if not circle and "circle" in desc.lower():
        # Heuristic: draw a default circle if mentioned
        circle = ((0.0, 0.0), 5.0)
    line = extract_line(desc)
    if not line and "line" in desc.lower() and "slope" in desc.lower():
        # Heuristic: default slope line if mentioned
        line = (1.0, 0.0)
    has_triangle = ("triangle" in desc.lower() or "polygon" in desc.lower()) and len(points) >= 3

    elements: List[str] = []

    # Points
    for label, (x, y) in points:
        elements.append(f'<circle cx="{x}" cy="{-y}" r="0.25" fill="black" />')
        elements.append(f'<text x="{x + 0.4}" y="{-y - 0.4}" font-size="0.8" fill="black">{label}</text>')

    # Triangle (first three points)
    if has_triangle:
        poly = points[:3] + [points[0]]
        pts = " ".join(f"{x},{-y}" for _, (x, y) in poly)
        elements.append(f'<polyline points="{pts}" fill="none" stroke="blue" stroke-width="0.08" />')

    # Circle
    if circle:
        (cx, cy), r = circle
        elements.append(f'<circle cx="{cx}" cy="{-cy}" r="{r}" fill="none" stroke="purple" stroke-width="0.12" />')

    # Line
    if line:
        m, b = line
        if m is None and b is not None:
            # vertical line x = b
            x0 = b
            elements.append(f'<line x1="{x0}" y1="100" x2="{x0}" y2="-100" stroke="green" stroke-width="0.1" />')
        elif m is not None:
            x1, x2 = -100, 100
            y1, y2 = m * x1 + b, m * x2 + b
            elements.append(
                f'<line x1="{x1}" y1="{-y1}" x2="{x2}" y2="{-y2}" stroke="green" stroke-width="0.1" />'
            )

    # Fallback text
    safe_desc = escape(desc)
    if not elements:
        elements.append(f'<text x="0" y="0" font-size="1.2" fill="black" text-anchor="middle">{safe_desc}</text>')
    else:
        elements.append(f'<text x="-11" y="11" font-size="1" fill="gray">{safe_desc}</text>')

    svg_parts = [svg_header()]
    svg_parts.append('<rect x="-12" y="-12" width="24" height="24" fill="white" />')
    svg_parts.append('<line x1="-12" y1="0" x2="12" y2="0" stroke="#ccc" stroke-width="0.08" />')
    svg_parts.append('<line x1="0" y1="-12" x2="0" y2="12" stroke="#ccc" stroke-width="0.08" />')
    svg_parts.extend(elements)
    svg_parts.append(svg_footer())
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(svg_parts))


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
        out_file = output_dir / f"diagram_{idx + 1}.svg"
        draw_svg(desc, out_file)
        item["diagram_url"] = str(out_file)

    if updated_json_path:
        updated_json_path.write_text(json.dumps(data, indent=2))
    else:
        input_path.write_text(json.dumps(data, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Render diagrams from diagram descriptions to SVG (no matplotlib).")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--description", help="Diagram description text to render.")
    group.add_argument("--input-json", help="Path to JSON array containing diagram_description fields.")
    parser.add_argument("--output", help="Output SVG path (for single description).")
    parser.add_argument("--output-dir", help="Directory to store generated SVGs (for JSON input).", default="diagrams")
    parser.add_argument("--write-updated-json", help="Path to write updated JSON with diagram_url fields.")
    args = parser.parse_args()

    if args.description:
        if not args.output:
            parser.error("--output is required when using --description")
        draw_svg(args.description, Path(args.output))
    else:
        input_path = Path(args.input_json)
        output_dir = Path(args.output_dir)
        updated_json_path = Path(args.write_updated_json) if args.write_updated_json else None
        process_json(input_path, output_dir, updated_json_path)


if __name__ == "__main__":
    main()
