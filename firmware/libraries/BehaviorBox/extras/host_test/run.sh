#!/bin/sh
# Compile the BehaviorBox library for this machine and run its logic tests: `sh run.sh`.
#
# Also the strictest type check the sketches get: the AVR core compiles with -fpermissive -w, so
# arduino-cli exits 0 on type errors that stop the build here.
#
# On Windows without clang, MSVC builds each test: cl /EHsc /std:c++14 /D_CRT_SECURE_NO_WARNINGS
# with the same include folders, in the same order.
here=$(cd "$(dirname "$0")" && pwd)
library=$here/../..
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
status=0

check() {
  name=$1
  shift
  "${CXX:-clang++}" -std=c++11 -Wall "$@" -I"$here" -I"$library" "$here/$name.cpp" -o "$out/$name" &&
    "$out/$name" || status=1
}

# box_shim's Arduino.h records pins and serial traffic and has a clock that moves; it must come first.
check test_behaviorbox
check test_box_utility -Wno-unused-function -I"$here/box_shim"
check test_trial_stream -Wno-unused-function -I"$here/box_shim"
exit $status
