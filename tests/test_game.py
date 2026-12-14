"""Tests for DUNGEN.BAS, CHARGEN.BAS and DOOM.BAS under MMB4L.

Run with scripts/test.sh, or:  python3 -m unittest discover -s tests -v

Every test runs test copies of the programs (see mmrun.prepare) placed in
a scratch folder card/GAMES/DOOM/, while the interpreter's current
directory is a different folder.  That checks the programs keep their
files beside themselves rather than at a fixed path.

SOAK_SECONDS (default 20) and SOAK_SEEDS (default 2) set the length of
the random-key soak test.
"""

import os
import re
import tempfile
import unittest
from pathlib import Path

import mmrun

# DOOM start-up: the splash, then R/N if a saved quest is waiting, then the
# options screen (Enter) for a new game; a resumed quest skips the options
DOOM_START = [" ", "\r"]            # no save on the card
DOOM_NEW_OVER_SAVE = [" ", "N", "\r"]
DOOM_RESUME = [" ", "R"]

TRACE = [
    ("Sub LoadLevel(n As Integer)\n", '  Print "T:LOADLEVEL";n\n'),
    ("Sub NextLevel\n", '  Print "T:NEXTLEVEL";LE\n'),
    ("Sub Snd(p)\n", '  Print "T:SND"\n'),
    ("Sub Death\n", '  Print "T:DEATH"\n'),
]

# a hero that cannot die, with charges for every spell, and an X key that
# stands the hero on the level's exit so the descent can be exercised
GOD = ("\nLoadGame\n",
       "F(1)=1E6 : S1=1E6 : F(2)=500 : S2=500 : F(7)=50\n"
       "OBJ(17)=1 : OBJ(18)=1 : OBJ(20)=5 : OBJ(21)=5\n"
       "For I = 1 To 6 : SPL(I) = 99 : Next I\n")
EXIT_KEY_REPLACE = ("\n  RH = R(NX,NY)\n",
                    '\n  If IK$ = "X" Then\n'
                    "    For Y = 1 To 15 : For X = 1 To 15\n"
                    "      If R(X,Y) = C5 Then NX = X : NY = Y\n"
                    "    Next X : Next Y\n"
                    "  EndIf\n"
                    "  RH = R(NX,NY)\n")
FAST_TICKS = ("Dim Integer TICKMS   = 120", "Dim Integer TICKMS   = 20")


