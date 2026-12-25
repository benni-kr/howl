"""Check that focused regressions catch deliberate mistakes in disposable core copies."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
# Exact single replacements are intentional. A refactor must update stale probes.
PROBES = [
    (
        "certificate",
        "height = max(height, depth)",
        "height = max(height, depth - 1)",
        "certificate::test_valid_forests_need_not_be_optimal_or_follow_grid_edges",
    ),
    (
        "certificate",
        "((x + 1, y), (x, y + 1))",
        "((x + 1, y),)",
        "certificate::test_vertical_edge_is_required",
    ),
    (
        "cut_verifier",
        "and score != claimed_score:",
        "and False:",
        "cut_verifier::test_score_must_match_exactly",
    ),
    (
        "cut_verifier",
        "if cell in cut:",
        "if False:",
        "cut_verifier::test_malformed_moves_do_not_become_valid_cuts",
    ),
    (
        "cut_verifier",
        "if cut == piece.vertices and not allow_full_cut:",
        "if False:",
        "cut_verifier::test_singleton_and_whole_piece_policy",
    ),
    (
        "submission",
        "if not _rigid(mapping):",
        "if False:",
        "submission::test_nonrigid_image_is_illegal_even_when_expansion_matches_the_claim",
    ),
    (
        "submission",
        "if self.base[parent] > self.base[source[1]]:",
        "if False:",
        "submission::test_incomplete_representative_and_undercharged_branch",
    ),
    (
        "optimality",
        "if rank != connected_rank_floor(cells):",
        "if False:",
        "rank_evidence::test_small_shape_evidence",
    ),
]


def run(folder: Path, targets: list[str], *, mutated: bool):
    report = folder / "result.xml"
    report.unlink(missing_ok=True)
    env = dict(
        os.environ,
        PYTHONPATH=str(folder),
        PYTHONDONTWRITEBYTECODE="1",
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        PYTEST_ADDOPTS="",
    )
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "-q",
            "--tb=short",
            "--junitxml=result.xml",
            *targets,
        ],
        cwd=folder,
        env=env,
        text=True,
        capture_output=True,
        timeout=60,
    )
    if result.returncode != int(mutated) or not report.is_file():
        raise RuntimeError(
            f"Unexpected test outcome for {targets}:\n{result.stdout}\n{result.stderr}"
        )
    tree = ElementTree.parse(report)
    failures = tree.findall(".//testcase/failure")
    if tree.findall(".//error") or tree.findall(".//skipped") or bool(failures) != mutated:
        raise RuntimeError(f"Inconclusive mutation check for {targets}")
    if mutated and not any(
        "DID NOT RAISE" in str(f.text) or "assert " in str(f.text) for f in failures
    ):
        raise RuntimeError(f"Expected an assertion failure, got {result.stdout}")


def main():
    with tempfile.TemporaryDirectory(prefix="howl-rules-") as tmp:
        folder = Path(tmp)
        core = folder / "core_engine"
        shutil.copytree(
            ROOT / "core_engine/core_engine",
            core,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        (folder / "tests").mkdir()
        (folder / "fixtures").mkdir()
        shutil.copyfile(ROOT / "fixtures/replays.json", folder / "fixtures/replays.json")
        targets = []
        for *_, target in PROBES:
            suite, test = target.split("::")
            path = Path("tests") / f"test_{suite}.py"
            shutil.copyfile(ROOT / path, folder / path)
            targets.append(f"{path}::{test}")
        run(folder, targets, mutated=False)
        for (module, original, change, _), target in zip(PROBES, targets, strict=True):
            path = core / f"{module}.py"
            text = path.read_text()
            if text.count(original) != 1:
                raise RuntimeError(f"Refresh stale probe in {module}: {original}")
            path.write_text(text.replace(original, change))
            try:
                run(folder, [target], mutated=True)
                print("Detected", target, flush=True)
            finally:
                path.write_text(text)


if __name__ == "__main__":
    main()
