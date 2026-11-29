#!/usr/bin/env bash
# Start the graphical release package on a clean system with a virtual
# display, and require its main window.
#
# The self-check of the release build runs on Qt's offscreen platform, so it
# cannot show that the display plug-in a real desktop uses (xcb) loads from
# the package. This script does: it is run as root in a fresh container that
# has nothing of the build in it (see the build job in ci.yml).
#
#   gui_window_check.sh ARCHIVE [WORK_DIR]
#
# ARCHIVE is the Linux graphical archive (deepunzip-gui-v*-linux-*.tar.gz).
# The window is looked for from outside the program, with xdotool: a mapped
# window titled exactly "DeepUnzip" that is as large as a main window. Every
# wait has a limit, so the script cannot hang; ci.yml limits the step too.
set -euo pipefail

archive="${1:?usage: gui_window_check.sh ARCHIVE [WORK_DIR]}"
work="${2:-/check}"
# Seconds to wait for the window, and to watch the program once it is there.
window_timeout="${WINDOW_TIMEOUT:-60}"
settle="${WINDOW_SETTLE:-3}"

# The virtual display and the tool that looks at it.
check_tools=(xvfb xdotool)
# What the package does not bring, and every desktop has: PyInstaller leaves
# the OpenGL libraries and libxcb itself to the system, and text needs the
# font configuration and one font. The other libraries of the display
# plug-in (libxcb-cursor0 and the like) are NOT installed here on purpose:
# the build puts them into the package, and this check is what shows it.
system_libraries=(libegl1 libgl1 libxcb1 libfontconfig1 fonts-dejavu-core)

fail() {
  # GitHub Actions shows this line as the error of the step.
  echo "::error::$1"
  exit 1
}

show_logs() {
  echo "----- output of the program -----"
  cat "$work/program.log" 2>/dev/null || true
  echo "----- output of the virtual display -----"
  cat "$work/xvfb.log" 2>/dev/null || true
}

# The id of the main window, when it is on the display. A message box of the
# program could carry the same title, so the size counts too: the main
# window is never smaller than 860 x 540, and 600 x 400 is asked for here.
main_window() {
  local id geometry width height
  for id in $(xdotool search --onlyvisible --name '^DeepUnzip$' 2>/dev/null); do
    geometry="$(xdotool getwindowgeometry --shell "$id" 2>/dev/null)" || continue
    width="$(sed -n 's/^WIDTH=//p' <<<"$geometry")"
    height="$(sed -n 's/^HEIGHT=//p' <<<"$geometry")"
    if [ "${width:-0}" -ge 600 ] && [ "${height:-0}" -ge 400 ]; then
      echo "$id ${width}x${height}"
      return 0
    fi
  done
  return 1
}

export DEBIAN_FRONTEND=noninteractive
timeout 180 apt-get update -qq </dev/null
timeout 180 apt-get install -y -qq --no-install-recommends \
  "${check_tools[@]}" "${system_libraries[@]}" </dev/null

mkdir -p "$work"
# Unpacked as a user would: links and modes come from the archive.
tar -xzf "$archive" -C "$work" --no-same-owner
program="$work/deepunzip-gui/deepunzip-gui"
[ -f "$program" ] || fail "The archive has no deepunzip-gui/deepunzip-gui"
[ -x "$program" ] || fail "deepunzip-gui/deepunzip-gui lost its execute permission"

program_pid=""
display_pid=""
cleanup() {
  [ -z "$program_pid" ] || kill "$program_pid" 2>/dev/null || true
  [ -z "$display_pid" ] || kill "$display_pid" 2>/dev/null || true
}
trap cleanup EXIT

export DISPLAY=:99
Xvfb "$DISPLAY" -screen 0 1280x800x24 -nolisten tcp >"$work/xvfb.log" 2>&1 &
display_pid=$!
display_ready=no
for _ in $(seq 1 60); do
  if xdotool getdisplaygeometry >/dev/null 2>&1; then
    display_ready=yes
    break
  fi
  sleep 0.5
done
if [ "$display_ready" != yes ]; then
  show_logs
  fail "The virtual display did not start"
fi

# The real display plug-in, named, so that no other platform can stand in;
# English, so that the window title is known; and Qt's own account of the
# plug-ins it loads, for the log of a failed run.
QT_QPA_PLATFORM=xcb QT_DEBUG_PLUGINS=1 DEEPUNZIP_LANG=en \
  "$program" >"$work/program.log" 2>&1 </dev/null &
program_pid=$!

window=""
deadline=$((SECONDS + window_timeout))
while [ "$SECONDS" -lt "$deadline" ]; do
  if window="$(main_window)"; then
    break
  fi
  window=""
  if ! kill -0 "$program_pid" 2>/dev/null; then
    status=0
    wait "$program_pid" || status=$?
    show_logs
    fail "The program ended (exit $status) before its main window appeared"
  fi
  sleep 0.5
done
if [ -z "$window" ]; then
  show_logs
  fail "No main window after $window_timeout seconds"
fi

# A program that shows its window and then dies has not started either.
sleep "$settle"
if ! kill -0 "$program_pid" 2>/dev/null || ! main_window >/dev/null; then
  show_logs
  fail "The program did not keep its main window open"
fi
echo "The main window is on the display (window $window)."
