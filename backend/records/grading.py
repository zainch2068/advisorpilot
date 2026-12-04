"""Grading rules per university. Add another university by adding a GradingProfile to PROFILES."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class GradingProfile:
    name: str
    points: dict                         # letter -> grade points per credit
    passing: frozenset                   # grades that earn credit
    failing: frozenset                   # grades that count as a fail (course must be repeated if required)
    withdrawn: frozenset                 # no credit, not a fail
    in_progress: frozenset               # course not finished yet
    registered: frozenset = field(default_factory=frozenset)  # enrolled for an upcoming term (not started)
    no_points: frozenset = field(default_factory=frozenset)   # pass/fail style grades without points

    @property
    def all_grades(self):
        return (set(self.points) | self.passing | self.failing | self.withdrawn | self.in_progress
                | self.registered | self.no_points)


# FCCU 4.0 scale (as printed on FCCU transcripts). D is the lowest passing letter grade.
FCCU = GradingProfile(
    name="fccu",
    points={"A": 4.0, "A-": 3.7, "B+": 3.3, "B": 3.0, "B-": 2.7, "C+": 2.3, "C": 2.0, "C-": 1.7,
            "D+": 1.3, "D": 1.0, "F": 0.0, "WF": 0.0},
    passing=frozenset({"A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "P", "CR", "S", "TR", "EX"}),
    failing=frozenset({"F", "WF", "NC", "U"}),
    withdrawn=frozenset({"W"}),
    in_progress=frozenset({"IP", "I", "INC"}),
    registered=frozenset({"REG"}),
    no_points=frozenset({"P", "CR", "S", "TR", "EX", "NC", "U", "W", "IP", "I", "INC", "REG"}),
)

PROFILES = {"fccu": FCCU}


def get_profile(name: str = "fccu") -> GradingProfile:
    return PROFILES.get(name, FCCU)
