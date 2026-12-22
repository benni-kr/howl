"""New submissions carry evidence for each shortcut, independent of stored records."""

from copy import deepcopy

import pytest

from core_engine.cut_verifier import (
    IncompleteReplay,
    InvalidReplay,
    MissingEvidence,
    verify_grid_cuts,
    verify_shape_cuts,
)
from core_engine.submission import saved_proof, verify_submission


def coords(*xs):
    return [[x, 0] for x in xs]


def cut(*xs):
    return {"t": "c", "v": coords(*xs)}


SAVED = {"t": "v", "v": coords(4, 5, 6), "r": 2, "proof": [cut(5)]}
MIRROR = {"t": "i", "v": coords(0, 1, 2), "image": coords(6, 5, 4)}
SUBSET = {"t": "s", "v": coords(0, 1), "image": coords(4, 5)}


@pytest.mark.parametrize(
    ("width", "moves", "score"),
    [
        (1, [], 1),
        (7, [cut(3), MIRROR, SAVED], 3),
        (7, [cut(3), MIRROR, cut(4, 5)], 4),
        (6, [cut(2), SUBSET, cut(4)], 3),
        (7, [cut(2, 3), SUBSET, SAVED], 4),
        (
            10,
            [
                cut(2, 6),
                {**SUBSET, "image": coords(4, 3)},
                {"t": "i", "v": coords(3, 4, 5), "image": coords(7, 8, 9)},
                cut(8),
            ],
            4,
        ),
        # Keep the costlier representative, as the client does.
        (6, [cut(3), cut(2), {**MIRROR, "v": coords(4, 5), "image": coords(0, 1)}, cut(0)], 4),
    ],
)
def test_expansions_are_standalone(width, moves, score):
    original = deepcopy(moves)
    result = verify_submission(width, 1, moves, claimed_score=score)
    assert original == moves
    assert (
        verify_grid_cuts(width, 1, result.certificate.plain_actions(), claimed_score=score).score
        == score
    )
    for hit in result.discoveries.values():
        cells = frozenset(
            (int(x), int(y)) for x, y in (pair.split(",") for pair in hit["shape_str"].split("|"))
        )
        assert all(action["t"] == "c" for action in hit["sequence"])
        verify_shape_cuts(cells, hit["sequence"], claimed_score=hit["rank"])


def test_transpose_includes_both_kinds_of_evidence():
    vertical = [
        {"t": "c", "v": [[0, 3]]},
        {"t": "i", "v": [[0, 0], [0, 1], [0, 2]], "image": [[0, 6], [0, 5], [0, 4]]},
        {"t": "v", "v": [[0, 4], [0, 5], [0, 6]], "r": 2, "proof": [{"t": "c", "v": [[0, 5]]}]},
    ]
    checked = verify_submission(1, 7, vertical, claimed_score=3)
    assert (checked.m, checked.n, checked.actions) == (7, 1, [cut(3), MIRROR, SAVED])
    assert verify_submission(7, 1, checked.actions, claimed_score=3).score == 3


@pytest.mark.parametrize(
    "actions",
    [
        [{"t": "v", "v": coords(*range(7)), "r": 1, "proof": []}],
        [cut(3), {**MIRROR, "image": coords(0, 1, 2)}, SAVED],
        [cut(3), {**MIRROR, "image": coords(5, 6, 4)}, SAVED],
        [cut(3), {**MIRROR, "image": coords(5, 6, 6)}, SAVED],
        [cut(3), {**MIRROR, "image": coords(5, 6, True)}, SAVED],
        [cut(3), {**MIRROR, "t": "s"}, SAVED],
        [cut(3), {**MIRROR, "v": coords(0, 1)}, SAVED],
        [cut(3), MIRROR, {**MIRROR, "image": MIRROR["v"], "v": MIRROR["image"]}],
        [cut(3), MIRROR, {**SAVED, "r": True}],
        [cut(3), MIRROR, {**SAVED, "r": 1}],
        [cut(3), MIRROR, {**SAVED, "proof": [cut(1)]}],
        [cut(3), MIRROR, {**SAVED, "proof": [SAVED]}],
        [cut(3), MIRROR, {**SAVED, "v": coords(4)}],
        [cut(3), MIRROR, {**SAVED, "unexpected": 1}],
        [cut(3), SAVED, MIRROR],
        [cut(3), MIRROR, SAVED, cut(0)],
    ],
)
def test_rejects_malformed_and_cyclic_evidence(actions):
    with pytest.raises(InvalidReplay):
        verify_submission(7, 1, actions, claimed_score=3)


