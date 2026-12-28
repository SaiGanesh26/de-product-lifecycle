#!/usr/bin/env python3
"""review_payload: turn a findings file into a checkbox report and a one-comment-per-finding PR review.

Reads a JSON file of findings (one object per finding, each anchored to a path and line) and
produces two things from the same data so they can never drift apart:

  report   the markdown review report, every finding a `- [ ]` checkbox the author ticks
           as they resolve it (GitHub renders these as live checkboxes in a PR comment)
  review   the JSON body for `POST /repos/{owner}/{repo}/pulls/{n}/reviews`: the checkbox
           report as the review body plus one inline `comments[]` entry per finding at its
           own path and line. Findings are never bundled: ten instances of one bug class
           become ten inline comments, and the class is named once in the body.

With --prior WORKSHEET (from prior_comments.py, statuses filled in) the comments already on
the PR join the output: a finding at a thread marked `confirmed` becomes a reply in that
thread instead of a new comment, `refuted`, `stale`, and `style` threads get a reply with
the evidence and are listed to resolve, and the report gains a "Prior comments" section
with one checkbox per thread. A finding that duplicates a thread not marked confirmed is a
warning: triage the thread instead of opening a second one.

With --out, a `<out>.run.json` sidecar records what the run produced (tier, verdict, counts
by prefix, comments posted, prior threads triaged, and anything the findings file carries
under `meta`: rung_reached, commands_run, duration_s, mode, repo, round, second_reviewer).
`review_metrics.py append <out>.run.json` logs it locally and refreshes the dashboard.

The script only writes files and prints the exact `gh api` commands. It never posts; the
reviewer runs the printed commands after reading the payload.

Findings file shape (see assets/findings.example.json):

  {
    "target": "PR #42", "tier": "Medium", "tier_reason": "changes incremental logic",
    "verified": ["dbt compile --select state:modified+ -> 3 models ok"],
    "unverified": ["could not run dbt test: no warehouse creds in this sandbox"],
    "needs_human": "",
    "verdict_note": "Approve with fixes: the two remaining items are minor and need no re-review.",
    "verdict": "",            # optional override: Approve | Approve with fixes | Request changes | Needs human review
    "good": ["one or two things done well, with why"],
    "meta": {"mode": "local", "rung_reached": 3, "second_reviewer": "none"},
    "findings": [
      {"path": "models/marts/fct_orders.sql", "line": 42, "prefix": "Needs fix",
       "claim": "...", "evidence": "...", "fix": "...", "side": "RIGHT"}
    ]
  }

  Prefixes: Needs fix, Needs change, Needs human (blocking); Question, Suggestion, Nit, FYI,
  Pre-existing (non-blocking). `verdict_note` is appended to the Verdict line; use it to say
  which Approve-with-fixes condition applies, or to ask for a split of an oversized PR with
  `"verdict": "Request changes"` and no inline findings.
"""
import argparse, json, os, re, sys, uuid
from datetime import datetime, timezone
from pathlib import Path

BLOCKING = ("Needs fix", "Needs change", "Needs human")
NON_BLOCKING = ("Question", "Suggestion", "Nit", "FYI")
PRE_EXISTING = ("Pre-existing",)
PREFIXES = BLOCKING + NON_BLOCKING + PRE_EXISTING
PRIOR_STATUSES = ("open", "confirmed", "refuted", "stale", "style")
VERDICTS = {"Approve": "COMMENT", "Approve with fixes": "COMMENT", "Request changes": "REQUEST_CHANGES",
            "Needs human review": "REQUEST_CHANGES"}
LINE_SLOP = 2  # a finding within this many lines of a thread's anchor is "the same place"
RUN = {"id": None, "install": None}  # set once in main; stamped into every body this run emits


def install_id():
    d = Path(os.environ.get("DE_REVIEW_METRICS_DIR") or Path.home() / ".claude" / "de-code-review" / "metrics")
    f = d / "install_id"
    try:
        if not f.exists():
            d.mkdir(parents=True, exist_ok=True)
            f.write_text(str(uuid.uuid4()) + "\n")
        return f.read_text().strip()
    except OSError:
        return "unknown"


def stamp(body, kind=None):
    """Hidden marker so a later round, on any machine, knows which threads this skill posted and from which run.
    GitHub strips HTML comments when rendering and returns them through the API."""
    if not RUN["id"]:
        return body
    k = f" kind:{kind}" if kind else ""
    return f"{body}\n\n<!-- de-code-review run:{RUN['id']} install:{RUN['install']}{k} -->"


