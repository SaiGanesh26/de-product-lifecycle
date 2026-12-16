#!/usr/bin/env python3
"""review_metrics: log de-code-review runs locally and render a dashboard from the log.

Every review run ends with review_payload.py writing a run.json sidecar beside the payload.
This script appends that sidecar to a local JSON Lines log (one line per run, one line per
posted comment), then regenerates a single-file HTML dashboard at a fixed path, so the
file:// URL never changes and opening it always shows the latest numbers. The page embeds
its data and uses inline SVG only: no network request ever leaves the machine.

  append RUN_JSON        log one run, regenerate the dashboard, print its file:// URL
  report                 print a markdown KPI table over the log (for the chat)
  dashboard              regenerate the dashboard without logging anything

Log location: $DE_REVIEW_METRICS_DIR, else ~/.claude/de-code-review/metrics/. Files:
YYYY-MM.jsonl (append only), dashboard.html, install_id (a random UUID, tied to nothing,
kept for a later opt-in aggregate export). Local scope keeps full detail, paths included.
Scopes that leave the machine are not part of this phase; see references/metrics.md.
"""
import argparse, json, os, sys, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "templates" / "dashboard.html"
BLOCKING = ("Needs fix", "Needs change", "Needs human")
RUN_KEYS = ("schema_version", "record", "run_id", "ts", "install_id", "plugin_version", "mode", "scope", "target",
            "repo", "pr", "round", "tier", "tier_reason", "verdict", "event", "diff_files", "diff_lines",
            "rung_reached", "commands_run", "could_not_verify", "duration_s", "second_reviewer", "findings_total",
            "findings_by_prefix", "bug_classes", "inline_comments", "thread_replies", "off_diff_findings",
            "bundled_comments", "prior_threads", "prior_by_status")


def metrics_dir(arg):
    d = Path(arg or os.environ.get("DE_REVIEW_METRICS_DIR") or Path.home() / ".claude" / "de-code-review" / "metrics")
    d.mkdir(parents=True, exist_ok=True)
    return d


def install_id(d):
    f = d / "install_id"
    if not f.exists():
        f.write_text(str(uuid.uuid4()) + "\n")
    return f.read_text().strip()


