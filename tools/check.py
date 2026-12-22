"""One local, offline verification command after installing project dependencies."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".howl"
PYTHON = sys.executable


def command(*args, cwd=ROOT, capture=False):
    print("+", *args, flush=True)
    return subprocess.run(
        args,
        cwd=cwd,
        text=True,
        check=True,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--browser", action="store_true", help="Also run the Chromium visual checks"
    )
    args = parser.parse_args()
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("Install Node and npm first. See README.md.")
    OUT.mkdir(exist_ok=True)
    os.environ.update(
        PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT / "core_engine")]),
        PYTHONDONTWRITEBYTECODE="1",
        HOWL_LOAD_DOTENV="0",
        DISCORD_WEBHOOK_URL="",
        DATABASE_URL="sqlite:///:memory:",
        HOWL_TABLEBASE=":memory:",
        VITE_API_URL="/api",
        OMP_NUM_THREADS="1",
    )
    command(PYTHON, "-m", "ruff", "check", ".")
    command(PYTHON, "-m", "ruff", "format", "--check", ".")
    for first, second in [("backend", "alphawolf"), ("alphawolf", "backend")]:
        command(
            PYTHON, "-m", "pytest", "--collect-only", "-qq", f"{first}/tests", f"{second}/tests"
        )
    for suite in ("backend/tests", "alphawolf/tests", "tests"):
        command(PYTHON, "-m", "pytest", "-q", suite)

    command(PYTHON, "-m", "tools.integrity")
    command(PYTHON, "-m", "tools.mutation_check")
    frontend = ROOT / "frontend"
    command(npm, "run", "pyright", "--", "--pythonpath", PYTHON, cwd=frontend)
    for script in ("typecheck", "lint", "format:check", "docs:lint", "test", "build:smoke"):
        command(npm, "run", script, cwd=frontend)
    with tempfile.TemporaryDirectory(prefix="howl-build-") as build:
        command(npm, "run", "build", "--", "--outDir", build, "--emptyOutDir", cwd=frontend)

    reports = []
    for i in (1, 2):
        text = command(PYTHON, "-m", "tools.baseline", capture=True)
        reports.append(json.loads(text))
        (OUT / f"baseline-{i}.json").write_text(text)
    for key in ("inputs", "provisional_scores"):
        if reports[0][key] != reports[1][key]:
            raise SystemExit(f"Baseline {key} differ. Compare .howl/baseline-*.json")
    print("Both runs agree", reports[0]["provisional_scores"], flush=True)
    if args.browser:
        command(PYTHON, "-m", "tools.browser_check")
    else:
        print("Browser bundle built. For Chromium execution add --browser (see docs/PHASE_0.md).")


if __name__ == "__main__":
    main()
