"""Run the PicoMite programs under MMB4L (MMBasic for Linux) for testing.

MMB4L shares the MMBasic core with the PicoMite firmware, so the same
tokeniser, name rules and error messages apply.  It is not the firmware:
it cannot show display timing, RAM limits, real SD card behaviour or the
PicoCalc's own key codes.

Two things about MMB4L shape this module:

* It asks the terminal for the cursor position at start-up and gives up
  without an answer, and it buffers output when not on a tty.  So every
  run goes through a pty that answers the query.
* It reports Enter as Chr$(10) where the PicoCalc sends Chr$(13), and it
  needs a graphics window before Box or Text will draw.  prepare() makes a
  test copy of a program that opens a 320 x 320 window and maps Enter.

The original programs are never changed: tests always run a copy.
"""

import os
import pty
import random
import re
import select
import shutil
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PROGRAMS = ("DUNGEN.BAS", "CHARGEN.BAS", "DOOM.BAS")


def interpreter():
    """Path of the MMB4L binary: $MMBASIC, else the one build-interpreter.sh makes."""
    p = os.environ.get("MMBASIC") or str(REPO / ".cache" / "mmb4l" / "build" / "mmbasic")
    if not os.access(p, os.X_OK):
        raise FileNotFoundError(
            f"MMB4L interpreter not found at {p}: run scripts/build-interpreter.sh "
            "or set MMBASIC to its path")
    return p


def read_source(name):
    """A program from the repository as LF text with no byte order mark."""
    t = (REPO / name).read_text(encoding="latin-1")
    return t.lstrip("﻿").lstrip("\xef\xbb\xbf").replace("\r\n", "\n")


def _insert_after(text, marker, addition, count=1):
    n = text.count(marker)
    if n != count:
        raise AssertionError(f"expected {count} of {marker!r} in the program, found {n}")
    return text.replace(marker, marker + addition)


def prepare(name, dest_dir, inserts=(), replaces=(), filename=None):
    """Write a test copy of program `name` into dest_dir and return its path.

    inserts:  (marker, text) pairs; text goes straight after the marker.
    replaces: (old, new) pairs, each old text must occur exactly once.
    The copy also gets:
      * a 320 x 320 graphics window, as the PicoCalc LCD is always there
      * Enter mapped from Chr$(10) to Chr$(13) wherever a key is read
      * a "~" key that saves the screen as SHOTn.ppm beside the program
    """
    t = read_source(name)
    t = _insert_after(t, "Option Default Float\n",
                      "Graphics Window 0, 320, 320 : Graphics Write 0\nDim Integer SHNUM\n")
    out = []
    for line in t.split("\n"):
        if re.match(r"^\s*k\$ = Inkey\$\s*$", line):
            ind = re.match(r"^\s*", line).group(0)
            out += [line,
                    ind + 'If k$ = "~" Then SHOT : k$ = ""',
                    ind + "If k$ = Chr$(10) Then k$ = Chr$(13)"]
        elif line.strip() == "IK$ = Arrow$(Inkey$)":
            out += ["  IK$ = Inkey$",
                    '  If IK$ = "~" Then SHOT : IK$ = ""',
                    "  If IK$ = Chr$(10) Then IK$ = Chr$(13)",
                    "  IK$ = Arrow$(IK$)"]
        else:
            out.append(line)
    t = "\n".join(out)
    for old, new in replaces:
        if t.count(old) != 1:
            raise AssertionError(f"expected one {old!r} in the program, found {t.count(old)}")
        t = t.replace(old, new)
    for marker, addition in inserts:
        t = _insert_after(t, marker, addition)
    t += """
Sub SHOT
  Local Integer sx_, sy_, sp_, i_
  Local s_$
  SHNUM = SHNUM + 1
  Open MM.Info(PATH) + "SHOT" + Str$(SHNUM) + ".ppm" For Output As #7
  Print #7, "P6" + Chr$(10) + "320 320" + Chr$(10) + "255" + Chr$(10);
  For sy_ = 0 To 319 : For i_ = 0 To 3 : s_$ = ""
    For sx_ = i_*80 To i_*80+79 : sp_ = Pixel(sx_, sy_)
      s_$ = s_$ + Chr$((sp_ >> 16) And 255) + Chr$((sp_ >> 8) And 255) + Chr$(sp_ And 255)
    Next sx_
    Print #7, s_$; : Next i_ : Next sy_
  Close #7
End Sub
"""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / (filename or name)
    path.write_text(t, encoding="latin-1")
    return path


class Result:
    def __init__(self, output, exited, keys_sent):
        self.output = output
        self.exited = exited
        self.keys_sent = keys_sent

    @property
    def errors(self):
        return [l.strip() for l in self.output.split("\n") if l.strip().startswith("Error")]

    def lines(self, prefix):
        return [l.strip() for l in self.output.split("\n") if l.strip().startswith(prefix)]


def run(program, keys=(), cwd=None, settle=1.0, gap=0.15, linger=1.5, timeout=60,
        random_keys=None, random_gap=0.04, seed=0):
    """Run a program through a pty, typing keys one at a time.

    keys are sent `gap` seconds apart after `settle` seconds.  With
    random_keys (a string of keys to choose from), once `keys` are sent the
    run keeps typing random keys until `timeout`.  Otherwise it stops
    `linger` seconds after the last key, or when the program ends.
    """
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    mm = interpreter()
    keys = list(keys)
    rnd = random.Random(seed)
    pid, fd = pty.fork()
    if pid == 0:
        if cwd:
            os.chdir(cwd)
        os.execve(mm, ["mmbasic", str(Path(program).resolve())], env)
    out = b""
    t0 = time.time()
    last = 0.0
    sent = 0
    exited = False
    done_at = None
    quiet_since = t0
    while time.time() - t0 < timeout:
        r, _, _ = select.select([fd], [], [], 0.01)
        if r:
            quiet_since = time.time()
            try:
                d = os.read(fd, 65536)
            except OSError:
                exited = True
                break
            if not d:
                exited = True
                break
            if b"\x1b[6n" in d:
                os.write(fd, b"\x1b[24;80R")
            out += d
        now = time.time()
        if now - t0 < settle:
            continue
        if keys:
            if now - last >= gap:
                try:
                    os.write(fd, keys.pop(0).encode("latin-1"))
                except OSError:
                    exited = True
                    break
                sent += 1
                last = now
                if not keys:
                    done_at = now
        elif random_keys:
            if now - last >= random_gap:
                try:
                    os.write(fd, rnd.choice(random_keys).encode("latin-1"))
                except OSError:
                    exited = True
                    break
                sent += 1
                last = now
        else:
            # stop once nothing has been typed or printed for `linger` seconds
            if done_at is None:
                done_at = now
            if now - max(done_at, quiet_since) >= linger:
                break
    try:
        wpid, _ = os.waitpid(pid, os.WNOHANG)
        if wpid:
            exited = True
        else:
            os.kill(pid, 9)
            os.waitpid(pid, 0)
    except ChildProcessError:
        exited = True
    os.close(fd)
    text = out.replace(b"\x00", b"").decode("latin-1").replace("\r", "\n")
    return Result(text, exited, sent)


def ppm_to_png(ppm, png):
    """Convert a SHOT screenshot to PNG, if Pillow is installed."""
    try:
        from PIL import Image
    except ImportError:
        return False
    Image.open(ppm).save(png)
    return True


def fresh_dir(path):
    path = Path(path)
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    return path
