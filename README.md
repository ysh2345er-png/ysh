# ETL Toolbox | ETL 运维小工具

Three independent, read-only commands for local ETL diagnostics. Python 3.10+; no third-party packages or database access.

三款独立的本地 ETL 运维工具：执行耗时计算、CSV 对账、日志级别统计。Python 3.10+，无需安装第三方依赖，不连接数据库，不上传日志或导出数据。

## Quick start

Clone or download this repository, then run in its directory. All examples are synthetic.

### 1. Kettle job runtime

```bash
python etl_tools.py runtime examples/jobs.csv --now "2026-01-01 12:01:41" --threshold-seconds 100
```

CSV fields: JOBNAME, STATUS, REPLAYDATE, LOGDATE. For this Kettle logging convention, completed jobs use LOGDATE minus REPLAYDATE, and start/running jobs use the explicit observation time minus REPLAYDATE. Verify these field meanings in your Kettle version and configuration before applying the result to monitoring. Not incremental-window duration. Do not mix timestamp time zones. Threshold flag is true only when elapsed seconds exceed the threshold. The fixture returns 65 and 101 seconds.

### 2. CSV reconciliation

```bash
python etl_tools.py reconcile examples/source.csv examples/target.csv --key id
```

Compares exact CSV string values with a nonempty unique key, independent of row and column order. Requires equal column sets, rejects duplicate keys and malformed records. Reports counts, not row data. UTF-8 or UTF-8 BOM. Entire CSVs are read into memory; use this on small/medium exports, not unlimited production volumes. The example has one unchanged, changed, missing and extra row each.

### 3. Log level summary

```bash
python etl_tools.py log-summary examples/app.log --fail-on-error
```

Counts explicit levels at the start of each line (optionally after an ISO-style timestamp). WARNING is normalized to WARN; unrecognized lines, including stack trace continuations, are counted separately. Counts lines, not incidents, and does not claim to classify every Kettle logging format. Does not print log contents.

## Status codes

- 0: command succeeded (runtime may still report threshold flags).
- 1: reconciliation differences, or ERROR/FATAL when log-summary uses --fail-on-error.
- 2: invalid input or file error.

All result data is printed as JSON. Runtime output includes job names, so keep actual exports and output local if they contain sensitive names.

## Test

```bash
python -m unittest discover -s tests -v
```

The CLI tests launch the real command-line entrypoint with synthetic files, covering runtime, threshold, time errors, reconciliation, duplicate keys, malformed input and log parsing. No production service is used.

## Roadmap

Report additional supported log formats and edge cases via issues. Do not attach customer data, tokens, database passwords or internal hostnames.

## License

MIT.