def read_log(d):
    runs, comments = [], []
    for f in sorted(d.glob("*.jsonl")):
        for n, line in enumerate(f.read_text().splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                print(f"warning: {f.name}:{n} is not JSON, skipped", file=sys.stderr)
                continue
            (runs if rec.get("record") == "run" else comments if rec.get("record") == "comment" else []).append(rec)
    return runs, comments


def plugin_version():
    for p in (HERE.parent.parent.parent / ".claude-plugin" / "plugin.json",):
        try:
            return json.loads(p.read_text()).get("version")
        except (OSError, json.JSONDecodeError):
            pass
    return None


def append(run_path, d):
    try:
        run = json.loads(Path(run_path).read_text())
    except (OSError, json.JSONDecodeError) as e:
        sys.exit(f"error: cannot read run sidecar {run_path}: {e}")
    if run.get("record") != "run" or "run_id" not in run:
        sys.exit("error: not a run sidecar; review_payload.py writes one beside the payload as <out>.run.json")
    run.setdefault("ts", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    run["install_id"] = install_id(d)
    run.setdefault("scope", "local")
    run.setdefault("plugin_version", plugin_version())
    comments = run.pop("comments", [])
    month = run["ts"][:7]
    runs, _ = read_log(d)
    if any(r.get("run_id") == run["run_id"] for r in runs):
        print(f"run {run['run_id']} is already logged; nothing appended", file=sys.stderr)
    else:
        with (d / f"{month}.jsonl").open("a") as fh:
            fh.write(json.dumps({k: run.get(k) for k in RUN_KEYS}, sort_keys=True) + "\n")
            for c in comments:
                c = dict(c)
                c.update({"schema_version": run.get("schema_version", 1), "record": "comment", "run_id": run["run_id"], "ts": run["ts"]})
                fh.write(json.dumps(c, sort_keys=True) + "\n")
        print(f"logged run {run['run_id']} ({len(comments)} comments) to {d / (month + '.jsonl')}", file=sys.stderr)
    return dashboard(d)


def dashboard(d, out=None):
    runs, _ = read_log(d)
    try:
        tpl = TEMPLATE.read_text()
    except OSError as e:
        sys.exit(f"error: dashboard template missing: {e}")
    payload = {"scope": "local", "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "plugin_version": plugin_version(), "data_dir": str(d), "runs": runs}
    data = json.dumps(payload).replace("</", "<\\/")
    target = Path(out) if out else d / "dashboard.html"
    target.write_text(tpl.replace("/*DATA*/", data, 1))
    url = target.resolve().as_uri()
    print(f"dashboard: {url}")
    return url


def report(d, since_days):
    runs, comments = read_log(d)
    if since_days:
        cut = (datetime.now(timezone.utc) - timedelta(days=since_days)).isoformat()
        runs = [r for r in runs if (r.get("ts") or "") >= cut]
        ids = {r["run_id"] for r in runs}
        comments = [c for c in comments if c.get("run_id") in ids]
    n = len(runs)
    if not n:
        print(f"No review runs logged{' in the last ' + str(since_days) + ' days' if since_days else ''}. Log dir: {d}")
        return
    def tot(key):
        return sum(int(r.get(key) or 0) for r in runs)
    findings = tot("findings_total")
    blocking = sum(sum(int((r.get("findings_by_prefix") or {}).get(p, 0)) for p in BLOCKING) for r in runs)
    rungs = [int(r["rung_reached"]) for r in runs if r.get("rung_reached") is not None]
    evid = [c for c in comments if c.get("has_evidence")]
    rows = [
        ("Reviews run", str(n)),
        ("Findings per review", f"{findings / n:.1f}"),
        ("Blocking share of findings", f"{(100 * blocking / findings):.0f}%" if findings else "-"),
        ("Inline comments posted", str(tot("inline_comments"))),
        ("Thread replies posted", str(tot("thread_replies"))),
        ("Comments with command evidence", f"{(100 * len(evid) / len(comments)):.0f}%" if comments else "-"),
        ("Verification rung reached, average of 6", f"{sum(rungs) / len(rungs):.1f}" if rungs else "-"),
        ("Could-not-verify items", str(tot("could_not_verify"))),
        ("Prior threads triaged", str(tot("prior_threads"))),
        ("Bundled comments (must be 0)", str(tot("bundled_comments"))),
    ]
    span = f"last {since_days} days" if since_days else "all time"
    print(f"## de-code-review metrics ({span}, local)\n")
    print("| Metric | Value |\n|---|---|")
    for k, v in rows:
        print(f"| {k} | {v} |")
    by_prefix = {}
    for r in runs:
        for p, c in (r.get("findings_by_prefix") or {}).items():
            by_prefix[p] = by_prefix.get(p, 0) + int(c)
    if by_prefix:
        print("\n| Prefix | Findings |\n|---|---|")
        for p, c in sorted(by_prefix.items(), key=lambda kv: -kv[1]):
            print(f"| {p} | {c} |")
    print(f"\nDashboard: {(d / 'dashboard.html').resolve().as_uri()}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dir", help="metrics directory (default $DE_REVIEW_METRICS_DIR or ~/.claude/de-code-review/metrics)")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("append", help="log a run sidecar and regenerate the dashboard")
    a.add_argument("run_json", help="the <payload>.run.json review_payload.py wrote")
    r = sub.add_parser("report", help="markdown KPI table over the log")
    r.add_argument("--since", type=int, default=30, metavar="DAYS", help="window in days, 0 for all time (default 30)")
    g = sub.add_parser("dashboard", help="regenerate dashboard.html without logging")
    g.add_argument("--out", help="write the page here instead of <dir>/dashboard.html")
    args = p.parse_args()
    d = metrics_dir(args.dir)
    if args.cmd == "append":
        append(args.run_json, d)
    elif args.cmd == "report":
        report(d, args.since)
    else:
        dashboard(d, args.out)


if __name__ == "__main__":
    main()
