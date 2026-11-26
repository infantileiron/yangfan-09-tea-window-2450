"""Supplementary-tasting seating across two sample rooms."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.business.scheduling import ROOM_LABELS, ROOMS, blanks, cups_from_rows, plan
from src.config.settings import Session
from src.constants.workflow import Stage
from src.models.schedule import Schedule, ScheduleClaim, ScheduleReport
from src.schemas.resources import claim_view, report_view, schedule_view
from src.services import runs
from src.services.audit import record

MAX_SEATS = 12
RETRIES = 3


def _room(value) -> str:
    if value not in ROOMS:
        raise HTTPException(422, "试样室应为第一试样室或第二试样室。")
    return value


def _require(db, run_id) -> tuple:
    run = runs.require(db, run_id)
    if run.status != Stage.SUCCEEDED.value or not run.result:
        raise HTTPException(409, "计算成功后才能安排补评席位。")
    schedule = db.scalar(select(Schedule).where(Schedule.run_id == run_id))
    return run, schedule


def _cups(run) -> dict:
    cups = cups_from_rows(run.result["rows"])
    if not cups:
        raise HTTPException(409, "这次计算没有历史支持不足的配方，无需补评排班。")
    return cups


def _reports(db, schedule_id) -> dict:
    return {
        item.room: item
        for item in db.scalars(select(ScheduleReport).where(ScheduleReport.schedule_id == schedule_id))
    }


def _claims(db, schedule_id) -> list:
    return list(db.scalars(
        select(ScheduleClaim)
        .where(ScheduleClaim.schedule_id == schedule_id)
        .order_by(ScheduleClaim.created_at, ScheduleClaim.id)
    ))


def _ensure_schedule(db, run, actor) -> Schedule:
    schedule = db.scalar(select(Schedule).where(Schedule.run_id == run.id).with_for_update())
    if schedule is not None:
        return schedule
    schedule = Schedule(run_id=run.id, actor=actor)
    try:
        with db.begin_nested():
            db.add(schedule)
            db.flush()
    except IntegrityError:
        schedule = db.scalar(select(Schedule).where(Schedule.run_id == run.id).with_for_update())
        if schedule is None:
            raise
        return schedule
    record(db, actor, "schedule_opened", schedule.id)
    return schedule


def open_for(run_id, actor):
    with Session.begin() as db:
        run, _ = _require(db, run_id)
        cups = _cups(run)
        schedule = _ensure_schedule(db, run, actor)
        return _details(db, schedule, cups)


def detail(run_id):
    with Session() as db:
        run, schedule = _require(db, run_id)
        if schedule is None:
            raise HTTPException(404, "这一计算单还没有补评排班。")
        return _details(db, schedule, _cups(run))


def report(run_id, body, actor):
    room = _room(body.room)
    seats = int(body.seats)
    if not 1 <= seats <= MAX_SEATS:
        raise HTTPException(422, f"空席应在 1 至 {MAX_SEATS} 之间。")
    with Session.begin() as db:
        run, _ = _require(db, run_id)
        cups = _cups(run)
        schedule = _ensure_schedule(db, run, actor)
        reported = list(dict.fromkeys(body.candidates))
        if not reported:
            raise HTTPException(422, "至少报一个候选盲样。")
        unknown = [sample_id for sample_id in reported if sample_id not in cups]
        if unknown:
            raise HTTPException(422, f"这些盲样不在历史支持不足的候选中：{'、'.join(unknown)}。")
        if len(reported) < seats:
            raise HTTPException(422, "候选数少于空席数，无法排满本室席位。")
        if any(claim.room == room for claim in _claims(db, schedule.id)):
            raise HTTPException(409, "本试样室已开始领样，不能再改报候选与空席。")
        item = db.scalar(select(ScheduleReport).where(
            ScheduleReport.schedule_id == schedule.id, ScheduleReport.room == room,
        ))
        if item is None:
            item = ScheduleReport(schedule_id=schedule.id, room=room)
            db.add(item)
        item.seats = seats
        item.candidates = reported
        item.reporter = actor
        record(db, actor, "schedule_reported", f"{schedule.id}:{room}")
        try:
            db.flush()
        except IntegrityError as exc:
            raise HTTPException(409, "本试样室已报过候选与空席，请刷新后重试。") from exc
        return report_view(item)


def claim(run_id, body, actor):
    room = _room(body.room)
    for attempt in range(RETRIES):
        try:
            return _claim_once(run_id, room, actor)
        except IntegrityError as exc:
            if attempt == RETRIES - 1:
                raise HTTPException(409, "领样时席位被另一间抢先，请刷新后重试。") from exc


def _claim_once(run_id, room, actor):
    with Session.begin() as db:
        run, _ = _require(db, run_id)
        cups = _cups(run)
        schedule = db.scalar(select(Schedule).where(Schedule.run_id == run_id).with_for_update())
        if schedule is None:
            raise HTTPException(409, "两间试样室报过候选与空席后，才轮到领样。")
        reports = _reports(db, schedule.id)
        if room not in reports:
            raise HTTPException(409, "本室还未报候选与空席。")
        claim_rows = _claims(db, schedule.id)
        room_claims = [claim for claim in claim_rows if claim.room == room]
        remaining = reports[room].seats - len(room_claims)
        if remaining <= 0:
            # Already fully seated (e.g. a retry after an interrupted claim): keep the seats as they are.
            return _claim_result(reports[room], room_claims, [])
        taken = [claim.taken() for claim in claim_rows]
        picks = plan(reports[room].candidates, cups, taken, remaining)
        created = []
        for cup, adds_blank in picks:
            item = ScheduleClaim(
                schedule_id=schedule.id, room=room, sample_id=cup.sample_id, process=cup.process,
                conditions=list(cup.conditions), cell=list(cup.cell),
                support_delta_log=cup.gap, adds_blank=adds_blank, claimed_by=actor,
            )
            db.add(item)
            created.append(item)
        record(db, actor, "schedule_claimed", f"{schedule.id}:{room}")
        db.flush()
        return _claim_result(reports[room], room_claims + created, created)


def _claim_result(report_item, room_claims, created) -> dict:
    return {
        "room": report_item.room,
        "label": ROOM_LABELS[report_item.room],
        "seats": report_item.seats,
        "seated": len(room_claims),
        "shortfall": max(0, report_item.seats - len(room_claims)),
        "created": [claim_view(item) for item in created],
        "claims": [claim_view(item) for item in room_claims],
    }


def _cup_view(cup) -> dict:
    return {
        "sample_id": cup.sample_id,
        "process": cup.process,
        "conditions": list(cup.conditions),
        "cell": list(cup.cell),
        "blank": cup.blank,
        "support_delta_log": cup.gap,
    }


def _details(db, schedule, cups) -> dict:
    claim_rows = _claims(db, schedule.id)
    reports = _reports(db, schedule.id)
    taken = [claim.taken() for claim in claim_rows]
    rooms = []
    for room in ROOMS:
        report_item = reports.get(room)
        room_claims = [claim for claim in claim_rows if claim.room == room]
        remaining = (report_item.seats - len(room_claims)) if report_item else 0
        drawable = []
        if report_item is not None and remaining > 0:
            drawable = [_cup_view(cup) for cup, _ in plan(report_item.candidates, cups, taken, remaining)]
        rooms.append({
            "room": room,
            "label": ROOM_LABELS[room],
            "report": report_view(report_item) if report_item else None,
            "seats": report_item.seats if report_item else None,
            "seated": len(room_claims),
            "remaining": remaining,
            "claims": [claim_view(claim) for claim in room_claims],
            "drawable": drawable,
        })
    covered = {claim.cell_tuple() for claim in claim_rows if claim.adds_blank}
    offered = blanks(cups)
    return {
        "schedule": schedule_view(
            schedule,
            [report_view(item) for item in reports.values()],
            [claim_view(item) for item in claim_rows],
        ),
        "rooms": rooms,
        "blank_offered": len(offered),
        "blank_covered": len(offered & covered),
        "cups": [_cup_view(cup) for cup in cups.values()],
    }
