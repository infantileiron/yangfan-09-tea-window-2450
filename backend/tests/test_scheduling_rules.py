"""Business rules for supplementary-tasting seating."""

import pytest

from src.business.scheduling import Cup, Taken, blanks, candidate_pool, cups_from_rows, plan


def cup(sample_id, process, cell, blank, gap=0.0):
    return Cup(sample_id, process, (0.0, 0.0, 0.0), cell, blank, gap)


def test_cups_only_include_under_supported_rows():
    rows = [
        {"sample_id": "A", "dose_g_l": 18, "steep_min": 480, "water_c": 7, "support_delta_log": -1.2,
         "disposition": "补做杯评", "process": "18.0,480.0,7.0", "cell": [0, 0, 0], "blank": True},
        {"sample_id": "B", "disposition": "优先复配", "process": "x", "cell": [1, 1, 1], "blank": False,
         "dose_g_l": 1, "steep_min": 1, "water_c": 1, "support_delta_log": 3.0},
        {"sample_id": "C", "disposition": "留作对照", "process": "y", "cell": [2, 2, 2], "blank": False,
         "dose_g_l": 1, "steep_min": 1, "water_c": 1, "support_delta_log": 2.0},
    ]
    cups = cups_from_rows(rows)
    assert set(cups) == {"A"}
    assert cups["A"].blank is True
    assert cups["A"].cell == (0, 0, 0)


def test_candidate_pool_keeps_one_seat_per_process_and_respects_taken():
    cups = {
        "A": cup("A", "p1", (0, 0, 0), True),
        "A2": cup("A2", "p1", (0, 0, 0), True),  # same process, different blind code
        "B": cup("B", "p2", (1, 0, 0), True),
        "C": cup("C", "p3", (0, 1, 0), False),
    }
    pool = candidate_pool(["A", "A2", "B", "C"], cups, [])
    assert [item.sample_id for item in pool] == ["A", "B", "C"]
    taken = [Taken("B", "p2", (1, 0, 0), True)]
    pool = candidate_pool(["A", "A2", "B", "C"], cups, taken)
    assert [item.sample_id for item in pool] == ["A", "C"]


def test_plan_prefers_fresh_blanks_and_counts_overlap_once():
    cups = {
        "A": cup("A", "p1", (0, 0, 0), True, gap=-1.0),
        "B": cup("B", "p2", (0, 0, 0), True, gap=-5.0),  # same cell as A, needier support
        "C": cup("C", "p3", (1, 0, 0), False, gap=-9.0),
        "D": cup("D", "p4", (2, 0, 0), True, gap=-2.0),
    }
    picks = plan(["A", "B", "C", "D"], cups, [], 2)
    chosen = [item.sample_id for item, _ in picks]
    # Neediest cup from cell (0,0,0), then the uncontested cell (2,0,0); overlap counted once.
    assert chosen == ["B", "D"]
    assert [adds for _, adds in picks] == [True, True]


def test_plan_overlapping_blank_only_counts_first_seat():
    cups = {
        "A": cup("A", "p1", (0, 0, 0), True, gap=-1.0),
        "B": cup("B", "p2", (0, 0, 0), True, gap=-2.0),
        "C": cup("C", "p3", (1, 0, 0), False, gap=-9.0),
    }
    picks = plan(["A", "B", "C"], cups, [], 3)
    # Only the first cup from the shared cell opens it; the covered cup still fills a seat.
    assert [item.sample_id for item, _ in picks] == ["B", "C", "A"]
    assert [adds for _, adds in picks] == [True, False, False]


def test_plan_falls_back_when_blank_already_taken():
    cups = {
        "A": cup("A", "p1", (0, 0, 0), True, gap=-1.0),
    }
    taken = [Taken("X", "px", (0, 0, 0), True)]
    picks = plan(["A"], cups, taken, 1)
    assert [item.sample_id for item, _ in picks] == ["A"]
    assert picks[0][1] is False


def test_blanks_deduplicate_overlapping_cells():
    cups = {
        "A": cup("A", "p1", (0, 0, 0), True),
        "B": cup("B", "p2", (0, 0, 0), True),
        "C": cup("C", "p3", (1, 1, 1), False),
    }
    assert blanks(cups) == {(0, 0, 0)}
