"""With a public address, strangers use the same server: each may only reach their own chats."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from baaji.app import create_app

HIJAB = "Interview mein bola hijab utaarna padega"


@pytest.fixture
def app(coach, config):
    config["app"]["shared"] = True
    return create_app(config, coach)


def begin(client):
    session = client.post("/api/sessions", json={"name": "Zara", "consent": {"use_coach": True}}).json()["session"]
    assert client.post(f"/api/sessions/{session}/messages", json={"text": HIJAB}).status_code == 200
    return session


def test_visitors_cannot_see_or_touch_each_others_chats(app):
    first, second = TestClient(app), TestClient(app)
    hers, other = begin(first), begin(second)
    assert [c["id"] for c in first.get("/api/sessions").json()] == [hers]
    assert [c["id"] for c in second.get("/api/sessions").json()] == [other]
    path = f"/api/sessions/{hers}"
    assert second.get(path).status_code == 404
    assert second.post(path + "/messages", json={"text": "hello"}).status_code == 404
    assert second.post(path + "/check-in").status_code == 404
    assert second.delete(path).status_code == 404
    second.delete("/api/sessions")   # "Delete my data" deletes only the visitor's own
    assert second.get("/api/sessions").json() == []
    assert first.get(path).status_code == 200


def test_sharing_closes_what_visitors_do_not_need(app):
    client = TestClient(app)
    assert client.get("/api/config").json()["name"] == ""
    for path in ("/docs", "/openapi.json", "/v1/models"):
        assert client.get(path).status_code == 404


def test_many_visitors_at_once(app):
    clients = [TestClient(app) for _ in range(12)]
    with ThreadPoolExecutor(12) as pool:
        sessions = list(pool.map(begin, clients))
    assert [[c["id"] for c in client.get("/api/sessions").json()] for client in clients] == [[s] for s in sessions]
