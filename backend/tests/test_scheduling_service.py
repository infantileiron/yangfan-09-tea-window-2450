"""Service-level flow for the two-room supplementary tasting schedule."""

import pytest

from fastapi import HTTPException

from migrations.bootstrap import migrate
from src.business.algorithm import analyze
from src.business.demo import demo_rows
from src.config.settings import Session, engine
from src.constants.workflow import Stage
from src.models.run import Run
from src.schemas.requests import ScheduleClaimRequest, ScheduleReportRequest
from src.services import scheduling
from src.services.datasets import save_in

ACTOR = "analyst@demo.local"


@pytest.fixture(scope="module", autouse=True)
def schema():
    migrate(engine)


@pytest.fixture()
def run_id():
    rows = demo_rows()
    result = analyze(rows, 1.3)
    with Session.begin() as db:
        dataset, _ = save_in(db, "demo", rows, "seed", audit=False)
        run = Run(dataset_id=dataset.id, label="补评", parameter=1.3, actor=ACTOR,
                  status=Stage.SUCCEEDED.value, result=result, attempts=1)
        db.add(run)
        db.flush()
        return run.id


def eligible_ids(run_id):
    with Session() as db:
        run = db.get(Run, run_id)
        return [row["sample_id"] for row in run.result["rows"] if row["disposition"] == "补做杯评"]


def test_only_under_supported_recipes_are_schedulable(run_id):
    board = scheduling.open_for(run_id, ACTOR)
    assert [cup["sample_id"] for cup in board["cups"]] == eligible_ids(run_id)
    assert "YH-P01" not in {cup["sample_id"] for cup in board["cups"]}


def test_unknown_candidate_rejected(run_id):
    scheduling.open_for(run_id, ACTOR)
    with pytest.raises(HTTPException) as error:
        scheduling.report(run_id, ScheduleReportRequest(room="first", seats=1, candidates=["YH-P01"]), ACTOR)
    assert error.value.status_code == 422


def test_fewer_candidates_than_seats_rejected(run_id):
    scheduling.open_for(run_id, ACTOR)
    with pytest.raises(HTTPException) as error:
        scheduling.report(run_id, ScheduleReportRequest(room="first", seats=3, candidates=["YH-P02"]), ACTOR)
    assert error.value.status_code == 422


def test_claim_before_own_report_rejected(run_id):
    scheduling.open_for(run_id, ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="first", seats=1, candidates=["YH-P02"]), ACTOR)
    with pytest.raises(HTTPException) as error:
        scheduling.claim(run_id, ScheduleClaimRequest(room="second"), ACTOR)
    assert error.value.status_code == 409


def test_simultaneous_claim_loser_reschedules_from_remaining(run_id):
    scheduling.open_for(run_id, ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="first", seats=1, candidates=["YH-P02", "YH-P07"]), ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="second", seats=1, candidates=["YH-P07", "YH-P02"]), ACTOR)
    first = scheduling.claim(run_id, ScheduleClaimRequest(room="first"), ACTOR)
    assert [item["sample_id"] for item in first["created"]] == ["YH-P02"]
    second = scheduling.claim(run_id, ScheduleClaimRequest(room="second"), ACTOR)
    # P02 already held, so the second room falls through to its next reported candidate.
    assert [item["sample_id"] for item in second["created"]] == ["YH-P07"]


def test_retry_after_interrupted_claim_does_not_double_seat(run_id):
    scheduling.open_for(run_id, ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="first", seats=2, candidates=["YH-P02", "YH-P07"]), ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="second", seats=1, candidates=["YH-P02"]), ACTOR)
    scheduling.claim(run_id, ScheduleClaimRequest(room="first"), ACTOR)
    retry = scheduling.claim(run_id, ScheduleClaimRequest(room="first"), ACTOR)
    assert retry["created"] == []
    assert retry["shortfall"] == 0
    board = scheduling.detail(run_id)
    first = next(room for room in board["rooms"] if room["room"] == "first")
    assert first["seated"] == 2
    assert [claim["sample_id"] for claim in first["claims"]] == ["YH-P02", "YH-P07"]


def test_room_only_draws_reported_cups(run_id):
    scheduling.open_for(run_id, ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="first", seats=1, candidates=["YH-P02"]), ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="second", seats=1, candidates=["YH-P07"]), ACTOR)
    second = scheduling.claim(run_id, ScheduleClaimRequest(room="second"), ACTOR)
    assert [item["sample_id"] for item in second["created"]] == ["YH-P07"]


def test_same_process_under_two_codes_sits_once(run_id):
    scheduling.open_for(run_id, ACTOR)
    # Fib an identical process onto a second blind code in the stored run result.
    with Session.begin() as db:
        run = db.get(Run, run_id)
        clone = next(row for row in run.result["rows"] if row["sample_id"] == "YH-P02").copy()
        clone["sample_id"] = "YH-P02-B"
        run.result = {**run.result, "rows": run.result["rows"] + [clone]}
    scheduling.report(run_id, ScheduleReportRequest(room="first", seats=2, candidates=["YH-P02", "YH-P02-B"]), ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="second", seats=1, candidates=["YH-P02-B"]), ACTOR)
    first = scheduling.claim(run_id, ScheduleClaimRequest(room="first"), ACTOR)
    # The two aliases share one process, so the first room only gets a single seat.
    assert [item["sample_id"] for item in first["created"]] == ["YH-P02"]
    assert first["shortfall"] == 1
    # The other room cannot take the same process under its alias either.
    second = scheduling.claim(run_id, ScheduleClaimRequest(room="second"), ACTOR)
    assert second["created"] == []
    assert second["shortfall"] == 1


def test_second_report_after_seating_rejected(run_id):
    scheduling.open_for(run_id, ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="first", seats=1, candidates=["YH-P02"]), ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="second", seats=1, candidates=["YH-P07"]), ACTOR)
    scheduling.claim(run_id, ScheduleClaimRequest(room="first"), ACTOR)
    with pytest.raises(HTTPException) as error:
        scheduling.report(run_id, ScheduleReportRequest(room="first", seats=2, candidates=["YH-P02", "YH-P07"]), ACTOR)
    assert error.value.status_code == 409


def test_exhausted_room_reports_shortfall_instead_of_error(run_id):
    scheduling.open_for(run_id, ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="first", seats=1, candidates=["YH-P02", "YH-P07"]), ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="second", seats=1, candidates=["YH-P02"]), ACTOR)
    first = scheduling.claim(run_id, ScheduleClaimRequest(room="first"), ACTOR)
    assert [item["sample_id"] for item in first["created"]] == ["YH-P02"]
    # The second room's only candidate is gone and it cannot draw from the first room's report.
    result = scheduling.claim(run_id, ScheduleClaimRequest(room="second"), ACTOR)
    assert result["created"] == []
    assert result["shortfall"] == 1


def test_board_counts_overlapping_blanks_once(run_id):
    scheduling.open_for(run_id, ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="first", seats=1, candidates=["YH-P02"]), ACTOR)
    scheduling.report(run_id, ScheduleReportRequest(room="second", seats=1, candidates=["YH-P07"]), ACTOR)
    scheduling.claim(run_id, ScheduleClaimRequest(room="first"), ACTOR)
    scheduling.claim(run_id, ScheduleClaimRequest(room="second"), ACTOR)
    board = scheduling.detail(run_id)
    assert board["blank_covered"] <= board["blank_offered"]
    assert board["blank_covered"] == 1
