"""Benchmark a local Ollama model on this machine.

Measures load time, prompt/generation speed, model RAM, and how reliably the model
returns valid structured JSON (the way Alexa will extract tasks from conversation).

Uses only the Python standard library. Usage (from the `backend` folder):

    .\\.venv\\Scripts\\python.exe tools\\benchmark_model.py qwen3:1.7b
    .\\.venv\\Scripts\\python.exe tools\\benchmark_model.py qwen3:1.7b --json-runs 5
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any

OLLAMA_URL = "http://127.0.0.1:11434"
NUM_CTX = 4096  # the context window Alexa plans to use

SYSTEM_PROMPT = (
    "You are Alexa, a friendly, supportive personal assistant. "
    "Reply concisely and naturally. Never invent facts about the user."
)

CHAT_PROMPTS = [
    "Hi Alexa! Introduce yourself in two sentences.",
    "Tomorrow I need to work on my research paper, study deep learning, and complete "
    "my university application. I want to wake up at 10 AM. Help me think about how "
    "to organize the day.",
]

TASK_SCHEMA = {
    "type": "object",
    "properties": {
        "tasks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high"]},
                    "estimated_minutes": {"type": "integer"},
                },
                "required": ["title", "priority", "estimated_minutes"],
            },
        },
        "start_time": {"type": ["string", "null"]},
    },
    "required": ["tasks", "start_time"],
}

EXTRACTION_PROMPT = (
    "Extract the tasks from the user's message as JSON. Use 24-hour HH:MM for start_time, "
    "or null if not mentioned.\n\nUser: Tomorrow I need to work on my research paper, "
    "study deep learning, and complete my university application. I want to start at 10 AM."
)
EXPECTED_TASKS = 3


def post(path: str, payload: dict[str, Any], timeout: float = 600) -> dict[str, Any]:
    request = urllib.request.Request(
        f"{OLLAMA_URL}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def get(path: str) -> dict[str, Any]:
    with urllib.request.urlopen(f"{OLLAMA_URL}{path}", timeout=10) as response:
        return json.loads(response.read())


def chat(model: str, prompt: str, **extra: Any) -> dict[str, Any]:
    return post(
        "/api/chat",
        {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "think": False,  # Qwen3 "thinking" mode is slow on CPU; Alexa disables it for chat
            "options": {"num_ctx": NUM_CTX, "temperature": 0.3},
            **extra,
        },
    )


def rate(count: int, duration_ns: int) -> float:
    return count / (duration_ns / 1e9) if duration_ns else 0.0


def print_stats(label: str, result: dict[str, Any], wall: float) -> None:
    print(
        f"  {label:<14} wall {wall:5.1f}s | load {result.get('load_duration', 0) / 1e9:5.1f}s | "
        f"prompt {result.get('prompt_eval_count', 0):4d} tok @ "
        f"{rate(result.get('prompt_eval_count', 0), result.get('prompt_eval_duration', 0)):6.1f} tok/s | "
        f"output {result.get('eval_count', 0):4d} tok @ "
        f"{rate(result.get('eval_count', 0), result.get('eval_duration', 0)):5.1f} tok/s"
    )


def validate_tasks(content: str) -> tuple[bool, str]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        return False, f"invalid JSON ({exc.msg})"
    tasks = data.get("tasks")
    if not isinstance(tasks, list):
        return False, "missing 'tasks' list"
    if len(tasks) != EXPECTED_TASKS:
        return False, f"expected {EXPECTED_TASKS} tasks, got {len(tasks)}"
    if data.get("start_time") not in ("10:00", "10:00:00"):
        return False, f"start_time was {data.get('start_time')!r}, expected '10:00'"
    return True, ", ".join(t.get("title", "?") for t in tasks)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("model", help="Ollama model tag, e.g. qwen3:1.7b")
    parser.add_argument("--json-runs", type=int, default=3, help="structured-output attempts")
    args = parser.parse_args()

    try:
        version = get("/api/version")["version"]
    except (urllib.error.URLError, OSError):
        print("Ollama is not reachable at", OLLAMA_URL, "- is it running?", file=sys.stderr)
        return 1

    print(f"Ollama {version} | model {args.model} | context {NUM_CTX}\n")

    print("Chat replies:")
    for index, prompt in enumerate(CHAT_PROMPTS, start=1):
        started = time.perf_counter()
        result = chat(args.model, prompt)
        print_stats(f"chat #{index}", result, time.perf_counter() - started)
        if index == 1:
            loaded = [m for m in get("/api/ps").get("models", []) if m["name"] == args.model]
            if loaded:
                print(f"  model RAM: {loaded[0]['size'] / 1024**3:.2f} GiB (weights + {NUM_CTX}-token cache)")
        reply = result["message"]["content"].strip().replace("\n", " ")
        print(f"  reply: {reply[:220]}{'...' if len(reply) > 220 else ''}\n")

    print(f"Structured task extraction ({args.json_runs} runs):")
    passed = 0
    for run in range(1, args.json_runs + 1):
        started = time.perf_counter()
        result = chat(args.model, EXTRACTION_PROMPT, format=TASK_SCHEMA)
        wall = time.perf_counter() - started
        ok, detail = validate_tasks(result["message"]["content"])
        passed += ok
        print(f"  run {run}: {'PASS' if ok else 'FAIL'} ({wall:.1f}s) - {detail}")

    print(f"\nJSON reliability: {passed}/{args.json_runs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