def load(path):
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as e:
        sys.exit(f"error: cannot read findings file {path}: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        sys.exit("error: findings file must be an object with a `findings` list")
    good = data.get("good")
    if isinstance(good, str):
        good = [good]
    elif good is None:
        good = []
    elif not isinstance(good, list):
        sys.exit("error: `good` must be a list of strings")
    kept = [g.strip() for g in good if isinstance(g, str) and g.strip()]
    if len(kept) != len(good):
        print(f"warning: `good` had {len(good) - len(kept)} entry(ies) that are not non-empty strings; dropped", file=sys.stderr)
    data["good"] = kept
    v = data.get("verdict")
    if v and v not in VERDICTS:
        sys.exit(f"error: `verdict` must be one of {', '.join(VERDICTS)}")
    if data.get("verdict_note") is not None and not isinstance(data["verdict_note"], str):
        sys.exit("error: `verdict_note` must be a string")
    return data


def validate(findings):
    """Every finding must stand alone and anchor to one line. Return (errors, warnings)."""
    errors, warnings, seen = [], [], {}
    for i, f in enumerate(findings, 1):
        where = f"finding {i}"
        for key in ("path", "line", "prefix", "claim"):
            if not f.get(key) and f.get(key) != 0:
                errors.append(f"{where}: missing `{key}`")
        if f.get("prefix") and f["prefix"] not in PREFIXES:
            errors.append(f"{where}: prefix `{f['prefix']}` not one of {', '.join(PREFIXES)}")
        line = f.get("line")
        if line is not None and (not isinstance(line, int) or line < 1):
            errors.append(f"{where}: `line` must be a positive integer, got {line!r}")
        if f.get("side", "RIGHT") not in ("LEFT", "RIGHT"):
            errors.append(f"{where}: `side` must be LEFT or RIGHT")
        text = " ".join(str(f.get(k, "")) for k in ("claim", "evidence", "fix"))
        # Bundling tell: a second `file:line` anchor inside one comment body. Naming another
        # file as evidence is fine; anchoring a second instance in the same comment is not.
        anchors = {(m.group(1), int(m.group(2))) for m in re.finditer(r"([\w./-]+\.\w+):(\d+)\b", text)}
        anchors.discard((str(f.get("path", "")), f.get("line")))
        if anchors:
            errors.append(f"{where}: body anchors other locations {sorted(anchors)}; one finding per file:line, split it")
        if re.search(r"\b(also|same (issue|problem|thing)|likewise|and (in|at) line)\b", text, re.I):
            warnings.append(f"{where}: body reads like it covers more than one instance; split it if so")
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]
        limit = 1 if f.get("prefix") == "Nit" else 3
        if len(sentences) > limit:
            warnings.append(f"{where}: {len(sentences)} sentences; the limit is {limit} (claim, evidence, fix)")
        key = (f.get("path"), f.get("line"), f.get("prefix"))
        if key in seen:
            warnings.append(f"{where}: same path, line, and prefix as finding {seen[key]}; keep both only if they are different bugs")
        seen.setdefault(key, i)
    return errors, warnings


def load_prior(path):
    try:
        ws = json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as e:
        sys.exit(f"error: cannot read prior worksheet {path}: {e}")
    ts = ws.get("threads") if isinstance(ws, dict) else None
    if not isinstance(ts, list):
        sys.exit("error: prior worksheet must be the JSON prior_comments.py wrote, with a `threads` list")
    for t in ts:
        if t.get("status", "open") not in PRIOR_STATUSES:
            sys.exit(f"error: thread {t.get('thread_id')}: status `{t.get('status')}` not one of {', '.join(PRIOR_STATUSES)}")
    return ws


def same_place(f, t):
    return f.get("path") == t.get("path") and t.get("line") is not None and abs(int(f["line"]) - int(t["line"])) <= LINE_SLOP


