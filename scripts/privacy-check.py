"""privacy-check.py [--history]: find personal details before this repo is shared or made public.

Looks through every file git tracks (with --history, every version ever committed) for:
  - home-network and Tailscale addresses, the tailnet name, home-folder paths
  - things shaped like secrets: tokens, HA webhook IDs, Civic Display picture tokens, passwords
  - email addresses
  - your own private words, from ~/.config/x4-display/private-terms.txt (one per line).
    That list lives outside the repo on purpose, because the list itself is private.
Prints each hit with its file and line. Exit 0 = nothing found, 1 = something to look at.
What each known hit means, and what to do about it: PRIVACY.md.
Adapted from x4-display's scripts/privacy-check.py; it reads the same private-words file.
usage: python3 scripts/privacy-check.py            # the files as they are now
       python3 scripts/privacy-check.py --history  # also every old version (git log -p)
"""
import os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = re.compile(r"\.(ttf|otf|png)$|^PRIVACY\.md$|^scripts/privacy-check\.py$")
CHECKS = [
    ("home network address", r"\b(?:192\.168|10)\.\d{1,3}\.\d{1,3}(?:\.\d{1,3})?\b|\b172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}\b"),
    ("Tailscale address", r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b"),
    ("Tailscale network name", r"\b[\w-]+\.ts\.net\b|\btail[0-9a-f]{4,}\b"),
    ("home folder path", r"/Volumes/[\w-]+|/Users/[\w-]+"),
    ("email address", r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    ("token or key", r"\beyJ[\w-]{20,}|\b(?:HA_TOKEN|TOKEN|PASSWORD|SECRET|API_KEY)\s*=\s*['\"]?[\w./+-]{8,}"),
    ("HA webhook ID", r"webhook/x4-[a-z]+-[A-Za-z0-9]{6,}|X4_WEBHOOK_[A-Z]+=x4-[a-z]+-[A-Za-z0-9]{6,}"
                      r"|/api/webhook/[A-Za-z0-9_-]{20,}"),
    ("Civic Display picture token", r"/api/civic_display/[A-Za-z0-9_-]{20,}/"),
]
terms_file = Path(os.path.expanduser("~/.config/x4-display/private-terms.txt"))
terms = [t.strip() for t in terms_file.read_text().splitlines() if t.strip() and not t.startswith("#")] if terms_file.exists() else []
if terms:
    CHECKS.append(("your private word", "|".join(re.escape(t) for t in terms)))
RX = [(name, re.compile(rx, re.I)) for name, rx in CHECKS]

def scan(label, lines):
    n = 0
    for i, line in enumerate(lines, 1):
        for name, rx in RX:
            if rx.search(line):
                print(f"{label}:{i}: [{name}] {line.strip()[:110]}"); n += 1; break
    return n

git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=True).stdout
hits = 0
for f in git("ls-files").splitlines():
    if not SKIP.search(f):
        try:
            hits += scan(f, (ROOT / f).read_text(errors="replace").splitlines())
        except (IsADirectoryError, FileNotFoundError):
            pass
if "--history" in sys.argv:
    print("\n--- every old version (lines added in past commits) ---")
    commit, path, lines = None, None, []
    for line in git("log", "-p", "--all", "--format=commit %h").splitlines():
        if line.startswith("commit "):
            commit = line.split()[1]
        elif line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("+") and not line.startswith("+++") and path and not SKIP.search(path):
            hits += scan(f"{commit} {path}", [line[1:]])
if not terms:
    print(f"\nNote: no private words checked. Add your own to {terms_file} (one per line).")
print(f"\n{hits} line(s) to look at." if hits else "\nNothing found.")
sys.exit(1 if hits else 0)
