import os
import sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from app import create_app
from models import db, FAQ, Conversation

@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "testadmin")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-password-123")
    monkeypatch.setenv("FRONTEND_ORIGIN", "http://localhost:5173")
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret", "SQLALCHEMY_DATABASE_URI": "sqlite:///" + str(tmp_path / "test.db"), "RATELIMIT_ENABLED": False})
    with app.app_context():
        db.drop_all(); db.create_all()
        db.session.add(FAQ(category="Admissions", question="How do I apply for admission?",
            aliases=["application process"], answer="Apply through the official admissions portal.",
            source_url="https://kanchiuniv.ac.in/admissions-home/", verified_at="2026-12-16", verified=True))
        db.session.commit()
        app.extensions["faq_retriever"].refresh(FAQ.query.all())
        with app.test_client() as c:
            yield c

def test_health(client):
    assert client.get("/api/health").json["status"] == "ok"

def test_faq_listing(client):
    assert len(client.get("/api/faqs").json["items"]) == 1

def test_empty_and_malformed_chat(client):
    assert client.post("/api/chat", json={"message": " "}).status_code == 400
    assert client.post("/api/chat", data="not-json", content_type="application/json").status_code == 400

def test_long_chat(client):
    assert client.post("/api/chat", json={"message": "x" * 1201}).status_code == 400

def test_chat_persists(client):
    response = client.post("/api/chat", json={"message": "How do I apply for admission?"})
    assert response.status_code == 200
    assert Conversation.query.count() == 1

def test_unknown_fallback(client):
    response = client.post("/api/chat", json={"message": "Tell me tomorrow's weather on Mars"})
    assert response.status_code == 200
    assert response.json["matched"] is False

def test_admin_protected_and_login(client):
    assert client.get("/api/admin/overview").status_code == 401
    login = client.post("/api/admin/login", json={"username": "testadmin", "password": "test-password-123"})
    assert login.status_code == 200
    headers = {"Authorization": "Bearer " + login.json["token"]}
    assert client.get("/api/admin/overview", headers=headers).status_code == 200

def test_admin_faq_crud(client):
    login = client.post("/api/admin/login", json={"username": "testadmin", "password": "test-password-123"})
    headers = {"Authorization": "Bearer " + login.json["token"]}
    payload = {"category":"Campus","question":"Where is the campus?","aliases":["location"],
        "answer":"At Enathur.","source_url":"https://kanchiuniv.ac.in/contact_us/",
        "verified_at":"2026-12-16","verified":True}
    created = client.post("/api/admin/faqs", json=payload, headers=headers)
    assert created.status_code == 201
    faq_id = created.json["item"]["id"]
    assert client.delete(f"/api/admin/faqs/{faq_id}", headers=headers).status_code == 200