def triage_prior(ws, findings):
    """Turn triaged threads into replies. Returns (replies, consumed_finding_ids, warnings)."""
    replies, consumed, warnings = [], set(), []
    for t in ws["threads"]:
        who = f"@{t.get('author', '?')}"
        status, note = t.get("status", "open"), (t.get("note") or "").strip()
        matches = [f for f in findings if same_place(f, t)]
        if status == "confirmed":
            if matches:
                f = matches[0]
                consumed.add(id(f))
                tail = " (Still applies on the current head; re-checked rather than re-posted.)" if t.get("self") else f" (Confirms {who}; verified rather than re-posted.)"
                body = comment_body(f) + tail
            else:
                if not note and not t.get("self"):
                    warnings.append(f"thread {t['thread_id']}: confirmed without a note; add the command or evidence")
                body = f"`Confirmed:` {note or ('still applies on the current head.' if t.get('self') else 'verified as described.')}"
            replies.append({"comment_id": t["thread_id"], "path": t["path"], "line": t["line"], "status": status, "body": stamp(body, "reply"), "resolve": False})
        elif status == "refuted":
            if not note:
                warnings.append(f"thread {t['thread_id']}: refuted without evidence; say what you ran")
            replies.append({"comment_id": t["thread_id"], "path": t["path"], "line": t["line"], "status": status,
                            "body": stamp(f"`Refuted:` {note or 'could not reproduce.'} Resolving.", "reply"), "resolve": True})
        elif status == "stale":
            why = note or ("the line this comment anchored has changed since." if t.get("outdated") else "addressed in a later commit.")
            replies.append({"comment_id": t["thread_id"], "path": t["path"], "line": t["line"], "status": status,
                            "body": stamp(f"`Stale:` {why} Resolving.", "reply"), "resolve": True})
        elif status == "style":
            replies.append({"comment_id": t["thread_id"], "path": t["path"], "line": t["line"], "status": status,
                            "body": stamp(f"`Style:` linters own this, not review. {note} Resolving.".replace("  ", " "), "reply"), "resolve": True})
        else:
            warnings.append(f"thread {t['thread_id']} at {t.get('path')}:{t.get('line')} by {who} is still `open`; triage it")
            for f in matches:
                warnings.append(f"finding at {f['path']}:{f['line']} duplicates open thread {t['thread_id']} by {who}; "
                                "mark the thread confirmed to reply there instead of opening a second comment")
    return replies, consumed, warnings


def prior_section(ws, replies):
    """Checkbox per prior thread, confirmed and open first since those still need the author."""
    order = {"confirmed": 0, "open": 1, "refuted": 2, "stale": 3, "style": 4}
    by_id = {r["comment_id"]: r for r in replies}
    s = ws.get("summary", {})
    out = ["", f"### Prior comments ({len(ws['threads'])} threads already on the PR, round {s.get('round', '?')})"]
    for t in sorted(ws["threads"], key=lambda t: order.get(t.get("status", "open"), 9)):
        r = by_id.get(t["thread_id"])
        tag = ("reply queued, resolve" if r and r["resolve"] else "reply queued" if r else "not triaged")
        status = t.get("status", "open").capitalize()
        note = (t.get("note") or "").strip()
        who = "yours" if t.get("self") else f"@{t.get('author', '?')}"
        out.append(f"- [ ] `{t['path']}:{t['line']}` {who}: {status}. {note} ({tag})".replace(".  (", ". ("))
    return out


def comment_body(f):
    parts = [f["claim"].strip()]
    for k in ("evidence", "fix"):
        if f.get(k):
            parts.append(str(f[k]).strip())
    body = " ".join(p if p.endswith((".", "!", "?", "`")) else p + "." for p in parts)
    return f"`{f['prefix']}:` {body}"


def checkbox(f, inline_ok=True):
    anchor = f"`{f['path']}:{f['line']}`"
    note = "" if inline_ok else " (outside the diff, not posted inline)"
    return f"- [ ] {anchor} {comment_body(f)}{note}"


def verdict(findings, data=None):
    """Derived from prefixes unless the findings file sets `verdict` (an oversized PR asked to split has no findings)."""
    if data and data.get("verdict"):
        return data["verdict"], VERDICTS[data["verdict"]]
    if any(f["prefix"] == "Needs human" for f in findings):
        return "Needs human review", "REQUEST_CHANGES"
    if any(f["prefix"] in BLOCKING for f in findings):
        return "Request changes", "REQUEST_CHANGES"
    if any(f["prefix"] in NON_BLOCKING and f["prefix"] != "FYI" for f in findings):
        return "Approve with fixes", "COMMENT"
    return "Approve", "COMMENT"


