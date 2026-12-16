#!/usr/bin/env python3
"""prior_comments: turn the review comments already on a PR into a triage worksheet.

A PR that a bot or a colleague has already reviewed carries findings you should not
re-post, refute with evidence, or mark stale, rather than hunt for again. This script
groups the PR's review comments into threads and writes a worksheet the reviewer fills in
after their own pass: one entry per thread with a `status` (open, confirmed, refuted,
stale, style) and a `note` holding the evidence. `review_payload.py --prior worksheet.json`
then turns the worksheet into thread replies, a "Prior comments" section in the report,
and a list of threads to resolve.

Two modes keep the second reviewer unanchored:

  --peek      counts only: threads, authors, bots vs humans, paths with threads, the
              round number, and the last commit reviewed. No comment bodies. Safe to run
              at Step 0 before your own pass.
  (default)   the full worksheet with bodies, for Step 4 after your own findings exist.

Input is either --comments FILE (the JSON array from
`gh api --paginate repos/{owner}/{repo}/pulls/{n}/comments`) or --repo and --pr, in which
case the script runs that gh command itself. It reads only; it never posts or resolves.
"""
import argparse, json, subprocess, sys
from pathlib import Path

STATUSES = ("open", "confirmed", "refuted", "stale", "style")


def parse_concatenated(text):
    """gh api --paginate prints one JSON array per page back to back; join them."""
    dec, items, i = json.JSONDecoder(), [], 0
    text = text.strip()
    while i < len(text):
        obj, j = dec.raw_decode(text, i)
        items.extend(obj if isinstance(obj, list) else [obj])
        i = j
        while i < len(text) and text[i].isspace():
            i += 1
    return items


def fetch(repo, pr):
    cmd = ["gh", "api", "--paginate", f"repos/{repo}/pulls/{pr}/comments"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"error: {' '.join(cmd)} failed: {r.stderr.strip()}")
    return parse_concatenated(r.stdout)


def is_bot(user):
    login = (user or {}).get("login", "")
    return (user or {}).get("type") == "Bot" or login.endswith("[bot]")


def threads(comments):
    roots, replies = {}, {}
    for c in comments:
        if c.get("in_reply_to_id"):
            replies.setdefault(c["in_reply_to_id"], []).append(c)
        else:
            roots[c["id"]] = c
    out = []
    for cid, c in sorted(roots.items(), key=lambda kv: kv[1].get("created_at", "")):
        user = c.get("user") or {}
        line = c.get("line")
        out.append({
            "thread_id": cid,
            "path": c.get("path"),
            "line": line if line is not None else c.get("original_line"),
            "outdated": line is None,
            "side": c.get("side", "RIGHT"),
            "author": user.get("login", "?"),
            "bot": is_bot(user),
            "review_id": c.get("pull_request_review_id"),
            "commit_id": (c.get("commit_id") or "")[:7],
            "created_at": c.get("created_at", ""),
            "replies": len(replies.get(cid, [])),
            "last_reply_by": (replies[cid][-1].get("user") or {}).get("login") if replies.get(cid) else None,
            "url": c.get("html_url", ""),
            "body": (c.get("body") or "").strip(),
            "status": "open",
            "note": "",
        })
    return out


def summary(ts):
    reviews = {t["review_id"] for t in ts if t["review_id"]}
    latest = max(ts, key=lambda t: t["created_at"]) if ts else None
    return {
        "threads": len(ts),
        "by_author": {a: sum(1 for t in ts if t["author"] == a) for a in sorted({t["author"] for t in ts})},
        "bot_threads": sum(1 for t in ts if t["bot"]),
        "human_threads": sum(1 for t in ts if not t["bot"]),
        "outdated_threads": sum(1 for t in ts if t["outdated"]),
        "paths": sorted({t["path"] for t in ts if t["path"]}),
        "round": len(reviews) + 1,
        "last_commit_reviewed": latest["commit_id"] if latest else None,
    }


def worksheet_md(ws):
    s = ws["summary"]
    out = [f"# Prior comments: {s['threads']} threads, round {s['round']}", ""]
    if s["last_commit_reviewed"]:
        out.append(f"Last commit reviewed: `{s['last_commit_reviewed']}`. New diff since then: "
                   f"`git diff {s['last_commit_reviewed']}...HEAD`.")
        out.append("")
    for t in ws["threads"]:
        who = f"@{t['author']}" + (" (bot)" if t["bot"] else "")
        flags = " ".join(f for f in (("outdated" if t["outdated"] else ""), (f"{t['replies']} replies" if t["replies"] else "")) if f)
        out.append(f"## {t['thread_id']} `{t['path']}:{t['line']}` {who} {('[' + flags + ']') if flags else ''}".rstrip())
        body = t["body"] if len(t["body"]) <= 700 else t["body"][:700] + " ..."
        out += ["", body, "", f"status: {t['status']}    note: {t['note'] or '(fill after verifying)'}", ""]
    return "\n".join(out) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--comments", help="JSON file: output of gh api --paginate repos/O/R/pulls/N/comments")
    src.add_argument("--repo", help="owner/name; with --pr the script runs gh api itself")
    p.add_argument("--pr", type=int, help="PR number, with --repo")
    p.add_argument("--peek", action="store_true", help="print counts only, no comment bodies (safe before your own pass)")
    p.add_argument("--format", choices=["json", "md"], default="json", help="worksheet as JSON to fill in, or markdown to read")
    p.add_argument("--out", help="write the worksheet here instead of stdout")
    a = p.parse_args()
    if a.repo and not a.pr:
        p.error("--repo needs --pr")

    if a.comments:
        try:
            comments = parse_concatenated(Path(a.comments).read_text())
        except (OSError, json.JSONDecodeError) as e:
            sys.exit(f"error: cannot read {a.comments}: {e}")
    else:
        comments = fetch(a.repo, a.pr)
    ts = threads(comments)
    ws = {"summary": summary(ts), "statuses": list(STATUSES), "threads": ts}

    if a.peek:
        s = ws["summary"]
        print(f"{s['threads']} prior threads ({s['bot_threads']} bot, {s['human_threads']} human, "
              f"{s['outdated_threads']} outdated), round {s['round']}")
        for author, n in s["by_author"].items():
            print(f"  @{author}: {n}")
        if s["paths"]:
            print("  paths with threads: " + ", ".join(s["paths"]))
        if s["last_commit_reviewed"]:
            print(f"  last commit reviewed: {s['last_commit_reviewed']}  (new diff: git diff {s['last_commit_reviewed']}...HEAD)")
        return

    text = json.dumps(ws, indent=2) + "\n" if a.format == "json" else worksheet_md(ws)
    if a.out:
        Path(a.out).write_text(text)
        print(f"wrote {a.out}: {len(ts)} threads to triage", file=sys.stderr)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
