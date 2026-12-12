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

The script only writes files and prints the exact `gh api` command. It never posts; the
reviewer runs the printed command after reading the payload.

Findings file shape (see templates/findings.example.json):

  {
    "target": "PR #42", "tier": "Medium", "tier_reason": "changes incremental logic",
    "verified": ["dbt compile --select state:modified+ -> 3 models ok"],
    "unverified": ["could not run dbt test: no warehouse creds in this sandbox"],
    "needs_human": "",
    "findings": [
      {"path": "models/marts/fct_orders.sql", "line": 42, "prefix": "Needs fix",
       "claim": "...", "evidence": "...", "fix": "...", "side": "RIGHT"}
    ]
  }
"""
import argparse, json, re, sys
from pathlib import Path

BLOCKING = ("Needs fix", "Needs change", "Needs human")
NON_BLOCKING = ("Question", "Suggestion", "Nit")
PRE_EXISTING = ("Pre-existing",)
PREFIXES = BLOCKING + NON_BLOCKING + PRE_EXISTING


def load(path):
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as e:
        sys.exit(f"error: cannot read findings file {path}: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        sys.exit("error: findings file must be an object with a `findings` list")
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


def verdict(findings):
    if any(f["prefix"] == "Needs human" for f in findings):
        return "Needs human review", "REQUEST_CHANGES"
    if any(f["prefix"] in BLOCKING for f in findings):
        return "Request changes", "REQUEST_CHANGES"
    if any(f["prefix"] in NON_BLOCKING for f in findings):
        return "Approve with fixes", "COMMENT"
    return "Approve", "COMMENT"


def report(data, not_inline=()):
    fs = data["findings"]
    blocking = [f for f in fs if f["prefix"] in BLOCKING]
    non_blocking = [f for f in fs if f["prefix"] in NON_BLOCKING]
    pre = [f for f in fs if f["prefix"] in PRE_EXISTING]
    v, _ = verdict(fs)
    out = [f"## Review: {data.get('target', '<target>')} | Tier: {data.get('tier', '<tier>')} ({data.get('tier_reason', '')})", ""]
    out.append(f"**Verdict:** {v}")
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
    if data.get("needs_human"):
        out += ["", "### Needs a human", data["needs_human"].strip()]
    return "\n".join(out) + "\n"


def review_payload(data, diff_lines=None):
    """Build the POST /pulls/{n}/reviews body. diff_lines: optional {path: set(lines)} limiting inline posts."""
    fs = data["findings"]
    not_inline = set()
    comments = []
    for f in fs:
        if diff_lines is not None and f["line"] not in diff_lines.get(f["path"], set()):
            not_inline.add(id(f))
            continue
        comments.append({"path": f["path"], "line": f["line"], "side": f.get("side", "RIGHT"), "body": comment_body(f)})
    _, event = verdict(fs)
    return {"body": report(data, not_inline), "event": event, "comments": comments}, not_inline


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
    p.add_argument("findings", help="JSON file of findings (templates/findings.example.json shows the shape)")
    p.add_argument("--format", choices=["report", "review"], default="report",
                   help="report: markdown with checkboxes. review: JSON payload for the PR reviews endpoint")
    p.add_argument("--repo", help="owner/name, used only to print the gh api command")
    p.add_argument("--pr", type=int, help="PR number, used only to print the gh api command")
    p.add_argument("--diff", help="unified diff file (gh pr diff N > pr.diff); findings off the diff go in the body only")
    p.add_argument("--event", choices=["COMMENT", "REQUEST_CHANGES", "APPROVE"],
                   help="override the review event; APPROVE is never chosen automatically")
    p.add_argument("--out", help="write the output here instead of stdout")
    p.add_argument("--strict", action="store_true", help="treat warnings as errors")
    a = p.parse_args()

    data = load(a.findings)
    errors, warnings = validate(data["findings"])
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    if errors or (a.strict and warnings):
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        sys.exit(2)

    if a.format == "report":
        text = report(data)
    else:
        diff_lines = parse_diff_lines(Path(a.diff).read_text()) if a.diff else None
        payload, not_inline = review_payload(data, diff_lines)
        if a.event:
            payload["event"] = a.event
        if not_inline:
            print(f"note: {len(not_inline)} finding(s) are not on diff lines and appear in the body only", file=sys.stderr)
        text = json.dumps(payload, indent=2) + "\n"
        print(f"{len(payload['comments'])} inline comments, event {payload['event']}", file=sys.stderr)
        target = a.out or "<payload.json>"
        if a.repo and a.pr:
            print(f"post with: gh api repos/{a.repo}/pulls/{a.pr}/reviews --input {target}", file=sys.stderr)

    if a.out:
        Path(a.out).write_text(text)
        print(f"wrote {a.out}", file=sys.stderr)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
