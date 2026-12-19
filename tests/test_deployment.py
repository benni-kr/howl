"""Deployment runtime changes must also update the matching CI job."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_ci_matches_render():
    render = yaml.safe_load((ROOT / "render.yaml").read_text())
    api = next(s for s in render["services"] if s["name"] == "howl-backend")
    version = next(v["value"] for v in api["envVars"] if v["key"] == "PYTHON_VERSION")
    workflow = yaml.safe_load((ROOT / ".github/workflows/check.yml").read_text())
    steps = workflow["jobs"]["deploy-runtime"]["steps"]
    setup = next(s for s in steps if s.get("uses", "").startswith("actions/setup-python@"))
    assert setup["with"]["python-version"] == version
