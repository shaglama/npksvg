#!/usr/bin/env bash
# scripts/ci.sh [--part K/N]
#
# Every gate of npksvg: the Phase-0 seed, the proof gate, and one suite for each work package. What a suite checks is
# written at its top. --part 2/4 runs every fourth step, beginning with the second: several machines share the work.
#
# npkcompress and npkimg have to be checked out next to this repository. NIKOS is needed too: where it is not installed, as on hosted
# runners, NPKSVG_ALLOW_NO_NIKOS=1 leaves the proofs out and says so; everything else runs.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

part=1 parts=1
if (( $# > 0 )); then
    [[ $# == 2 && "$1" == --part && "$2" =~ ^([1-9])/([1-9])$ ]] && (( BASH_REMATCH[1] <= BASH_REMATCH[2] )) || {
        echo "usage: scripts/ci.sh [--part K/N]" >&2
        exit 2
    }
    part="${BASH_REMATCH[1]}" parts="${BASH_REMATCH[2]}"
fi

for sibling in npkcompress npkimg; do
    [[ -d "../$sibling/src/api" ]] || {
        echo "[ci] FAIL: ../$sibling is missing: git clone https://github.com/shaglama/$sibling next to this repository" >&2
        exit 1
    }
done

has_nikos=0
if command -v "${IKOS_PP:-ikos-pp}" >/dev/null 2>&1 && command -v "${IKOS_ANALYZER:-ikos-analyzer}" >/dev/null 2>&1; then
    has_nikos=1
elif [[ "${NPKSVG_ALLOW_NO_NIKOS:-0}" != "1" ]]; then
    echo "[ci] FAIL: ikos-pp / ikos-analyzer not found (set NPKSVG_ALLOW_NO_NIKOS=1 to do without the proofs)" >&2
    exit 1
fi

count=0 ran=0
step() { # label, command...
    count=$((count + 1))
    (( (count - 1) % parts == part - 1 )) || return 0
    echo "=== [$count] $1 ==="
    shift
    "$@"
    ran=$((ran + 1))
}

if (( has_nikos )); then
    step "Phase-0 seed (AT-SVG-01, AT-SVG-02)" bash scripts/verify_seed.sh --require-nikos
    step "the proof gate finds planted faults" python3 -B tests/nikos_gate.py
else
    step "Phase-0 seed (AT-SVG-01), without NIKOS" bash scripts/verify_seed.sh
fi
step "the blueprint and the code agree" python3 -B tests/check_npksvg_plan.py
step "WP-01 the words of an asset, and maps of the plane" python3 -B tests/wp01_contracts.py
step "WP-03 to WP-05 packed files, encodings and XML, next to expat (AT-SVG-03 to 05)" python3 -B tests/wp05_xml.py
step "WP-07 styles, references and what is drawn (AT-SVG-06, 08)" python3 -B tests/wp07_cascade.py
step "WP-06, WP-08 to WP-10 paths, arcs, transforms, view boxes, lengths and colours (AT-SVG-07, 09 to 11)" python3 -B tests/wp10_paths.py
step "WP-11 to WP-13 dashes and strokes, next to resvg (AT-SVG-12, 13)" python3 -B tests/wp13_strokes.py
step "WP-14, WP-16, WP-28 gradients, clips, masks, patterns and markers (AT-SVG-15, 16, 24)" python3 -B tests/wp14_lowering.py
step "WP-14 groups inside of each other, next to resvg (AT-SVG-15, 16)" python3 -B tests/wp14_groups.py
step "WP-15 text and pictures (AT-SVG-17)" python3 -B tests/wp15_text.py
step "WP-17, WP-23 packs and npksvgc (AT-SVG-20)" python3 -B tests/wp17_pack.py
step "WP-19 bombs (AT-SVG-06, 17, 24)" python3 -B tests/wp19_bombs.py
step "WP-16, WP-20 sizes, themes and strokes of a fixed width (AT-SVG-14, 18, 23)" python3 -B tests/wp20_zoom.py
step "WP-21 fuzzing (AT-SVG-22)" python3 -B tests/wp21_fuzz.py
step "WP-22 what is under a point (AT-SVG-21)" python3 -B tests/wp22_hits.py
step "WP-26 the example of the README" python3 -B tests/wp26_readme.py
step "WP-27 whole drawings next to resvg (AT-SVG-23)" python3 -B tests/wp27_corpus.py
step "WP-29 how long it takes (AT-SVG-18, 25)" python3 -B tests/wp29_speed.py
step "WP-30 fixed-point numbers (AT-SVG-26)" python3 -B tests/wp30_math.py

echo "[ci] $ran of $count steps passed (part $part/$parts)$( (( has_nikos )) || echo ', without the proofs')"