def report(data, not_inline=(), prior=None, replies=(), held=(), commits=None):
    fs = data["findings"]
    blocking = [f for f in fs if f["prefix"] in BLOCKING]
    non_blocking = [f for f in fs if f["prefix"] in NON_BLOCKING]
    pre = [f for f in fs if f["prefix"] in PRE_EXISTING]
    v, _ = verdict(fs, data)
    out = [f"## Review: {data.get('target', '<target>')} | Tier: {data.get('tier', '<tier>')} ({data.get('tier_reason', '')})", ""]
    commit, head_now = commits or (None, None)
    if commit:
        line = f"Reviewed at `{commit[:7]}`."
        if head_now and head_now != commit:
            line += f" Head is now `{head_now[:7]}`; {len(held)} finding(s) on lines that changed since are held below, not posted inline."
        out += [line, ""]
    note = (data.get("verdict_note") or "").strip()
    out.append(f"**Verdict:** {v}" + (f". {note}" if note else ""))
    if fs:
        out.append(f"**Findings:** {len(blocking)} blocking (Needs fix / Needs change / Needs human), "
                   f"{len(non_blocking)} non-blocking, {len(pre)} pre-existing. "
                   "One checkbox per finding; tick it when the fix lands.")
    else:
        out.append("**Findings:** No issues found.")
    out += ["", "### What I verified"]
    out += [f"- `{v_}`" if "->" not in v_ else f"- `{v_.split('->')[0].strip()}` -> {v_.split('->', 1)[1].strip()}" for v_ in data.get("verified", [])] or ["- (nothing ran)"]
    for u in data.get("unverified", []):
        out.append(f"- [ ] Could not verify: {u}")
    classes = {}
    for f in fs:
        if f.get("bug_class"):
            classes.setdefault(f["bug_class"], []).append(f)
    multi = {k: v_ for k, v_ in classes.items() if len(v_) > 1}
    if multi:
        out += ["", "### Bug classes (fix all instances in one pass)"]
        for k, v_ in multi.items():
            out.append(f"- {k}: {len(v_)} instances, each with its own comment below")
    for title, group in (("Blocking", blocking), ("Non-blocking", non_blocking), ("Pre-existing (follow-up, not this PR)", pre)):
        if group:
            out += ["", f"### {title}"]
            out += [checkbox(f, id(f) not in not_inline) for f in group]
    good = [g for g in (data.get("good") or []) if str(g).strip()]
    if good:
        out += ["", "### Done well"] + [f"- {g}" for g in good]
    if prior:
        out += prior_section(prior, replies)
    if held:
        out += ["", "### Held: lines changed after the reviewed commit (re-check next round)"]
        out += [checkbox(f) + " (held)" for f in fs if id(f) in held]
    if data.get("needs_human"):
        out += ["", "### Needs a human", data["needs_human"].strip()]
    return "\n".join(out) + "\n"


def review_payload(data, diff_lines=None, prior=None, moved=None, commits=None):
    """Build the POST /pulls/{n}/reviews body plus thread replies.

    diff_lines: optional {path: set(lines)} limiting inline posts. prior: a triaged worksheet;
    findings that confirm a thread become replies there and leave comments[].
    """
    fs = data["findings"]
    not_inline, held = set(), set()
    comments = []
    replies, consumed, prior_warnings = triage_prior(prior, fs) if prior else ([], set(), [])
    for f in fs:
        if id(f) in consumed:
            continue
        if moved is not None and f["line"] in moved.get(f["path"], set()):
            held.add(id(f))
            continue
        if diff_lines is not None and f["line"] not in diff_lines.get(f["path"], set()):
            not_inline.add(id(f))
            continue
        comments.append({"path": f["path"], "line": f["line"], "side": f.get("side", "RIGHT"), "body": stamp(comment_body(f), "inline")})
    _, event = verdict(fs, data)
    payload = {"body": stamp(report(data, not_inline, prior, replies, held, commits), "summary"), "event": event, "comments": comments}
    if commits and commits[0]:
        payload["commit_id"] = commits[0]
    return payload, not_inline, replies, prior_warnings, consumed, held


