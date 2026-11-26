"""HTTP contract and role checks for the supplementary tasting schedule."""

import pytest
from fastapi.testclient import TestClient

from migrations.bootstrap import migrate
from src.config.settings import Session, engine
from src.constants.workflow import Role, Stage
from src.models.account import Account
from src.models.run import Run
from src.business.algorithm import analyze
from src.business.demo import demo_rows
from src.services.datasets import save_in
from src.utils.passwords import hash_password

PASSWORD = "Yangfan-demo-2026"


@pytest.fixture(scope="module")
def client():
    migrate(engine)
    with Session.begin() as db:
        for role in Role:
            email = f"{role.value}@demo.local"
            if db.get(Account, email) is None:
                db.add(Account(email=email, role=role.value, password_hash=hash_password(PASSWORD)))
    from src.main import app

    with TestClient(app) as test_client:
        yield test_client


def token(client, role):
    response = client.post("/api/auth/login", json={"email": f"{role}@demo.local", "password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}


@pytest.fixture()
def finished_run():
    rows = demo_rows()
    with Session.begin() as db:
        dataset, _ = save_in(db, "api-demo", rows, "seed", audit=False)
        run = Run(dataset_id=dataset.id, label="补评", parameter=1.3, actor="analyst@demo.local",
                  status=Stage.SUCCEEDED.value, result=analyze(rows, 1.3), attempts=1)
        db.add(run)
        db.flush()
        return run.id


def test_viewer_cannot_open_schedule(client, finished_run):
    response = client.post(f"/api/runs/{finished_run}/schedule", headers=token(client, "viewer"))
    assert response.status_code == 403


def test_full_http_flow(client, finished_run):
    headers = token(client, "analyst")
    opened = client.post(f"/api/runs/{finished_run}/schedule", headers=headers)
    assert opened.status_code == 201
    board = client.get(f"/api/runs/{finished_run}/schedule", headers=headers).json()
    cups = [cup["sample_id"] for cup in board["cups"]]
    assert cups and "YH-P01" not in cups

    assert client.post(f"/api/runs/{finished_run}/schedule/report", headers=headers,
                       json={"room": "first", "seats": 1, "candidates": ["YH-P02", "YH-P07"]}).status_code == 201
    assert client.post(f"/api/runs/{finished_run}/schedule/report", headers=headers,
                       json={"room": "second", "seats": 1, "candidates": ["YH-P07"]}).status_code == 201

    first = client.post(f"/api/runs/{finished_run}/schedule/claim", headers=headers, json={"room": "first"}).json()
    assert [item["sample_id"] for item in first["created"]] == ["YH-P02"]
    second = client.post(f"/api/runs/{finished_run}/schedule/claim", headers=headers, json={"room": "second"}).json()
    assert [item["sample_id"] for item in second["created"]] == ["YH-P07"]

    export = client.get(f"/api/runs/{finished_run}/schedule.csv", headers=headers)
    assert export.status_code == 200
    body = export.content.decode("utf-8-sig")
    assert "第一试样室" in body and "YH-P02" in body


def test_report_rejects_foreign_candidate(client, finished_run):
    headers = token(client, "analyst")
    client.post(f"/api/runs/{finished_run}/schedule", headers=headers)
    response = client.post(f"/api/runs/{finished_run}/schedule/report", headers=headers,
                           json={"room": "first", "seats": 1, "candidates": ["YH-P01"]})
    assert response.status_code == 422


def test_claim_requires_own_report(client, finished_run):
    headers = token(client, "analyst")
    client.post(f"/api/runs/{finished_run}/schedule", headers=headers)
    client.post(f"/api/runs/{finished_run}/schedule/report", headers=headers,
                json={"room": "first", "seats": 1, "candidates": ["YH-P02"]})
    response = client.post(f"/api/runs/{finished_run}/schedule/claim", headers=headers, json={"room": "second"})
    assert response.status_code == 409


def test_reviewer_can_chair_schedule(client, finished_run):
    response = client.post(f"/api/runs/{finished_run}/schedule", headers=token(client, "reviewer"))
    assert response.status_code == 201
