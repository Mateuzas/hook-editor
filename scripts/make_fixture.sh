#!/usr/bin/env bash
# Generate the deterministic test fixture into tests/fixtures/ (skips if already up to date).
# Usage: scripts/make_fixture.sh [--force]
# Runs inside the hook-editor container (`make fixture`); needs ffmpeg + piper-tts.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python scripts/fixture/make_fixture.py "$@"
