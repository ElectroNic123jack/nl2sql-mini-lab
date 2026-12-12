"""CLI entry points. Offline commands never import or call a model provider."""

import argparse
import json
import os
import sys
from pathlib import Path

from .database import init_database, query
from .evaluation import evaluate, load_cases
from .model import generate_sql


def _print_report(report: dict, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Source: {report['source']}")
    print(f"Results: {report['correct']}/{report['total']}; {report['status_counts']}")
    print(f"Report: {destination}")


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="NL2SQL Mini Lab: offline SQL checks + optional DeepSeek generation")
    parser.add_argument("--db", type=Path, default=Path("runtime/orders.sqlite"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Create the synthetic example database once")
    sql_command = commands.add_parser("query", help="Execute one supplied, read-only SQL query")
    sql_command.add_argument("sql")
    verify = commands.add_parser("verify-reference", help="Verify handwritten reference SQL; no model is involved")
    verify.add_argument("--report", type=Path, default=Path("reports/reference.json"))
    file_command = commands.add_parser("evaluate-file", help="Evaluate SQL predictions from a JSON file")
    file_command.add_argument("predictions", type=Path)
    file_command.add_argument("--report", type=Path, default=Path("reports/file-evaluation.json"))
    ask = commands.add_parser("ask", help="Call DeepSeek once to generate SQL, then execute it")
    ask.add_argument("question")
    live = commands.add_parser("evaluate-live", help="Call DeepSeek once per selected question; uses API credits")
    live.add_argument("--limit", type=int, choices=range(1, 11), default=10)
    live.add_argument("--report", type=Path, required=True)
    for command in (ask, live):
        command.add_argument("--strategy", choices=("schema", "business"), default="business")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            init_database(args.db)
            print(f"Synthetic database created: {args.db}")
        elif args.command == "query":
            print(query(args.db, args.sql).to_string(index=False))
        elif args.command == "verify-reference":
            cases = load_cases()
            predictions = {case["id"]: case["sql"] for case in cases}
            report = evaluate(args.db, predictions, source="reference_sql_not_model_output")
            _print_report(report, args.report)
            return 0 if report["correct"] == report["total"] else 1
        elif args.command == "evaluate-file":
            payload = json.loads(args.predictions.read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or not isinstance(payload.get("source"), str) or not isinstance(payload.get("predictions"), dict):
                raise ValueError("Prediction file must contain source and predictions fields.")
            _print_report(evaluate(args.db, payload["predictions"], source=payload["source"]), args.report)
        else:
            try:
                from dotenv import load_dotenv
                load_dotenv(Path.cwd() / ".env", override=False)
            except ImportError:
                pass
            if not os.environ.get("DEEPSEEK_API_KEY", "").strip():
                raise ValueError("DEEPSEEK_API_KEY is not configured. See README for local .env setup.")
            if not args.db.is_file():
                raise FileNotFoundError("Create the example database with the init command first.")
            if args.command == "ask":
                sql = generate_sql(args.question, args.strategy)
                print("Generated SQL:\n" + sql)
                print(query(args.db, sql).to_string(index=False))
            else:
                predictions, errors = {}, {}
                cases = load_cases()[:args.limit]
                for case in cases:
                    print(f"Generating {case['id']} ({args.strategy})...")
                    try:
                        predictions[case["id"]] = generate_sql(case["question"], args.strategy)
                    except ValueError as error:
                        errors[case["id"]] = str(error)
                report = evaluate(args.db, predictions, source="live_deepseek", cases=cases, generation_errors=errors)
                report.update(model=os.environ.get("DEEPSEEK_MODEL", "deepseek-flash"), strategy=args.strategy)
                _print_report(report, args.report)
                if errors:
                    return 1
    except (ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
