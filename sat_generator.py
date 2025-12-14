import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import requests


OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "x-ai/grok-4.1-fast"
ENV_VAR_NAME = "OPENROUTER_API_KEY"


def load_env_file(path: str = ".env") -> None:
    """Load key=value lines from .env into the process env without overriding existing vars."""
    env_path = Path(path)
    if not env_path.is_file():
        return

    for raw_line in env_path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()

        if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
            value = value[1:-1]

        os.environ.setdefault(key, value)


def build_messages(topic: str, count: int, output_format: str) -> List[Dict[str, str]]:
    system_prompt = (
        "You are an SAT math question generator. Always produce VERY hard, upper-end SAT math items that exceed typical "
        "Bluebook difficulty. Require multi-step reasoning, algebraic manipulation, function/graph interpretation, or geometry "
        "constraints—not simple plug-and-chug. Use multiple-choice format with options A-D, exactly one correct answer, and a concise explanation. "
        "All four options must be distinct and non-equivalent; only one is correct."
    )
    user_prompt = (
        f"Generate {count} SAT Math questions.\n"
        f"Topic focus: {topic or 'any math topic'}.\n"
        "Vary the topic family for each question (do not repeat the same structure). Cycle across algebra (nonlinear), functions/graphs, geometry, "
        "probability/statistics, sequences/series, systems, exponential/logarithmic, or number theory basics. Avoid giving all parabolas.\n"
        "Include a brief diagram description when relevant (e.g., geometry figures, coordinate graphs). Describe the diagram in words since only text is available.\n"
        "Difficulty: very hard (upper-end SAT; require careful reasoning, non-obvious manipulations, and multiple steps).\n"
        "Fields per item: question, choices (A-D), answer (letter), explanation. Avoid trick wording; difficulty should come from math reasoning. "
        "Ensure only one correct option and that distractors are plausible but incorrect."
    )

    if output_format == "json":
        user_prompt += (
            "\nReturn a JSON array of objects with keys: question, choices, answer, explanation, diagram_description."
            " choices should be an object with keys A, B, C, D."
            " Also include diagram_spec, an array of draw commands. Each command may be:"
            " point {\"type\":\"point\",\"label\":\"A\",\"x\":1,\"y\":2},"
            " circle {\"type\":\"circle\",\"center\":{\"x\":0,\"y\":0},\"radius\":5},"
            " segment {\"type\":\"segment\",\"start\":{\"x\":0,\"y\":0},\"end\":{\"x\":3,\"y\":4}},"
            " line {\"type\":\"line\",\"points\":[{\"x\":-5,\"y\":-1},{\"x\":5,\"y\":3}]},"
            " polygon {\"type\":\"polygon\",\"points\":[{\"x\":1,\"y\":0,\"label\":\"A\"},{\"x\":0,\"y\":1,\"label\":\"B\"},{\"x\":-3,\"y\":-4,\"label\":\"C\"}]}."
            " Supply numeric coordinates for all geometry; do not leave placeholders. If no diagram is needed, return an empty diagram_spec array."
        )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def call_openrouter(api_key: str, model: str, messages: List[Dict[str, str]], temperature: float) -> str:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }

    response = requests.post(OPENROUTER_API_URL, headers=headers, json=payload, timeout=60)
    response.raise_for_status()
    data = response.json()

    if "choices" not in data or not data["choices"]:
        raise RuntimeError("No completion choices returned from OpenRouter API.")

    return data["choices"][0]["message"]["content"]


def clean_json_text(text: str) -> str:
    """Strip markdown code fences around JSON if the model adds them."""
    stripped = text.strip().lstrip("\ufeff")  # drop BOM if present
    lines = stripped.splitlines()
    if lines and lines[0].startswith("```"):
        # drop opening fence (with optional language) and closing fence
        lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
    # If still fenced in a single line or has a stray leading "json"
    if stripped.startswith("json"):
        stripped = stripped[4:].strip()
    return stripped


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SAT Math question generator using OpenRouter Grok.")
    parser.add_argument("--topic", default="", help="Optional math topic focus (e.g., algebra, functions).")
    parser.add_argument("--count", type=int, default=3, help="Number of questions to generate.")
    parser.add_argument("--format", choices=["text", "json"], default="json", help="Output format.")
    parser.add_argument("--temperature", type=float, default=0.25, help="Creativity level (0-1).")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"OpenRouter model id (default: {DEFAULT_MODEL}).")
    return parser.parse_args()


def main() -> None:
    load_env_file()
    args = parse_args()

    if args.count < 1:
        print("Count must be at least 1.", file=sys.stderr)
        sys.exit(1)

    api_key = os.environ.get(ENV_VAR_NAME)
    if not api_key:
        print(f"Missing {ENV_VAR_NAME} environment variable.", file=sys.stderr)
        sys.exit(1)

    try:
        messages = build_messages(args.topic, args.count, args.format)
        completion = call_openrouter(api_key, args.model, messages, args.temperature)
    except requests.HTTPError as exc:
        print(f"HTTP error from OpenRouter API: {exc.response.status_code} {exc.response.text}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:  # noqa: BLE001
        print(f"Failed to generate questions: {exc}", file=sys.stderr)
        sys.exit(1)

    if args.format == "json":
        try:
            cleaned = clean_json_text(completion)
            parsed = json.loads(cleaned)
            print(json.dumps(parsed, indent=2))
        except json.JSONDecodeError:
            print(completion)
    else:
        print(completion)


if __name__ == "__main__":
    main()
