#!/usr/bin/env python3
"""Build the release zip and the artifact page from the repository.

    python3 scripts/build.py

writes
    dist/picocalc-dod.zip    DOOM/ with the three programs and the
                             instructions, and STARTER/LEVEL1.DAT
    dist/artifact/index.html the reference page (copied from artifact/)
    dist/artifact/code.js    the listings, starter level, zip layout and
                             build stamp the page reads

The page builds the same zip in the browser from code.js, so the zip it
offers always matches the listings it shows.
"""

import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"

# (path in the zip, key in DOOM_SRC, file in the repository)
LAYOUT = [
    ("DOOM/DUNGEN.BAS", "dungen", "DUNGEN.BAS"),
    ("DOOM/CHARGEN.BAS", "chargen", "CHARGEN.BAS"),
    ("DOOM/DOOM.BAS", "doom", "DOOM.BAS"),
    ("DOOM/INSTRUCTIONS.TXT", "instructions", "instructions.txt"),
    ("STARTER/LEVEL1.DAT", "level", "starter/LEVEL1.DAT"),
]


def text(rel):
    """A repository file as LF text, without a byte order mark."""
    t = (ROOT / rel).read_bytes().decode("latin-1")
    t = t.lstrip("\ufeff")
    if t.startswith("\xef\xbb\xbf"):
        t = t[3:]
    return t.replace("\r\n", "\n").rstrip("\n") + "\n"


def git(*args):
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def build_stamp():
    commit = git("rev-parse", "--short", "HEAD")
    if commit and git("status", "--porcelain", "--", *[f for _, _, f in LAYOUT]):
        commit += " with local changes"
    date = git("log", "-1", "--format=%cs")
    return {"commit": commit, "date": date}


def level_rows(level_text):
    lines = level_text.split("\n")
    rows = [l for l in lines[4:19]]
    if len(rows) != 15 or any(len(r) != 15 for r in rows):
        sys.exit("starter/LEVEL1.DAT: expected 15 rows of 15 after the 4 header lines")
    return rows


def main():
    src = {key: text(rel) for _, key, rel in LAYOUT}

    out = DIST / "artifact"
    if DIST.exists():
        shutil.rmtree(DIST)
    out.mkdir(parents=True)

    with zipfile.ZipFile(DIST / "picocalc-dod.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name, key, _ in LAYOUT:
            z.writestr(name, src[key].replace("\n", "\r\n").encode("latin-1"))

    js = "window.DOOM_SRC = " + json.dumps(src) + ";\n"
    js += "window.DOOM_LEVEL_ROWS = " + json.dumps(level_rows(src["level"])) + ";\n"
    js += "window.DOOM_ZIP_LAYOUT = " + json.dumps([[n, k] for n, k, _ in LAYOUT]) + ";\n"
    js += "window.DOOM_BUILD = " + json.dumps(build_stamp()) + ";\n"
    (out / "code.js").write_text(js.replace("<", "\\u003c"), encoding="utf-8")
    shutil.copy(ROOT / "artifact" / "index.html", out / "index.html")

    for p in sorted(DIST.rglob("*")):
        if p.is_file():
            print(f"{p.relative_to(ROOT)}  {p.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
