#!/usr/bin/env python3
"""Stops private things from leaving this computer: tokens, price data, account files, a hidden email.

It reads every commit that is about to be uploaded, because something added and then deleted is still
in the history. Turn it on once with:  git config core.hooksPath ops/hooks
Look at the whole history by hand with:  python3 ops/check_private.py
It needs nothing but Python and git, and it never prints what it found, only where."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PRIVATE = re.compile(r"(^|/)\.env|\.nosync|(^|/)simulator[^/]*\.(html|json|png)$|^(data|state|signals|rankings)[^/]*/|^archive/v5-download"
                     r"|s1_trades|\.(parquet|pkl|zip|bundle|pem|key)$")
TOKEN = re.compile(r"eyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}|gh[pousr]_\w{30,}|github_pat_\w{30,}|sk-ant-[\w-]{20,}|AKIA[0-9A-Z]{16}")
ZERO = re.compile(r"^0+$")


def _git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=root, capture_output=True)
    if r.returncode:
        raise SystemExit(f"git {args[0]} failed, so nothing could be checked: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout.decode(errors="replace")


def _own_secrets(root: Path) -> dict[str, str]:
    path = root / ".env"
    if not path.exists():
        return {}
    pairs = (line.partition("=") for line in path.read_text().splitlines() if "=" in line and not line.startswith("#"))
    found = {name.strip(): value.strip().strip("'\"") for name, _, value in pairs}
    return {name: value for name, value in found.items() if len(value) >= 8}


def problems(root: Path, revisions: list[str], emails: bool = True) -> list[str]:
    """What is private in these commits. An empty list means that they may be uploaded."""
    names = sorted(set(filter(None, _git(root, "log", "--format=", "--name-only", "-z", *revisions).replace("\n", "\0").split("\0"))))
    out = [f"{n} is a private file" for n in names if PRIVATE.search(n)]
    text = _git(root, "log", "-p", "--text", "--format=%B", *revisions)
    out += [f"the value of {name} from .env is in a commit" for name, value in _own_secrets(root).items() if value in text]
    if TOKEN.search(text) and not any("from .env" in x for x in out):
        out.append("something that looks like an access token is in a commit")
    mine = subprocess.run(["git", "config", "user.email"], cwd=root, capture_output=True, text=True).stdout.strip()
    if emails and mine.endswith("@users.noreply.github.com"):
        used = set(_git(root, "log", "--format=%ae%n%ce", *revisions).split())
        if any(not e.endswith(("@users.noreply.github.com", "noreply@github.com")) for e in used):
            out.append("a commit shows an email address that is not GitHub's private one")
    return out


def main() -> int:
    root = Path(_git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    checks, emails = [["HEAD"]], True
    if sys.argv[1:] == ["--pre-push"]:
        checks = []
        for line in sys.stdin:                      # git says: local ref, local commit, remote ref, remote commit
            _, local, _, remote = line.split()
            if not ZERO.match(local):
                checks.append([local, "--not", "--remotes"] if ZERO.match(remote) else [local, f"^{remote}"])
    elif sys.argv[1:] == ["--files-only"]:
        emails = False
    found = [p for c in checks for p in problems(root, c, emails)]
    for p in dict.fromkeys(found):
        print(f"PRIVATE: {p}", file=sys.stderr)
    if found:
        print("Nothing was uploaded. Taking the file out in a new commit is not enough, because the old commit still holds it.", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
