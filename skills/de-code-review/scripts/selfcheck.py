#!/usr/bin/env python3
"""selfcheck: deterministic checks on this skill's scripts, against the bundled fixtures.

Model-behaviour evals live under the plugin's evals/ and cost model calls; these do not. Run
this after touching any script in this folder. Exit 0 when every check passes, 1 otherwise,
and it prints one line per check. It writes only under a temporary directory.

Checks: payload shape and one inline comment per finding; a bundled body is refused; off-diff
findings move to the body; a confirmed prior thread turns the matching finding into a reply;
the self thread is flagged, sorted first, and gets a "still applies" reply; an open thread at a
finding's line warns and fails under --strict; held findings when head moved; every body
carries the marker; the metrics log holds one run and five comment lines after a double
append; the dashboard renders with the data embedded.
"""
import argparse, json, os, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
PY = [sys.executable, "-I"]
FAILS = []


def run(args, env=None, ok_codes=(0,)):
    r = subprocess.run(PY + args, capture_output=True, text=True, env={**os.environ, **(env or {})})
    if r.returncode not in ok_codes:
        FAILS.append(f"{' '.join(map(str, args[:2]))} exited {r.returncode}: {r.stderr.strip()[:200]}")
    return r


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        mdir = t / "metrics"; mdir.mkdir()
        (mdir / "install_id").write_text("00000000-0000-4000-8000-000000000000\n")
        env = {"DE_REVIEW_METRICS_DIR": str(mdir)}
        payload_py, prior_py, metrics_py = HERE / "review_payload.py", HERE / "prior_comments.py", HERE / "review_metrics.py"
        findings, triage, comments = ASSETS / "findings.example.json", ASSETS / "prior_triage.example.json", ASSETS / "prior_comments.example.json"

        # 1. plain review payload: one inline comment per finding
        out = t / "p1.json"
        run([payload_py, findings, "--format", "review", "--repo", "o/r", "--pr", "1", "--out", out], env)
        d = json.loads(out.read_text()); n = len(json.loads(findings.read_text())["findings"])
        check("one inline comment per finding", len(d["comments"]) == n, f"{len(d['comments'])} vs {n}")
        check("every inline body carries the marker", all("<!-- de-code-review run:" in c["body"] for c in d["comments"]))
        check("summary body carries the marker", "kind:summary -->" in d["body"])
        check("no commit_id without --commit", "commit_id" not in d)
        check("verdict_note appended to the Verdict line", "**Verdict:** Request changes. Two blocking items" in d["body"])
        gs = t / "good_str.json"
        gs.write_text(json.dumps({"target": "x", "tier": "Low", "tier_reason": "t", "good": "Clean grain.", "verdict": "Approve",
                                  "verdict_note": "Nothing left for the author.", "findings": []}))
        r = run([payload_py, gs], env)
        check("good given as a string becomes one bullet", r.stdout.count("- Clean grain.") == 1 and "- C\n" not in r.stdout)
        check("verdict override with no findings", "**Verdict:** Approve. Nothing left" in r.stdout)

        # 2. bundled body refused
        bad = t / "bad.json"
        bad.write_text(json.dumps({"target": "x", "tier": "Low", "tier_reason": "t", "findings": [
            {"path": "a.sql", "line": 3, "prefix": "Needs fix", "claim": "Lookback too short here and in b.sql:9 also.", "fix": "widen"}]}))
        r = run([payload_py, bad], env, ok_codes=(2,))
        check("bundled finding exits 2", r.returncode == 2 and "anchors other locations" in r.stderr)

        # 3. off-diff findings go to the body
        diff = t / "pr.diff"
        diff.write_text("diff --git a/models/marts/fct_orders.sql b/models/marts/fct_orders.sql\n--- a/models/marts/fct_orders.sql\n+++ b/models/marts/fct_orders.sql\n@@ -40,3 +40,4 @@\n x\n+y\n z\n w\n")
        out = t / "p2.json"
        run([payload_py, findings, "--format", "review", "--diff", diff, "--out", out], env)
        check("off-diff findings move to the body", len(json.loads(out.read_text())["comments"]) == 1)

        # 4. prior threads: worksheet, self flag, replies
        ws = t / "ws.json"
        run([prior_py, "--comments", comments, "--out", ws], env)
        w = json.loads(ws.read_text()); selfs = [x for x in w["threads"] if x["self"]]
        check("self thread detected from marker", len(selfs) == 1 and selfs[0]["thread_id"] == 9006)
        check("marker stripped from worksheet body", all("<!--" not in x["body"] for x in w["threads"]))
        peek = run([prior_py, "--comments", comments, "--peek"], env).stdout
        check("peek reports yours", "1 of yours from round" in peek)
        md = run([prior_py, "--comments", comments, "--format", "md"], env).stdout
        check("self thread sorted first in worksheet", md.index("9006") < md.index("9001"))
        out = t / "p3.json"
        run([payload_py, findings, "--format", "review", "--prior", triage, "--out", out], env)
        d = json.loads(out.read_text()); rdir = Path(str(out) + ".replies")
        check("confirmed threads consume matching findings", len(d["comments"]) == n - 2, f"{len(d['comments'])}")
        check("replies written one per thread", rdir.exists() and len(list(rdir.glob("*.json"))) == 5)
        check("self thread reply says still applies", "Still applies" in json.loads((rdir / "9006.json").read_text())["body"])
        check("refuted reply ends with Resolving", json.loads((rdir / "9003.json").read_text())["body"].rstrip().endswith("-->") and "Resolving." in json.loads((rdir / "9003.json").read_text())["body"])

        # 5. open thread at a finding's line warns; strict fails
        w2 = json.loads(ws.read_text()); ws2 = t / "ws_open.json"; ws2.write_text(json.dumps(w2))
        r = run([payload_py, findings, "--prior", ws2], env)
        check("open duplicate thread warns", "duplicates open thread" in r.stderr)
        r = run([payload_py, findings, "--prior", ws2, "--strict"], env, ok_codes=(2,))
        check("strict exits 2 on open threads", r.returncode == 2)

        # 6. commit pinning and held findings
        moved = t / "moved.diff"
        moved.write_text("diff --git a/models/marts/fct_order_items.sql b/models/marts/fct_order_items.sql\n--- a/models/marts/fct_order_items.sql\n+++ b/models/marts/fct_order_items.sql\n@@ -30,3 +30,3 @@\n x\n-old\n+new\n z\n")
        out = t / "p4.json"
        run([payload_py, findings, "--format", "review", "--commit", "7f3a1c9e0", "--head-now", "def45670", "--moved", moved, "--out", out], env)
        d = json.loads(out.read_text()); side = json.loads(Path(str(out) + ".run.json").read_text())
        check("commit_id pinned", d.get("commit_id") == "7f3a1c9e0")
        check("finding on changed line held", side["held_findings"] == 1 and "### Held" in d["body"])
        check("held finding not posted inline", all(not (c["path"].endswith("fct_order_items.sql") and c["line"] == 31) for c in d["comments"]))

        # 7. metrics: double append logs once; dashboard renders
        side_path = Path(str(out) + ".run.json")
        run([metrics_py, "append", side_path], env); run([metrics_py, "append", side_path], env)
        lines = [json.loads(l) for f in mdir.glob("*.jsonl") for l in f.read_text().splitlines() if l.strip()]
        check("one run line after double append", sum(1 for l in lines if l["record"] == "run") == 1)
        check("one comment line per finding", sum(1 for l in lines if l["record"] == "comment") == n)
        rep = run([metrics_py, "report", "--since", "0"], env).stdout
        check("report shows bundled 0", "| Bundled comments (must be 0) | 0 |" in rep)
        dash_file = mdir / "dashboard.html"
        dash = dash_file.read_text() if dash_file.exists() else ""
        check("dashboard rendered with data embedded", bool(dash) and "/*DATA*/" not in dash and '"runs": [' in dash)

    print(f"\n{'all checks passed' if not FAILS else str(len(FAILS)) + ' check(s) failed'}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
