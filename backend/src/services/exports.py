from fastapi import HTTPException
from fastapi.responses import FileResponse, Response

from src.business.profile import PROFILE
from src.config.settings import ARTIFACTS, Session
from src.constants.workflow import Decision
from src.services import reviews, runs, scheduling
from src.utils.csv_data import render_csv

SCHEDULE_COLUMNS = ("room_label", "room", "status", "sample_id", "process", "cell", "support_delta_log")


def result_keys():
    return [column["key"] for column in PROFILE["result_columns"]]


def download(run_id):
    with Session() as db:
        run = runs.require(db, run_id)
        if not run.artifact:
            raise HTTPException(409, "计算完成后才能导出。")
        path = ARTIFACTS / run.artifact
        if not path.is_file():
            raise HTTPException(409, "找不到导出产物，请创建新的计算单。")
        return FileResponse(path, media_type="text/csv; charset=utf-8", filename=f"{run_id}-analysis.csv")


def signed_download(run_id):
    with Session() as db:
        run = runs.require(db, run_id)
        review = reviews.lookup(db, run_id)
        if review is None or review.decision != Decision.APPROVE.value:
            raise HTTPException(409, "复核员签发后才能下载交接单。")
        selected = set(review.samples)
        rows = [
            {**row, "reviewer": review.reviewer, "review_note": review.note}
            for row in run.result["rows"] if row["sample_id"] in selected
        ]
        contents = render_csv(rows, result_keys() + ["reviewer", "review_note"], protect=True)
        return Response(
            "\ufeff" + contents,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{run_id}-handoff.csv"'},
        )


def schedule_download(run_id):
    board = scheduling.detail(run_id)
    rows = []
    for room in board["rooms"]:
        for claim in room["claims"]:
            rows.append({
                "room_label": room["label"],
                "room": room["room"],
                "status": "已排定",
                "sample_id": claim["sample_id"],
                "process": claim["process"],
                "cell": "/".join(str(value) for value in claim["cell"]),
                "support_delta_log": claim["support_delta_log"],
            })
        for item in room["drawable"]:
            rows.append({
                "room_label": room["label"],
                "room": room["room"],
                "status": "可领",
                "sample_id": item["sample_id"],
                "process": item["process"],
                "cell": "/".join(str(value) for value in item["cell"]),
                "support_delta_log": item["support_delta_log"],
            })
    if not rows:
        raise HTTPException(409, "还没有领到杯，暂无可导出的排班结果。")
    contents = render_csv(rows, SCHEDULE_COLUMNS, protect=True)
    return Response(
        "\ufeff" + contents,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{run_id}-schedule.csv"'},
    )
