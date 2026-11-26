"""Seat the next supplementary tasting across two sample rooms.

Only recipes whose historical support is too thin are schedulable. Two rooms each
report candidates drawn from the same calculation run and the number of empty seats
they hold. Standardised process cells that no tasted cup has covered are "blank";
the planner spends seats to cover as many distinct blank cells as possible, counting
an overlapping blank only once. Recipes that repeat the same process under a different
blind code share one seat, and each room may only draw cups it reported itself.
"""

from dataclasses import dataclass

from src.constants.workflow import ROOM_LABELS, Room


ELIGIBLE = "补做杯评"
ROOMS = (Room.FIRST.value, Room.SECOND.value)
__all__ = ["Cup", "ELIGIBLE", "ROOMS", "ROOM_LABELS", "Taken", "blanks", "candidate_pool", "cups_from_rows", "plan"]


@dataclass(frozen=True)
class Cup:
    sample_id: str
    process: str
    conditions: tuple[float, float, float]
    cell: tuple[int, int, int]
    blank: bool
    gap: float


@dataclass(frozen=True)
class Taken:
    sample_id: str
    process: str
    cell: tuple[int, int, int]
    adds_blank: bool


def _cell(value) -> tuple[int, int, int]:
    if isinstance(value, (list, tuple)):
        return tuple(int(item) for item in value)
    return tuple(value)


def cups_from_rows(rows: list[dict]) -> dict[str, Cup]:
    """Map every schedulable blind code to its cup, keyed by the run's row order."""
    cups = {}
    for row in rows:
        if row["disposition"] != ELIGIBLE:
            continue
        conditions = tuple(float(row[key]) for key in ("dose_g_l", "steep_min", "water_c"))
        cups[row["sample_id"]] = Cup(
            sample_id=row["sample_id"],
            process=str(row["process"]),
            conditions=conditions,
            cell=_cell(row["cell"]),
            blank=bool(row["blank"]),
            gap=float(row["support_delta_log"]),
        )
    return cups


def blanks(cups: dict[str, Cup]) -> set[tuple[int, int, int]]:
    return {cup.cell for cup in cups.values() if cup.blank}


def candidate_pool(reported, cups: dict[str, Cup], taken: list[Taken]) -> list[Cup]:
    """Reported, still free cups with one seat per process, in report order."""
    taken_samples = {item.sample_id for item in taken}
    seen_processes = {item.process for item in taken}
    pool = []
    for sample_id in reported:
        cup = cups.get(sample_id)
        if cup is None or sample_id in taken_samples or cup.process in seen_processes:
            continue
        seen_processes.add(cup.process)
        pool.append(cup)
    return pool


def plan(reported, cups: dict[str, Cup], taken: list[Taken], seats: int) -> list[tuple[Cup, bool]]:
    """Pick up to ``seats`` cups, preferring fresh blank cells over covered ground."""
    if seats <= 0:
        return []
    pool = candidate_pool(reported, cups, taken)
    positions = {sample_id: index for index, sample_id in enumerate(reported)}
    covered = {item.cell for item in taken if item.adds_blank}
    picks = []
    while pool and len(picks) < seats:
        pool.sort(key=lambda cup: (
            0 if cup.blank and cup.cell not in covered else 1,
            cup.gap,
            positions[cup.sample_id],
            cup.sample_id,
        ))
        cup = pool.pop(0)
        adds_blank = cup.blank and cup.cell not in covered
        if adds_blank:
            covered.add(cup.cell)
        picks.append((cup, adds_blank))
    return picks
