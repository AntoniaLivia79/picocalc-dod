# Dungeon of Doom for the PicoCalc

A port of the Usborne BBC BASIC game to PicoMite MMBasic, for the
ClockworkPi PicoCalc (320 x 320 LCD, SD card on `B:`). Three programs,
run in this order: `DUNGEN.BAS` (level designer), `CHARGEN.BAS` (character
generator), `DOOM.BAS` (the game). Player documentation is `README.md`, and
`instructions.txt` is the same text wrapped to 40 columns for reading on
the device.

## Layout

```
DUNGEN.BAS CHARGEN.BAS DOOM.BAS   the programs (CRLF line endings, keep them)
instructions.txt README.md        player documentation, keep both in step
starter/LEVEL1.DAT                a ready-made level, shipped in the zip
artifact/index.html               the reference page published as an artifact
scripts/build-interpreter.sh      builds MMB4L into .cache/mmb4l
scripts/test.sh                   runs the tests (builds MMB4L if needed)
scripts/build.py                  dist/picocalc-dod.zip and dist/artifact/
tests/mmrun.py                    prepares test copies and drives them in a pty
tests/test_game.py                the test suite
```

`dist/` and `.cache/` are build output and are not committed.

## Commands

```
scripts/test.sh                              all tests, about 3 minutes
scripts/test.sh TestWorkflow                 one class
scripts/test.sh TestWorkflow.test_1_dungen_writes_levels_beside_itself
SOAK_SECONDS=120 SOAK_SEEDS=5 scripts/test.sh TestSoak
python3 scripts/build.py                     build the zip and the page
```

MMB4L needs `cmake gcc g++ git libsdl2-dev`. It runs headless
(`SDL_VIDEODRIVER=dummy`). Set `MMBASIC` to use a binary built elsewhere.

GitHub Actions (`.github/workflows/test.yml`) runs `scripts/test.sh` and
`scripts/build.py` on every push, and keeps `dist/` as a build artifact
called `picocalc-dod` for 14 days. It can also be started by hand, with a
longer soak, from the Actions tab.

## Run the tests after every change to a .BAS file

Reading MMBasic finds style problems; running it finds the bugs that stop
the program loading. Do not call a change done until `scripts/test.sh`
passes. The tests never run the repository files directly:
`mmrun.prepare()` writes a copy that opens a graphics window, maps Enter
(MMB4L sends Chr$(10), the PicoCalc Chr$(13)) and adds a `~` key that
saves the screen as `SHOTn.ppm` beside the program. Tests can also insert
trace `Print` lines or test-only keys into the copy (see `TRACE`, `GOD` and
`EXIT_KEY_REPLACE` in `test_game.py`).

What the tests cannot show: display timing, RAM limits, real SD card
behaviour, and the PicoCalc's own key codes (arrows are read as
Chr$(128) to Chr$(131)). Say so when reporting a change as tested.

## File paths

Every program keeps its files beside itself: `DPATH$` is `MM.Info(PATH)`,
the folder the program was loaded from with a trailing slash (eg
`"B:/DOOM/"`), and `SPATH$` is `DPATH$ + "SAVE/"`. Join file names straight
on: `DPATH$ + "HERO.DAT"`, never `DPATH$ + "/HERO.DAT"`. A program pasted
into the editor has no folder (`MM.Info(PATH)` is `"NONE"`), and then both
are relative to the current directory. Never hard-code a drive or folder.

## MMBasic pitfalls this code has already hit

- Names ignore their type suffix: `T()` and `T$()`, or `I` and `I$`, are
  the same name and the program will not load. A `Local` or parameter
  hides a global of the same name in any type, so `Local f$` hides the
  `F()` stats array in DOOM.BAS. Pick names that clash with nothing global.
- Command keywords are tokenised at the start of a statement: a variable
  called `run` (or `text`, `line`, `play`...) on the left of `=` parses as
  the command. Function tokens such as `BIT(` match anywhere in an
  expression. Check new names against the PicoMite keyword list.
- `Dir$(path, File)` raises an error when the folder does not exist, both
  in MMB4L and in the firmware. `FileExists` wraps it in `On Error Skip`;
  keep it that way. Do not test for a file with a trial `Open`: it can
  leave the handle allocated.
- `Function Foo` with no parentheses cannot be called; write `Foo()`.
- An unbounded `Do ... Loop` on random data is a hard lock-up on the
  device. Cap the attempts.

## The reference page (artifact)

`artifact/index.html` is the page published as the "Dungeon of Doom port"
artifact. It reads `code.js`, which `scripts/build.py` generates: the
listings, the starter level, the zip layout and a build stamp. The page's
Download button builds the same zip in the browser through the artifact
`downloads` capability. After changing the programs or the page, run the
build and publish `dist/artifact/index.html` and `dist/artifact/code.js`
to the artifact. Keep the page's keys table, tuning block and feature
notes in step with the code.
