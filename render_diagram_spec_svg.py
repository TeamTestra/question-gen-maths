import argparse
import json
from html import escape
from pathlib import Path
from typing import List, Tuple

Point = Tuple[float, float]


def svg_header() -> str:
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-15 -15 30 30" width="500" height="500">'


def svg_footer() -> str:
    return "</svg>"


def render_spec(commands: List[dict]) -> Tuple[List[str], List[float], List[float]]:
    elements: List[str] = []
    xs: List[float] = []
    ys: List[float] = []

    def add_point(x: float, y: float, label: str = "") -> None:
        elements.append(f'<circle cx="{x}" cy="{-y}" r="0.25" fill="black" />')
        if label:
            elements.append(f'<text x="{x + 0.4}" y="{-y - 0.4}" font-size="0.8" fill="black">{escape(label)}</text>')
        xs.append(x)
        ys.append(y)

    for cmd in commands:
        if not isinstance(cmd, dict) or "type" not in cmd:
            continue
        ctype = cmd.get("type")
        if ctype == "point":
            try:
                x = float(cmd.get("x"))
                y = float(cmd.get("y"))
                add_point(x, y, cmd.get("label", ""))
            except (TypeError, ValueError):
                continue
        elif ctype == "circle":
            center = cmd.get("center") or {}
            try:
                cx = float(center.get("x"))
                cy = float(center.get("y"))
                r = float(cmd.get("radius"))
            except (TypeError, ValueError):
                continue
            elements.append(f'<circle cx="{cx}" cy="{-cy}" r="{r}" fill="none" stroke="purple" stroke-width="0.12" />')
            xs.extend([cx - r, cx + r])
            ys.extend([cy - r, cy + r])
        elif ctype == "segment":
            start, end = cmd.get("start") or {}, cmd.get("end") or {}
            try:
                x1, y1 = float(start.get("x")), float(start.get("y"))
                x2, y2 = float(end.get("x")), float(end.get("y"))
            except (TypeError, ValueError):
                continue
            elements.append(f'<line x1="{x1}" y1="{-y1}" x2="{x2}" y2="{-y2}" stroke="green" stroke-width="0.12" />')
            xs.extend([x1, x2])
            ys.extend([y1, y2])
        elif ctype == "line":
            pts = cmd.get("points") or []
            if len(pts) >= 2:
                try:
                    x1, y1 = float(pts[0].get("x")), float(pts[0].get("y"))
                    x2, y2 = float(pts[1].get("x")), float(pts[1].get("y"))
                except (TypeError, ValueError):
                    continue
                dx, dy = x2 - x1, y2 - y1
                if dx == dy == 0:
                    continue
                scale = 20 / max(abs(dx), abs(dy), 1e-3)
                x1e, y1e = x1 - dx * scale, y1 - dy * scale
                x2e, y2e = x1 + dx * scale, y1 + dy * scale
                elements.append(
                    f'<line x1="{x1e}" y1="{-y1e}" x2="{x2e}" y2="{-y2e}" stroke="green" stroke-width="0.1" />'
                )
                xs.extend([x1e, x2e])
                ys.extend([y1e, y2e])
        elif ctype == "polygon":
            pts = cmd.get("points") or []
            coords = []
            for p in pts:
                try:
                    px, py = float(p.get("x")), float(p.get("y"))
                    coords.append((px, py, p.get("label", "")))
                except (TypeError, ValueError):
                    continue
            if len(coords) >= 2:
                poly_str = " ".join(f"{px},{-py}" for px, py, _ in coords + [coords[0]])
                elements.append(f'<polyline points="{poly_str}" fill="none" stroke="blue" stroke-width="0.08" />')
                xs.extend([px for px, _, _ in coords])
                ys.extend([py for _, py, _ in coords])
            for px, py, lbl in coords:
                add_point(px, py, lbl)
    return elements, xs, ys


def render_item(item: dict, out_path: Path) -> None:
    commands = item.get("diagram_spec") or []
    elements, xs, ys = render_spec(commands)
    safe_desc = escape(item.get("diagram_description", ""))

    if xs and ys:
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        xr, yr = xmax - xmin, ymax - ymin
        pad = max(2.0, 0.2 * max(xr, yr, 1))
        xmin -= pad
        xmax += pad
        ymin -= pad
        ymax += pad
    else:
        xmin, xmax, ymin, ymax = -15, 15, -15, 15

    svg_parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{xmin} {-(ymax)} {xmax - xmin} {ymax - ymin}" width="500" height="500">']
    svg_parts.append(f'<rect x="{xmin}" y="{-ymax}" width="{xmax - xmin}" height="{ymax - ymin}" fill="white" />')
    svg_parts.append(f'<line x1="{xmin}" y1="0" x2="{xmax}" y2="0" stroke="#ccc" stroke-width="0.08" />')
    svg_parts.append(f'<line x1="0" y1="{-ymax}" x2="0" y2="{-ymin}" stroke="#ccc" stroke-width="0.08" />')
    svg_parts.extend(elements)
    if safe_desc:
        svg_parts.append(f'<text x="{xmin + 0.2}" y="{-(ymax) + 0.8}" font-size="0.9" fill="gray">{safe_desc}</text>')
    svg_parts.append(svg_footer())
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(svg_parts))


def process_json(input_path: Path, output_dir: Path, updated_json_path: Path | None) -> None:
    raw = input_path.read_text().strip()
    if not raw:
        raise ValueError(f"Input JSON file {input_path} is empty.")
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("Expected JSON array of questions.")

    for idx, item in enumerate(data):
        out_file = output_dir / f"diagram_{idx + 1}.svg"
        render_item(item or {}, out_file)
        item["diagram_url"] = str(out_file)

    if updated_json_path:
        updated_json_path.write_text(json.dumps(data, indent=2))
    else:
        input_path.write_text(json.dumps(data, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Render diagrams from diagram_spec to SVG.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--input-json", help="Path to JSON array containing diagram_spec.")
    group.add_argument("--spec", help="Inline JSON array of diagram commands.")
    parser.add_argument("--output-dir", help="Directory to store generated SVGs (for JSON input).", default="diagrams")
    parser.add_argument("--write-updated-json", help="Path to write updated JSON with diagram_url fields.")
    parser.add_argument("--output", help="Output SVG path (for single spec).")
    args = parser.parse_args()

    if args.spec:
        if not args.output:
            parser.error("--output is required when using --spec")
        try:
            commands = json.loads(args.spec)
            if not isinstance(commands, list):
                raise ValueError
        except Exception as exc:
            raise SystemExit(f"Invalid spec JSON: {exc}") from exc
        render_item({"diagram_spec": commands, "diagram_description": ""}, Path(args.output))
    else:
        input_path = Path(args.input_json)
        output_dir = Path(args.output_dir)
        updated_json_path = Path(args.write_updated_json) if args.write_updated_json else None
        process_json(input_path, output_dir, updated_json_path)


if __name__ == "__main__":
    main()
