from datetime import datetime, timezone


def utc(value: datetime | None):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None


def dataset_view(dataset, include_rows=False):
    item = {
        "id": dataset.id, "name": dataset.name, "count": len(dataset.rows),
        "checksum": dataset.checksum, "author": dataset.author, "created_at": utc(dataset.created_at),
    }
    if include_rows:
        item["rows"] = dataset.rows
    return item


def run_view(run, include_result=False):
    item = {
        "id": run.id, "dataset_id": run.dataset_id, "label": run.label, "parameter": run.parameter,
        "status": run.status, "error": run.error, "actor": run.actor,
        "created_at": utc(run.created_at), "started_at": utc(run.started_at),
        "finished_at": utc(run.finished_at),
    }
    if include_result:
        item["result"] = run.result
    return item


def review_view(review):
    return {
        "id": review.id, "run_id": review.run_id, "decision": review.decision,
        "samples": review.samples, "note": review.note, "reviewer": review.reviewer,
        "created_at": utc(review.created_at),
    }


def audit_view(event):
    return {"actor": event.actor, "action": event.action, "subject": event.subject, "created_at": utc(event.created_at)}


def report_view(report):
    return {
        "id": report.id, "room": report.room, "seats": report.seats,
        "candidates": report.candidates, "reporter": report.reporter, "created_at": utc(report.created_at),
    }


def claim_view(claim):
    return {
        "id": claim.id, "room": claim.room, "sample_id": claim.sample_id, "process": claim.process,
        "conditions": claim.conditions, "cell": claim.cell, "support_delta_log": claim.support_delta_log,
        "adds_blank": claim.adds_blank, "claimed_by": claim.claimed_by, "created_at": utc(claim.created_at),
    }


def schedule_view(schedule, reports, claims):
    return {
        "id": schedule.id, "run_id": schedule.run_id, "actor": schedule.actor,
        "created_at": utc(schedule.created_at), "reports": reports, "claims": claims,
    }
