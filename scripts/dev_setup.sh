#!/usr/bin/env bash
# One-time developer setup. Safe to re-run.
# Why the symlink: on macOS, folders under an iCloud-synced Desktop/Documents get the "hidden" flag, which
# spreads to .venv and its editable-install .pth file; Python (3.12.x/3.13) skips hidden .pth files, so
# `import mrf` fails. A symlink to src/mrf in site-packages does not depend on any .pth file.
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --all-groups
SITE=$(uv run --no-sync python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
ln -sfn "$(pwd)/src/mrf" "$SITE/mrf"
uv run --no-sync python -c "import mrf; print('mrf importable from', mrf.__file__)"
