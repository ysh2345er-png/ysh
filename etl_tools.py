#!/usr/bin/env python3
"""Small, dependency-free, read-only ETL diagnostics."""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        if not fields or len(fields) != len(set(fields)) or any(not x for x in fields):
            raise ValueError("CSV requires unique, nonempty column names")
        rows = []
        for number, row in enumerate(reader, 2):
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f"Malformed CSV record {number}")
            rows.append(row)
    return fields, rows


def parse_time(value):
    if not value:
        raise ValueError("Missing timestamp")
    try:
        return datetime.fromisoformat(value.replace("/", "-"))
    except ValueError as exc:
        raise ValueError("Unsupported timestamp: use YYYY-MM-DD HH:MM:SS or ISO 8601") from exc


def runtime(args):
    fields, rows = read_csv(args.csv)
    required = {"JOBNAME", "STATUS", "REPLAYDATE", "LOGDATE"}
    if not required.issubset(fields):
        raise ValueError("Missing required columns: " + ", ".join(sorted(required - set(fields))))
    result = []
    now = parse_time(args.now) if args.now else None
    for number, row in enumerate(rows, 2):
        status = row["STATUS"].strip().lower()
        if status not in {"start", "running", "end"}:
            raise ValueError(f"Unsupported status in record {number}: {status}")
        start = parse_time(row["REPLAYDATE"])
        if status == "end":
            end = parse_time(row["LOGDATE"])
        else:
            if now is None:
                raise ValueError("--now is required for start/running rows")
            end = now
        try:
            seconds = (end - start).total_seconds()
        except TypeError as exc:
            raise ValueError("Mixed timezone-aware and naive timestamps") from exc
        if seconds < 0:
            raise ValueError(f"Negative elapsed time in record {number}")
        result.append({"job": row["JOBNAME"], "status": status,
                       "elapsed_seconds": seconds,
                       "threshold_exceeded": seconds > args.threshold_seconds
                       if args.threshold_seconds is not None else None})
    return {"records": len(result), "jobs": result}, 0


def index_rows(rows, key):
    result = {}
    for number, row in enumerate(rows, 2):
        value = row[key]
        if not value.strip():
            raise ValueError(f"Blank key in record {number}")
        if value in result:
            raise ValueError(f"Duplicate key in record {number}")
        result[value] = row
    return result


def reconcile(args):
    left_fields, left = read_csv(args.source)
    right_fields, right = read_csv(args.target)
    if set(left_fields) != set(right_fields):
        raise ValueError("Source and target column sets differ")
    if args.key not in left_fields:
        raise ValueError("Key column not found")
    a = index_rows(left, args.key)
    b = index_rows(right, args.key)
    shared = a.keys() & b.keys()
    changed = sum(a[k] != b[k] for k in shared)
    missing = len(a.keys() - b.keys())
    extra = len(b.keys() - a.keys())
    same = len(shared) - changed
    return {"source_rows": len(a), "target_rows": len(b),
            "matched_rows": same, "changed_rows": changed,
            "missing_in_target": missing, "extra_in_target": extra}, (
                1 if missing or extra or changed else 0)


# Match only explicit level tokens at start of line, optionally after an ISO date/time.
# Any other format is deliberately counted as unclassified rather than guessed.
LOG_LEVEL = re.compile(
    r"^\s*(?:\d{4}[-/]\d{2}[-/]\d{2}[ T]\d{2}:\d{2}:\d{2}"
    r"(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?\s+)?"
    r"(?:\[\s*(TRACE|DEBUG|INFO|WARN|WARNING|ERROR|FATAL)\s*\]"
    r"|(TRACE|DEBUG|INFO|WARN|WARNING|ERROR|FATAL)\b)",
    re.IGNORECASE,
)


def log_summary(args):
    counts = Counter()
    with open(args.log, encoding="utf-8-sig", errors="replace") as stream:
        for line in stream:
            match = LOG_LEVEL.match(line)
            if match:
                level = (match.group(1) or match.group(2)).upper()
                counts["WARN" if level == "WARNING" else level] += 1
            else:
                counts["UNCLASSIFIED"] += 1
    levels = {k: counts[k] for k in
              ("TRACE", "DEBUG", "INFO", "WARN", "ERROR", "FATAL", "UNCLASSIFIED")}
    return {"lines": sum(counts.values()), "levels": levels}, (
        1 if args.fail_on_error and (counts["ERROR"] or counts["FATAL"]) else 0)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    run = subs.add_parser("runtime", help="Calculate elapsed time from exported Kettle job logs")
    run.add_argument("csv", type=Path)
    run.add_argument("--now", help="Explicit observation time for running jobs")
    run.add_argument("--threshold-seconds", type=int)
    run.set_defaults(handler=runtime)
    compare = subs.add_parser("reconcile", help="Compare two CSV exports by a unique key")
    compare.add_argument("source", type=Path)
    compare.add_argument("target", type=Path)
    compare.add_argument("--key", required=True)
    compare.set_defaults(handler=reconcile)
    logs = subs.add_parser("log-summary", help="Count explicitly classified log levels")
    logs.add_argument("log", type=Path)
    logs.add_argument("--fail-on-error", action="store_true")
    logs.set_defaults(handler=log_summary)
    args = parser.parse_args(argv)
    if getattr(args, "threshold_seconds", None) is not None and args.threshold_seconds < 0:
        parser.error("--threshold-seconds cannot be negative")
    try:
        result, code = args.handler(args)
    except (OSError, UnicodeError, ValueError, csv.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    print()
    return code


if __name__ == "__main__":
    sys.exit(main())
