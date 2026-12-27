Model: Neon
Date: 2026-12-27

# `shaglama/npksvg` Phase-0 Bootstrap Checklist

- **Upstream Repository**: `https://github.com/shaglama/npksvg` (skeleton commit `2afffbbc6902ec1535f2c98189442e1ec017eff2`)
- **Ecosystem Build Tier**: `Tier 0` (Linux-only)
- **Scope**: `30` Work Packages | `14` Frozen Interface Ports | `26` Acceptance Gates

## Included Blueprints
- `research/NPKSVG-MASTER-BLUEPRINT.md`

## Phase-0 Seeds

Each seed compiles with `npkc --extra-picky=no-wildx`, links and exits `0` at `-O0` and `-O2`. A NIKOS pass covers the calls the seed's harness makes with its fixed arguments; it does not cover every input or Nitpick's own traps (`IntOverflow`, `ShiftRange`, ...). See the header of `scripts/verify_seed.sh`.

- `src/seed/npksvg_seed.npk`: NIKOS `0` errors, `0` warnings (`116` checks: `73` `Ok`, `43` `Unreachable`)

## Quick Verification Command
```bash
./scripts/verify_seed.sh                  # skips NIKOS, out loud, when it is not installed
./scripts/verify_seed.sh --require-nikos  # CI and before landing
```
