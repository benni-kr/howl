"""Small ranks require both a verified construction and a matching lower bound."""

import pytest

from core_engine.hashing import generate_canonical_data
from core_engine.optimality import Evidence, assess_stored, assess_subgraph
from core_engine.small_rank import connected_rank_floor


def path(length: int):
    return generate_canonical_data([{"x": 0, "y": i} for i in range(length)])


def cuts(*positions):
    return [{"t": "c", "v": [[0, i]]} for i in positions]


@pytest.mark.parametrize(
    ("length", "score", "moves", "expected"),
    [
        (1, 1, [], Evidence.EXACT),
        (1, 1, None, Evidence.UNVERIFIED),
        (3, 2, cuts(1), Evidence.EXACT),
        (3, 3, cuts(0, 1), Evidence.UPPER_BOUND),
        (3, 2, cuts(0, 1), Evidence.UNVERIFIED),
        (4, 3, cuts(1, 2), Evidence.EXACT),
        (4, 4, cuts(0, 1, 2), Evidence.UPPER_BOUND),
        (8, 4, cuts(3, 1, 5, 6), Evidence.EXACT),
        (8, 4, cuts(3), Evidence.UNVERIFIED),
        (8, 4, [{"t": "v", "v": [[0, 0]], "r": 4}], Evidence.UNVERIFIED),
        (8, 5, None, Evidence.PROVISIONAL),
        (1, True, [], Evidence.UNVERIFIED),
    ],
)
def test_small_shape_evidence(length, score, moves, expected):
    shape = path(length)
    assert assess_subgraph(shape["hash"], shape["shape_str"], score, moves) is expected


@pytest.mark.parametrize("text", [None, "", "0", "0,b", "-1,1", "0,0|0,0", "0,0|0,1", "0,100"])
def test_missing_or_mismatched_geometry(text):
    assert assess_subgraph(path(3)["hash"], text, 2, cuts(1)) is Evidence.UNVERIFIED


def test_disconnected_shape_is_outside_induction():
    shape = generate_canonical_data([{"x": 0, "y": 0}, {"x": 0, "y": 2}])
    assert assess_subgraph(shape["hash"], shape["shape_str"], 1, []) is Evidence.UNVERIFIED


def test_large_shape_only_gets_a_lower_bound():
    assert connected_rank_floor(frozenset((0, i) for i in range(22))) == 4


def test_historical_singleton_markers_require_a_completed_cell_and_correct_rank():
    shape = path(3)
    key, text = shape["hash"], shape["shape_str"]
    middle = cuts(1)
    left = {"t": "v", "v": [[0, 0]], "r": 1}
    right = {"t": "i", "v": [[0, 2]]}
    assert assess_subgraph(key, text, 2, [*middle, left, right]) is Evidence.EXACT
    for moves in (
        [left, *middle],
        [*middle, {**left, "r": 2}],
        [*middle, {**left, "r": True}],
        [*middle, {**left, "v": [[0, 1]]}],
        [*middle, left, left],
        [*middle, {**right, "v": [[0, 0], [0, 2]]}],
    ):
        assert assess_subgraph(key, text, 2, moves) is Evidence.UNVERIFIED


def saved(rank, *indices):
    return {"t": "v", "v": [[0, i] for i in indices], "r": rank}


def test_complete_saved_children_can_be_rebuilt_without_lookup():
    from core_engine.cut_verifier import MissingEvidence, verify_shape_cuts

    cells = frozenset((0, i) for i in range(8))
    actions = [*cuts(3), saved(2, 0, 1, 2), saved(3, 4, 5, 6, 7)]
    with pytest.raises(MissingEvidence):
        verify_shape_cuts(cells, actions, claimed_score=4)
    proof = verify_shape_cuts(cells, actions, claimed_score=4, reconstruct_small_children=True)
    assert proof.reconstructed and proof.parents.keys() == cells
    shape = path(8)
    result = assess_subgraph(shape["hash"], shape["shape_str"], 4, actions)
    assert result is Evidence.RECONSTRUCTED and result.proves_optimum


@pytest.mark.parametrize(
    "first",
    [
        saved(1, 0, 1, 2),
        saved(3, 0, 1, 2),
        saved(2, 0, 1),
        saved(2, 0, 1, 1),
        saved(2, 0, 1, 4),
        saved(2, 0, 1, 3),
        saved(2.0, 0, 1, 2),
        {**saved(2, 0, 1, 2), "extra": 0},
        {"t": "i", "v": [[0, 0], [0, 1], [0, 2]]},
    ],
)
def test_invalid_saved_child_cannot_hide_behind_more_expensive_sibling(first):
    shape = path(8)
    actions = [*cuts(3), first, saved(3, 4, 5, 6, 7)]
    assert assess_subgraph(shape["hash"], shape["shape_str"], 4, actions) is Evidence.UNVERIFIED


def test_a_whole_root_shortcut_is_not_a_saved_child():
    shape = path(3)
    result = assess_subgraph(shape["hash"], shape["shape_str"], 2, [saved(2, 0, 1, 2)])
    assert result is Evidence.UNVERIFIED


def test_old_frame_recovery_is_read_only_and_requires_exact_support():
    import copy

    shape = path(8)
    key, text = shape["hash"], shape["shape_str"]
    original = [
        {"t": "c", "v": [[6, 2]]},
        {"t": "v", "v": [[3, 2], [4, 2], [5, 2]], "r": 2},
        {"t": "v", "v": [[7, 2], [8, 2], [9, 2], [10, 2]], "r": 3},
    ]
    before = copy.deepcopy(original)
    assert assess_subgraph(key, text, 4, original) is Evidence.UNVERIFIED
    evidence, normalized = assess_stored(key, text, 4, original)
    assert evidence is Evidence.RECONSTRUCTED
    assert assess_subgraph(key, text, 4, normalized).proves_optimum
    assert original == before

    for bad in (original[:-1], [*original, original[0]], [*original[:-1], dict(original[-1], r=2)]):
        assert assess_stored(key, text, 4, bad) == (Evidence.UNVERIFIED, None)
    shifted = copy.deepcopy(original)
    shifted[0]["v"] = [[6, 3]]
    assert assess_stored(key, text, 4, shifted) == (Evidence.UNVERIFIED, None)
