#!/bin/sh
# SPDX-License-Identifier: MIT
# Build and flash the programs in this folder, one subfolder each (for example board_diagnostics).
#   ./fw.sh setup                   install esptool (once)
#   ./fw.sh build <program>         compile, in Espressif's Docker image; runs test/check first
#   ./fw.sh flash <program> [port]  write it to the board
#   ./fw.sh build-bench <program>, flash-bench <program> [port]   the same, for its test profile
#   ./fw.sh release <program>       build it, and make the files of a release in build/release-<version>
#   ./fw.sh monitor [port]          show the console (Ctrl-] to leave)
# A blank chip needs J3 pin 4 linked to pin 5 at power-up for its first flash. Remove the link and
# power-cycle to run the firmware.
set -eu
cd "$(dirname "$0")"

# ESP-IDF v5.5.6, released 2026-10-16
IMAGE=espressif/idf@sha256:bf72fe7a15c22849a9a94147301165a545fb8905d97c176cf748e3e4614cac84
VENV="$HOME/.venvs/esptool-5.6.0"

port() {
    [ -n "${1:-}" ] && { echo "$1"; return; }
    set -- /dev/cu.usbmodem*
    [ -e "$1" ] || { echo "no USB serial port found" >&2; exit 1; }
    [ $# -eq 1 ] || { echo "several ports, name one: $*" >&2; exit 1; }
    echo "$1"
}

program() {
    [ -n "${1:-}" ] && [ -f "$1/CMakeLists.txt" ] || { echo "name a program folder" >&2; exit 1; }
    echo "${1%/}"
}

case "${1:-}" in
setup)
    python3 -m venv "$VENV"
    "$VENV/bin/pip" install --no-deps --only-binary :all: "$(grep '^setuptools==' requirements.txt)"
    "$VENV/bin/pip" install --no-deps --no-build-isolation -r requirements.txt
    "$VENV/bin/pip" check
    ;;
build | build-bench)
    prog=$(program "${2:-}")
    if [ -x "$prog/test/check" ]; then "$prog/test/check"; fi
    out=$1
    set --
    rm -f "$prog/$out/checked"
    # The SDK keeps its generated settings when the defaults change; make it start again
    config="$prog/sdkconfig"; [ "$out" = build ] || config="$prog/$out/sdkconfig"
    if [ -n "$(find "$prog" -maxdepth 1 -name "sdkconfig.*" -newer "$config" 2>/dev/null)" ]; then
        rm -f "$config"
    fi
    if [ "$out" = build-bench ]; then
        set -- -B build-bench -D SDKCONFIG=build-bench/sdkconfig \
            -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.bench"
    fi
    # can_diagnostics uses source files of obd2_dongle
    docker run --rm -v "$PWD/$prog:/project" -v "$PWD/obd2_dongle/main:/obd2_dongle/main:ro" -w /project \
        "$IMAGE" idf.py "$@" build
    if [ -x "$prog/test/check" ]; then "$prog/test/check" --built "$prog/$out"; fi
    touch "$prog/$out/checked"
    ;;
flash | flash-bench)
    prog=$(program "${2:-}")
    p=$(port "${3:-}")
    cd "$prog/build${1#flash}"
    [ -e checked ] || { echo "the last build did not pass its checks: build again" >&2; exit 1; }
    "$VENV/bin/esptool" --chip esp32c5 --port "$p" write-flash @flash_args
    ;;
release)
    prog=$(program "${2:-}")
    "./fw.sh" build "$prog"
    version=$(sed -n 's/.*PROJECT_VER "\([^"]*\)".*/\1/p' "$prog/CMakeLists.txt")
    [ -n "$version" ] || { echo "$prog has no version" >&2; exit 1; }
    name="$(basename "$prog")-$version"
    out="$prog/build/release-$version"
    mkdir -p "$out"
    (cd "$prog/build" && "$VENV/bin/esptool" --chip esp32c5 merge-bin -o "release-$version/$name-full.bin" @flash_args)
    cp "$prog/build/$(basename "$prog").bin" "$out/$name-update.bin"
    cp ../LICENSE "$out/LICENSE.txt"
    # What the program holds that is not ours. Each part keeps its own licence
    docker run --rm --entrypoint sh "$IMAGE" -c 'cd /opt/esp/idf
        for f in LICENSE components/bt/host/nimble/nimble/LICENSE components/bt/host/nimble/nimble/NOTICE \
            components/bt/controller/lib_esp32c5/esp32c5-bt-lib/NOTICE components/bt/common/tinycrypt/LICENSE \
            components/esp_phy/lib/LICENSE components/freertos/FreeRTOS-Kernel/LICENSE.md \
            components/newlib/COPYING.NEWLIB components/mbedtls/mbedtls/LICENSE docs/en/COPYRIGHT.rst; do
            printf "\n======== ESP-IDF v5.5.6: %s ========\n\n" "$f"
            cat "$f" || exit 1
        done' > "$out/THIRD-PARTY-LICENSES.txt"
    (cd "$out" && shasum -a 256 "$name-full.bin" "$name-update.bin" > SHA256SUMS.txt)
    ls -l "$out"
    ;;
monitor)
    p=$(port "${2:-}")
    "$VENV/bin/python" -m serial.tools.miniterm "$p" 115200
    ;;
*)
    sed -n '3,11p' "$0"
    exit 1
    ;;
esac