@pytest.mark.parametrize("kind", ["v", "i", "s"])
def test_naked_shortcut_never_suffices(kind):
    with pytest.raises(MissingEvidence):
        verify_submission(7, 1, [cut(3), {"t": kind, "v": coords(0, 1, 2)}, SAVED], claimed_score=3)


def test_incomplete_representative_and_undercharged_branch():
    with pytest.raises(IncompleteReplay):
        verify_submission(7, 1, [cut(3), MIRROR], claimed_score=3)
    # At rank four the expansion is numerically correct but the shortcut is
    # still illegal. A score mismatch alone cannot enforce the cost rule.
    for score in (4, 3):
        with pytest.raises(InvalidReplay, match="inherited cost"):
            verify_submission(
                6,
                1,
                [cut(3), cut(2), {**MIRROR, "v": coords(0, 1), "image": coords(4, 5)}, cut(4)],
                claimed_score=score,
            )


def test_reusable_dictionary_proof_uses_original_coordinates_and_drops_terminal_markers():
    cells = frozenset({(4, 0), (5, 0), (6, 0)})
    assert saved_proof(cells, 2, [{"t": "c", "v": [[0, 1]]}, {"t": "i", "v": [[0, 0]]}]) == [cut(5)]
    assert saved_proof(cells, 1, []) is None


def test_saved_cut_round_trip_under_all_symmetries_and_translation():
    from core_engine.hashing import generate_canonical_data, get_transformations
    from core_engine.replay_engine import transform_sequence

    original = [(0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (3, 2)]
    data = generate_canonical_data([{"x": x, "y": y} for x, y in original])
    plain = [{"t": "c", "v": [list(original[i])]} for i in [2, 0, 4]]
    canonical = transform_sequence(plain, data)
    for transform in get_transformations():
        cells = frozenset((u + 10, v + 20) for u, v in (transform(*c) for c in reversed(original)))
        projected = saved_proof(cells, 3, canonical)
        assert projected
        assert verify_shape_cuts(cells, projected, claimed_score=3).score == 3
        assert canonical == transform_sequence(
            projected, generate_canonical_data([{"x": x, "y": y} for x, y in cells])
        )


def test_largest_grid_with_one_simultaneous_checkerboard_cut():
    cut_set = [[x, y] for x in range(100) for y in range(100) if (x + y) % 2 == 0]
    result = verify_submission(100, 100, [{"t": "c", "v": cut_set}], claimed_score=5001)
    assert len(result.certificate.parents) == 10_000
    assert len(result.discoveries) == 1


def test_work_budget_can_be_shared_across_verified_pieces():
    from core_engine.cut_verifier import WorkBudget

    cells = frozenset({(0, 0), (1, 0), (2, 0)})
    budget = WorkBudget(4)
    verify_shape_cuts(cells, [cut(1)], claimed_score=2, budget=budget)
    with pytest.raises(InvalidReplay, match="budget"):
        verify_shape_cuts(cells, [cut(1)], claimed_score=2, budget=budget)


def test_nonrigid_image_is_illegal_even_when_expansion_matches_the_claim():
    # The representative costs three. Any ordering on three cells costs at
    # most three, so the final score alone cannot detect this permutation.
    twisted = {**MIRROR, "image": coords(5, 6, 4)}
    with pytest.raises(InvalidReplay, match="rigid"):
        verify_submission(7, 1, [cut(3), twisted, cut(4), cut(5)], claimed_score=4)
