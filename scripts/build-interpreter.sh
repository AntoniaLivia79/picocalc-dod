#!/usr/bin/env bash
# Build MMB4L (MMBasic for Linux), the interpreter the tests run the
# programs under.  It shares the MMBasic core with the PicoMite firmware.
#
#   scripts/build-interpreter.sh          builds .cache/mmb4l/build/mmbasic
#
# Needs git, cmake, a C/C++ compiler and the SDL2 headers; on Debian or
# Ubuntu:  apt-get install -y cmake gcc g++ git libsdl2-dev
# It runs headless: the tests set SDL_VIDEODRIVER=dummy.
set -euo pipefail

MMB4L_REPO=https://github.com/thwill1000/mmb4l.git
MMB4L_COMMIT=b304db9853bb09a413b0a2bd7a04e08a1de8d7ce   # the commit the tests were written against

ROOT=$(cd "$(dirname "$0")/.." && pwd)
DIR=${MMB4L_DIR:-$ROOT/.cache/mmb4l}
BIN=$DIR/build/mmbasic

if [ -x "$BIN" ] && [ "$(git -C "$DIR" rev-parse HEAD 2>/dev/null)" = "$MMB4L_COMMIT" ]; then
  echo "MMB4L already built: $BIN"
  exit 0
fi

for tool in git cmake make cc c++; do
  command -v "$tool" >/dev/null || { echo "missing $tool: apt-get install -y cmake gcc g++ git libsdl2-dev" >&2; exit 1; }
done
if ! [ -e /usr/include/SDL2/SDL.h ]; then
  echo "missing SDL2 headers: apt-get install -y libsdl2-dev" >&2
  exit 1
fi

if ! [ -d "$DIR/.git" ]; then
  rm -rf "$DIR"
  mkdir -p "$DIR"
  git -C "$DIR" init -q
  git -C "$DIR" remote add origin "$MMB4L_REPO"
fi
git -C "$DIR" fetch -q --depth 1 origin "$MMB4L_COMMIT"
git -C "$DIR" checkout -q --force FETCH_HEAD
# MMB4L builds with -Werror, and newer compilers than it was tested with
# (GCC 13 on GitHub's Ubuntu runners) warn about code that is fine for
# our use, so keep the warnings but stop them failing the build
sed -i 's/;-Werror"/"/' "$DIR/CMakeLists.txt"
grep -q -- '-Werror' "$DIR/CMakeLists.txt" && { echo "could not drop -Werror from MMB4L's CMakeLists.txt" >&2; exit 1; }

rm -rf "$DIR/build"
mkdir -p "$DIR/build"
cmake -S "$DIR" -B "$DIR/build" -DCMAKE_BUILD_TYPE=Release >/dev/null
make -C "$DIR/build" -j"$(nproc 2>/dev/null || echo 2)" mmbasic >/dev/null
echo "built $BIN"
