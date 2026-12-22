"""A persisted profile ID pins these versions. Never change an existing mapping."""

from typing import NamedTuple


class VerificationProfile(NamedTuple):
    scoring: int
    actions: int
    coordinates: int
    bounds: int


RULES = "howl-1"
PROFILES = {"howl-1": VerificationProfile(scoring=1, actions=2, coordinates=1, bounds=1)}