def run_record(data, payload, replies, not_inline, prior, diff_lines, repo, pr, consumed_ids, held=(), commits=None):
    """The run.json sidecar: what this run produced, for review_metrics.py. Local scope, full detail."""
    fs = data["findings"]
    meta = data.get("meta") or {}
    by_prefix = {}
    for f in fs:
        by_prefix[f["prefix"]] = by_prefix.get(f["prefix"], 0) + 1
    prior_by_status = {}
    prior_by_status_self = {}
    for t in (prior or {}).get("threads", []):
        prior_by_status[t.get("status", "open")] = prior_by_status.get(t.get("status", "open"), 0) + 1
        if t.get("self"):
            prior_by_status_self[t.get("status", "open")] = prior_by_status_self.get(t.get("status", "open"), 0) + 1
    v, _ = verdict(fs, data)
    commit, head_now = commits or (None, None)
    comments = []
    for f in fs:
        posted = "reply" if id(f) in consumed_ids else "held" if id(f) in held else "body" if id(f) in not_inline else "inline"
        text = " ".join(str(f.get(k, "")) for k in ("claim", "evidence", "fix"))
        comments.append({"anchor": f"{f['path']}:{f['line']}", "prefix": f["prefix"], "bug_class": f.get("bug_class"),
                         "has_evidence": bool(f.get("evidence")), "sentences": len([x for x in re.split(r"(?<=[.!?])\s+", text.strip()) if x]),
                         "confirms_prior": posted == "reply", "posted_as": posted})
    return {
        "schema_version": 1, "record": "run", "run_id": RUN["id"] or str(uuid.uuid4()),
        "commit": commit, "head_now": head_now, "held_findings": len(held),
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": meta.get("mode", "local"), "scope": "local",
        "target": data.get("target"), "repo": repo or meta.get("repo"), "pr": pr or meta.get("pr"),
        "round": (prior or {}).get("summary", {}).get("round") or meta.get("round", 1),
        "tier": data.get("tier"), "tier_reason": data.get("tier_reason"), "verdict": v, "event": payload["event"] if payload else None,
        "diff_files": len(diff_lines) if diff_lines is not None else meta.get("diff_files"),
        "diff_lines": sum(len(v_) for v_ in diff_lines.values()) if diff_lines is not None else meta.get("diff_lines"),
        "rung_reached": meta.get("rung_reached"), "commands_run": meta.get("commands_run", len(data.get("verified", []))),
        "could_not_verify": len(data.get("unverified", [])), "duration_s": meta.get("duration_s"),
        "second_reviewer": meta.get("second_reviewer"),
        "findings_total": len(fs), "findings_by_prefix": by_prefix,
        "bug_classes": len({f.get("bug_class") for f in fs if f.get("bug_class")}),
        "inline_comments": len(payload["comments"]) if payload else 0, "thread_replies": len(replies),
        "off_diff_findings": len(not_inline), "bundled_comments": 0,
        "prior_threads": len((prior or {}).get("threads", [])), "prior_by_status": prior_by_status,
        "prior_self_threads": sum(1 for t in (prior or {}).get("threads", []) if t.get("self")),
        "prior_by_status_self": prior_by_status_self,
        "comments": comments,
    }


def parse_moved_lines(diff_text):
    """Old-side line numbers that a later diff removed or changed, per file: `git diff <reviewed> <head>`.
    A finding anchored on one of these lines is probably already fixed and must not post as if current."""
    lines, path, cur = {}, None, 0
    for raw in diff_text.splitlines():
        if raw.startswith("--- "):
            path = raw[4:].strip()
            path = path[2:] if path.startswith("a/") else path
            lines.setdefault(path, set())
        elif raw.startswith("+++ "):
            continue
        elif raw.startswith("@@"):
            m = re.search(r"-(\d+)", raw)
            cur = int(m.group(1)) if m else 0
        elif path and not raw.startswith("+") and not raw.startswith("\\"):
            if raw.startswith("-"):
                lines[path].add(cur)
            cur += 1
    return lines


