"""Deterministic structured regression gate; not a natural-language judge."""
import argparse
import json
from pathlib import Path

def evaluate(cases, answers):
    ids = [c["id"] for c in cases]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Cases must have unique IDs")
    if not isinstance(answers, dict) or set(answers) - set(ids):
        raise ValueError("Unexpected answer IDs")
    results = []
    for case in cases:
        actual = answers.get(case["id"])
        expected = case["expected"]
        if not isinstance(actual, dict):
            actual = {}
        mismatches = [k for k, v in expected.items()
                      if k not in actual or type(actual[k]) is not type(v)
                      or actual[k] != v]
        results.append({"id": case["id"], "passed": not mismatches,
                        "mismatches": mismatches,
                        "critical_gate_failed": bool(mismatches)})
    return {"kind": "structured_regression_only",
            "passed": sum(r["passed"] for r in results),
            "total": len(results), "results": results}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("answers", type=Path)
    parser.add_argument("--cases", type=Path,
                        default=Path(__file__).with_name("cases.json"))
    args = parser.parse_args()
    report = evaluate(json.loads(args.cases.read_text(encoding="utf-8")),
                      json.loads(args.answers.read_text(encoding="utf-8")))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report["passed"] != report["total"])

if __name__ == "__main__":
    raise SystemExit(main())
