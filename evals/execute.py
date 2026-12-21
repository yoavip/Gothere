"""Run an external candidate once per fixture, without sending expected answers."""
import argparse
import json
import subprocess
import time
from pathlib import Path
from runner import evaluate

def run(cases, command, timeout=60):
    answers, traces = {}, []
    for case in cases:
        request = {k: case[k] for k in ("id", "prompt", "fixture")}
        start = time.monotonic()
        error = None
        try:
            p = subprocess.run(command, input=json.dumps(request, ensure_ascii=False),
                               text=True, encoding="utf-8", capture_output=True,
                               timeout=timeout, check=True)
            answer = json.loads(p.stdout)
            if not isinstance(answer, dict):
                raise ValueError("Candidate must return a JSON object")
            answers[case["id"]] = answer
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            error = type(exc).__name__
        traces.append({"id": case["id"], "latency_ms": round((time.monotonic()-start)*1000),
                       "error": error})
    return {"gate": evaluate(cases, answers), "answers": answers, "traces": traces}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cases", type=Path, default=Path(__file__).with_name("cases.json"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--timeout", type=float, default=60)
    p.add_argument("command", nargs=argparse.REMAINDER)
    args = p.parse_args()
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command or args.timeout <= 0:
        p.error("Specify a candidate command and positive timeout")
    report = run(json.loads(args.cases.read_text(encoding="utf-8")), command, args.timeout)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return int(report["gate"]["passed"] != report["gate"]["total"])

if __name__ == "__main__":
    raise SystemExit(main())