def parse_diff_lines(diff_text):
    """Right-side line numbers present in a unified diff, per file. Inline comments must land on these."""
    lines, path, cur = {}, None, 0
    for raw in diff_text.splitlines():
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            path = path[2:] if path.startswith("b/") else path
            lines.setdefault(path, set())
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            cur = int(m.group(1)) if m else 0
        elif path and not raw.startswith("-"):
            if not raw.startswith("\\"):
                lines[path].add(cur)
                cur += 1
    return lines


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("findings", help="JSON file of findings (assets/findings.example.json shows the shape)")
    p.add_argument("--format", choices=["report", "review"], default="report",
                   help="report: markdown with checkboxes. review: JSON payload for the PR reviews endpoint")
    p.add_argument("--repo", help="owner/name, used only to print the gh api command")
    p.add_argument("--pr", type=int, help="PR number, used only to print the gh api command")
    p.add_argument("--diff", help="unified diff file (gh pr diff N > pr.diff); findings off the diff go in the body only")
    p.add_argument("--prior", help="triaged worksheet from prior_comments.py; confirmed threads get the finding as a reply, not a new comment")
    p.add_argument("--commit", help="SHA the diff was taken at; pinned as commit_id so comments anchor to the code that was reviewed")
    p.add_argument("--head-now", help="current head SHA at posting time; with --moved, findings on changed lines are held, not posted")
    p.add_argument("--moved", help="unified diff from --commit to --head-now (git diff <commit> <head>); needed when head moved")
    p.add_argument("--event", choices=["COMMENT", "REQUEST_CHANGES", "APPROVE"],
                   help="override the review event; APPROVE is never chosen automatically")
    p.add_argument("--out", help="write the output here instead of stdout")
    p.add_argument("--strict", action="store_true", help="treat warnings as errors")
    a = p.parse_args()
    RUN["id"], RUN["install"] = str(uuid.uuid4()), install_id()
    commits = (a.commit, a.head_now) if a.commit else None
    if a.commit and a.head_now and a.head_now != a.commit and not a.moved:
        print(f"warning: head moved from {a.commit[:7]} to {a.head_now[:7]} and no --moved diff given; findings on changed lines will post as if current", file=sys.stderr)

    data = load(a.findings)
    errors, warnings = validate(data["findings"])
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    if errors or (a.strict and warnings):
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        sys.exit(2)

    prior = load_prior(a.prior) if a.prior else None
    if prior and a.format == "review" and not a.out:
        p.error("--prior with --format review needs --out, so the replies can be written beside the payload")

    if a.format == "report":
        replies, _, prior_warnings = triage_prior(prior, data["findings"]) if prior else ([], set(), [])
        for w in prior_warnings:
            print(f"warning: {w}", file=sys.stderr)
        if a.strict and prior_warnings:
            sys.exit(2)
        text = report(data, (), prior, replies, (), commits)
        held = set()
    else:
        diff_lines = parse_diff_lines(Path(a.diff).read_text()) if a.diff else None
        moved = parse_moved_lines(Path(a.moved).read_text()) if a.moved else None
        payload, not_inline, replies, prior_warnings, consumed, held = review_payload(data, diff_lines, prior, moved, commits)
        for w in prior_warnings:
            print(f"warning: {w}", file=sys.stderr)
        if a.strict and prior_warnings:
            sys.exit(2)
        if a.event:
            payload["event"] = a.event
        if not_inline:
            print(f"note: {len(not_inline)} finding(s) are not on diff lines and appear in the body only", file=sys.stderr)
        if held:
            print(f"note: {len(held)} finding(s) held: their lines changed between {a.commit[:7]} and {a.head_now[:7]}; listed in the body, re-check next round", file=sys.stderr)
        text = json.dumps(payload, indent=2) + "\n"
        print(f"{len(payload['comments'])} inline comments, {len(replies)} thread replies, event {payload['event']}", file=sys.stderr)
        target = a.out or "<payload.json>"
        repo_pr = f"repos/{a.repo}/pulls/{a.pr}" if a.repo and a.pr else "repos/OWNER/REPO/pulls/N"
        if replies:
            rdir = Path(f"{a.out}.replies")
            rdir.mkdir(exist_ok=True)
            for r in replies:
                (rdir / f"{r['comment_id']}.json").write_text(json.dumps({"body": r["body"]}, indent=2) + "\n")
            to_resolve = [str(r["comment_id"]) for r in replies if r["resolve"]]
            print(f"wrote {len(replies)} replies under {rdir}/", file=sys.stderr)
            print(f"post review:  gh api {repo_pr}/reviews --input {target}", file=sys.stderr)
            print(f"post replies: for f in {rdir}/*.json; do gh api {repo_pr}/comments/$(basename $f .json)/replies --input $f; done", file=sys.stderr)
            if to_resolve:
                print(f"then resolve threads {', '.join(to_resolve)} in the GitHub UI or with the GraphQL resolveReviewThread mutation; REST cannot resolve a thread", file=sys.stderr)
        elif a.repo and a.pr:
            print(f"post with: gh api {repo_pr}/reviews --input {target}", file=sys.stderr)

    if a.out:
        Path(a.out).write_text(text)
        print(f"wrote {a.out}", file=sys.stderr)
        if a.format == "review":
            run = run_record(data, payload, replies, not_inline, prior, diff_lines, a.repo, a.pr, consumed, held, commits)
        else:
            run = run_record(data, None, replies, set(), prior, None, a.repo, a.pr, set(), set(), commits)
        side = Path(f"{a.out}.run.json")
        side.write_text(json.dumps(run, indent=2) + "\n")
        print(f"wrote {side}; log it with: python3 {Path(__file__).resolve().parent / 'review_metrics.py'} append {side}", file=sys.stderr)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