class Card:
    """A scratch SD card: programs in card/GAMES/DOOM, cwd elsewhere."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="doomtest-")
        root = Path(self.tmp.name)
        self.game = root / "card" / "GAMES" / "DOOM"
        self.cwd = root / "elsewhere"
        self.game.mkdir(parents=True)
        self.cwd.mkdir()

    def program(self, name, **kw):
        return mmrun.prepare(name, self.game, **kw)

    def run(self, prog, keys=(), **kw):
        return mmrun.run(prog, keys, cwd=self.cwd, **kw)

    def files(self):
        return sorted(str(p.relative_to(self.game)) for p in self.game.rglob("*")
                      if p.is_file() and not p.name.endswith((".BAS", ".ppm")))

    def close(self):
        self.tmp.cleanup()


def dungen_keys():
    """Splash, three random levels saved with N, N and S, then farewell."""
    return [" ", "R", "Y", "N", "R", "Y", "N", "R", "Y", "S", " "]


def chargen_keys():
    """Spend two points, leave the shops, name the hero TEST."""
    return ["L", "L", " ", "B", " ", " ", " ", "T", "E", "S", "T", "\r", " "]


class TestFileExists(unittest.TestCase):
    """FileExists must answer 0 for a missing folder, not stop with an error."""

    def harness(self, program):
        src = mmrun.read_source(program)
        m = re.search(r"^Function FileExists.*?^End Function\n", src, re.M | re.S)
        self.assertIsNotNone(m, f"{program} has no FileExists")
        return m.group(0)

    def test_fileexists(self):
        for program in ("DUNGEN.BAS", "DOOM.BAS"):
            with self.subTest(program=program), tempfile.TemporaryDirectory() as d:
                d = Path(d)
                (d / "HERO.DAT").write_text("x\n")
                body = f'''Option Explicit
Option Default Float
Dim Integer i, a, b, c
For i = 1 To 500
  a = a + FileExists("{d}/HERO.DAT")
  b = b + FileExists("{d}/NOPE.DAT")
  c = c + FileExists("{d}/NODIR/HERO.DAT")
Next i
Print "RESULT";a;b;c
Open "{d}/HERO.DAT" For Input As #9 : Close #9
Open "{d}/HERO.DAT" For Input As #1 : Close #1
Print "REOPEN OK"
End
''' + self.harness(program)
                (d / "fe.bas").write_text(body)
                r = mmrun.run(d / "fe.bas", timeout=30, settle=0.5, linger=3)
                self.assertEqual(r.errors, [], r.output)
                self.assertIn("RESULT 500 0 0", r.output)
                self.assertIn("REOPEN OK", r.output)


class TestStartUp(unittest.TestCase):
    def setUp(self):
        self.card = Card()

    def tearDown(self):
        self.card.close()

    def test_each_program_starts_on_an_empty_card(self):
        for name in mmrun.PROGRAMS:
            with self.subTest(program=name):
                r = self.card.run(self.card.program(name), timeout=6, settle=3, linger=0)
                self.assertEqual(r.errors, [], r.output)

    def test_doom_on_an_empty_card_asks_for_a_hero(self):
        prog = self.card.program("DOOM.BAS")
        # with no hero there is no options screen: the splash, then the warning
        r = self.card.run(prog, [" ", "~"], linger=4)
        self.assertEqual(r.errors, [], r.output)
        self.assertTrue((self.card.game / "SHOT1.ppm").exists(), "no screenshot taken")
        self.assertFalse((self.card.game / "HERO.DAT").exists())


class TestWorkflow(unittest.TestCase):
    """Dig, roll, play, save, resume and descend, as a player would."""

    @classmethod
    def setUpClass(cls):
        cls.card = Card()

    @classmethod
    def tearDownClass(cls):
        cls.card.close()

    def test_1_dungen_writes_levels_beside_itself(self):
        r = self.card.run(self.card.program("DUNGEN.BAS"), dungen_keys(), linger=2)
        self.assertEqual(r.errors, [], r.output)
        files = self.card.files()
        for f in ("LEVEL1.DAT", "LEVEL2.DAT", "LEVEL3.DAT", "DUNGEON.DAT"):
            self.assertIn(f, files)
        self.assertTrue((self.card.game / "SAVE").is_dir(), "SAVE folder not made")
        self.assertEqual(list(self.card.cwd.iterdir()), [], "files written to the current directory")
        lines = (self.card.game / "DUNGEON.DAT").read_text().split()
        self.assertEqual(lines[:2], ["DOOMDUNGEON1", "3"])
        lvl = (self.card.game / "LEVEL2.DAT").read_text().split("\n")
        self.assertEqual(lvl[0].strip(), "DOOMLEV1")
        self.assertEqual(lvl[1].strip(), "2")
        rows = [l.strip() for l in lvl[4:19]]
        self.assertEqual(len(rows), 15)
        self.assertTrue(all(len(x) == 15 for x in rows), rows)

    def test_2_chargen_writes_the_hero_beside_itself(self):
        r = self.card.run(self.card.program("CHARGEN.BAS"), chargen_keys(), linger=2)
        self.assertEqual(r.errors, [], r.output)
        hero = (self.card.game / "HERO.DAT").read_text().split("\n")
        self.assertEqual(hero[0].strip(), "DOOMHERO2")
        self.assertEqual(hero[1].strip(), "TEST")
        self.assertEqual(list(self.card.cwd.iterdir()), [])

    def test_3_doom_plays_and_saves(self):
        # the hero cannot die here: monsters act in real time and a weak
        # hero can be killed before the S key arrives
        prog = self.card.program("DOOM.BAS", inserts=TRACE + [GOD])
        keys = DOOM_START + list("MMNMMBMGRAQC1") + ["?", " "] + list("MNM") + ["S", " "]
        r = self.card.run(prog, keys, gap=0.8, linger=2)
        self.assertEqual(r.errors, [], r.output)
        self.assertIn("T:LOADLEVEL 1", r.output)
        self.assertTrue((self.card.game / "SAVE" / "HERO.DAT").exists(), r.output)
        self.assertTrue((self.card.game / "SAVE" / "LEVEL1.DAT").exists())
        self.assertEqual(list(self.card.cwd.iterdir()), [])

    def test_4_doom_resumes_the_saved_quest(self):
        prog = self.card.program("DOOM.BAS", inserts=TRACE)
        r = self.card.run(prog, DOOM_RESUME, linger=2)
        self.assertEqual(r.errors, [], r.output)
        self.assertIn("T:LOADLEVEL 1", r.output)

    def test_5_doom_descends_to_the_deepest_level(self):
        prog = self.card.program("DOOM.BAS", inserts=TRACE + [GOD],
                                 replaces=[EXIT_KEY_REPLACE])
        keys = DOOM_NEW_OVER_SAVE + ["X", "X", "X", "X"]
        r = self.card.run(prog, keys, gap=2.0, linger=3)
        self.assertEqual(r.errors, [], r.output)
        loads = r.lines("T:LOADLEVEL")
        self.assertEqual(loads, ["T:LOADLEVEL 1", "T:LOADLEVEL 2", "T:LOADLEVEL 3"], r.output)
        self.assertIn("T:NEXTLEVEL 3", r.output)   # tried below the deepest level

    def test_6_doom_resumes_on_a_saved_deeper_level(self):
        prog = self.card.program("DOOM.BAS", inserts=TRACE + [GOD],
                                 replaces=[EXIT_KEY_REPLACE])
        r = self.card.run(prog, DOOM_NEW_OVER_SAVE + ["X", "S", " "], gap=2.0, linger=3)
        self.assertEqual(r.errors, [], r.output)
        self.assertTrue((self.card.game / "SAVE" / "LEVEL2.DAT").exists())
        r = self.card.run(prog, DOOM_RESUME, linger=2)
        self.assertEqual(r.errors, [], r.output)
        self.assertEqual(r.lines("T:LOADLEVEL"), ["T:LOADLEVEL 2"])


class TestSoak(unittest.TestCase):
    """Random keys for a while, with a hero that cannot die."""

    def test_random_play(self):
        seconds = float(os.environ.get("SOAK_SECONDS", "20"))
        seeds = int(os.environ.get("SOAK_SEEDS", "2"))
        card = Card()
        try:
            card.run(card.program("DUNGEN.BAS"), dungen_keys(), linger=2)
            card.run(card.program("CHARGEN.BAS"), chargen_keys(), linger=2)
            prog = card.program("DOOM.BAS", inserts=TRACE + [GOD],
                                replaces=[EXIT_KEY_REPLACE, FAST_TICKS])
            keys = "MMMMMMMMNNBBGGGAAAAACQQRP?XX123456 \r" + chr(128) + chr(130)
            for seed in range(1, seeds + 1):
                with self.subTest(seed=seed):
                    r = card.run(prog, DOOM_START, timeout=seconds,
                                 random_keys=keys, seed=seed)
                    self.assertEqual(r.errors, [], r.output[-2000:])
                    self.assertFalse(r.exited, "DOOM.BAS stopped during random play")
                    self.assertGreater(r.keys_sent, seconds * 10)
        finally:
            card.close()


class TestDifficulty(unittest.TestCase):
    """The options screen's D key: Easy, Medium and High.

    Medium is the book's game.  Easy and High scale monster speed by
    0.5 / 1.5, and monster strength and the damage of each hit by
    0.75 / 1.25.  The setting is saved with the hero.
    """

    MUL = {1: 0.75, 2: 1.0, 3: 1.25}
    KEYS = {1: ["D", "D"], 2: [], 3: ["D"]}     # D cycles medium -> high -> easy

    DIFF_TRACE = TRACE + [
        ("MS = Int(MSTR * 6 * DiffMul())\n", '  Print "T:MON";DIFF;MSTR;MS;MV\n'),
        ("\nLoadGame\n", 'Print "T:DIFF";DIFF\n'),
    ]
    HIT_TRACE = ("  H = H * DiffMul()                     ' easy hits softer, high harder\n",
                 '  Print "T:HIT";DIFF;H;\n'
                 "  H = H * DiffMul()\n"
                 '  Print H\n')

    @classmethod
    def setUpClass(cls):
        cls.card = Card()
        cls.card.run(cls.card.program("DUNGEN.BAS"), dungen_keys(), linger=2)
        cls.card.run(cls.card.program("CHARGEN.BAS"), chargen_keys(), linger=2)

    @classmethod
    def tearDownClass(cls):
        cls.card.close()

    def program(self, fast=False):
        reps = [self.HIT_TRACE] + ([FAST_TICKS] if fast else [])
        return self.card.program("DOOM.BAS", inserts=self.DIFF_TRACE + [GOD], replaces=reps)

    @staticmethod
    def numbers(line):
        return [float(x) for x in line.split()[1:]]

    def test_1_high_is_saved_and_resumed(self):
        save = self.card.game / "SAVE"
        prog = self.program()
        r = self.card.run(prog, [" "] + self.KEYS[3] + ["\r", "S", " "], gap=0.8, linger=2)
        self.assertEqual(r.errors, [], r.output)
        self.assertIn("T:DIFF 3", r.output)
        lines = [l.strip() for l in (save / "HERO.DAT").read_text().split("\n") if l.strip()]
        self.assertEqual(lines[-1], "3", "difficulty is not the last line of the saved hero")
        r = self.card.run(prog, DOOM_RESUME, linger=2)
        self.assertEqual(r.errors, [], r.output)
        self.assertIn("T:DIFF 3", r.output)

    def test_2_each_level_scales_monsters(self):
        seconds = float(os.environ.get("SOAK_SECONDS", "20"))
        prog = self.program(fast=True)
        keys = "MMMMMMMMNNBBGGAAAAAR" + chr(128) + chr(130)
        hits = 0
        for diff in (1, 2, 3):
            with self.subTest(difficulty=diff):
                start = DOOM_NEW_OVER_SAVE if (self.card.game / "SAVE" / "HERO.DAT").exists() \
                    else DOOM_START
                start = start[:-1] + self.KEYS[diff] + ["\r"]
                r = self.card.run(prog, start, timeout=seconds, random_keys=keys, seed=diff)
                self.assertEqual(r.errors, [], r.output[-2000:])
                self.assertIn(f"T:DIFF {diff}", r.output)
                mons = [self.numbers(l) for l in r.lines("T:MON")]
                self.assertTrue(mons, "no monster woke during the run")
                for d, mstr, ms, mv in mons:
                    self.assertEqual(d, diff)
                    self.assertEqual(ms, int(mstr * 6 * self.MUL[diff]))
                    self.assertAlmostEqual(mv, mstr / 16 * diff / 2, places=5)
                for line in r.lines("T:HIT"):
                    d, before, after = self.numbers(line)
                    self.assertEqual(d, diff)
                    self.assertAlmostEqual(after, before * self.MUL[diff], places=4)
                    hits += 1
        self.assertGreater(hits, 0, "no monster landed a hit in any run")


if __name__ == "__main__":
    unittest.main(verbosity=2)
