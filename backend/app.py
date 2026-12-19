import csv
import io
import os
import re
import secrets
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, jsonify, request, Response, g
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_sqlalchemy import SQLAlchemy
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.security import check_password_hash, generate_password_hash
from dotenv import load_dotenv
from models import db, FAQ, Conversation, Feedback
from retrieval import FAQRetriever

load_dotenv()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def normalize_db_url(url):
    if url and url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url or "sqlite:///" + os.path.join(BASE_DIR, "scsvmv.db")

def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "local-dev-only-change-me"),
        SQLALCHEMY_DATABASE_URI=normalize_db_url(os.getenv("DATABASE_URL")),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=16 * 1024,
        JSON_SORT_KEYS=False,
    )
    if test_config:
        app.config.update(test_config)
    db.init_app(app)

    allowed = [x.strip() for x in os.getenv("FRONTEND_ORIGIN", "http://localhost:5173").split(",") if x.strip()]
    CORS(app, resources={r"/api/*": {"origins": allowed or ["http://localhost:5173"]}})
    limiter = Limiter(get_remote_address, app=app, default_limits=["120 per hour"], storage_uri="memory://")
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="scsvmv-admin")
    configured_admin_hash = os.getenv("ADMIN_PASSWORD_HASH") or generate_password_hash(os.getenv("ADMIN_PASSWORD", "change-this-immediately"))
    app.extensions["admin_serializer"] = serializer
    retriever = FAQRetriever()
    app.extensions["faq_retriever"] = retriever

    def refresh_retriever():
        retriever.refresh(FAQ.query.filter_by(active=True).all())

    def admin_required(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            if not token:
                return jsonify(error="Admin authentication required"), 401
            try:
                payload = serializer.loads(token, max_age=60 * 60 * 8)
            except (BadSignature, SignatureExpired):
                return jsonify(error="Invalid or expired admin session"), 401
            if payload.get("role") != "admin":
                return jsonify(error="Forbidden"), 403
            g.admin = payload.get("username")
            return fn(*args, **kwargs)
        return wrapped

    @app.get("/api/health")
    def health():
        return jsonify(status="ok", service="scsvmv-enquiry-api", retrieval_mode=retriever.mode)

    @app.get("/api/faqs")
    def list_faqs():
        query = FAQ.query.filter_by(active=True)
        category = request.args.get("category")
        if category:
            query = query.filter_by(category=category)
        return jsonify(items=[{"id": f.id, "category": f.category, "question": f.question,
            "answer": f.answer, "source_url": f.source_url, "verified_at": f.verified_at}
            for f in query.order_by(FAQ.category, FAQ.id).all()])

    @app.post("/api/chat")
    @limiter.limit("20 per minute")
    def chat():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Request body must be valid JSON"), 400
        message = data.get("message")
        if not isinstance(message, str) or not message.strip():
            return jsonify(error="Please enter a question"), 400
        message = message.strip()
        if len(message) > 1200:
            return jsonify(error="Question must be 1,200 characters or fewer"), 400
        session_id = data.get("session_id") or secrets.token_urlsafe(18)
        if not isinstance(session_id, str) or len(session_id) > 100:
            return jsonify(error="Invalid session_id"), 400
        result = retriever.answer(message)
        conversation = Conversation(
            session_id=session_id, question=message, answer=result["answer"],
            faq_id=result["conversation_faq_id"], confidence=result["confidence"]
        )
        db.session.add(conversation)
        db.session.commit()
        result.update(conversation_id=conversation.id, session_id=session_id)
        return jsonify(result)

    @app.post("/api/feedback")
    def feedback():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Request body must be valid JSON"), 400
        try:
            cid, rating = int(data.get("conversation_id")), int(data.get("rating"))
        except (TypeError, ValueError):
            return jsonify(error="conversation_id and rating are required"), 400
        if rating not in (1, -1):
            return jsonify(error="rating must be 1 or -1"), 400
        if not db.session.get(Conversation, cid):
            return jsonify(error="Conversation not found"), 404
        comment = data.get("comment", "")
        if not isinstance(comment, str) or len(comment) > 1000:
            return jsonify(error="Comment must be 1,000 characters or fewer"), 400
        db.session.add(Feedback(conversation_id=cid, rating=rating, comment=comment.strip()))
        db.session.commit()
        return jsonify(status="saved"), 201

    @app.post("/api/admin/login")
    @limiter.limit("8 per minute")
    def admin_login():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Invalid request"), 400
        username = os.getenv("ADMIN_USERNAME", "admin")
        if data.get("username") != username or not isinstance(data.get("password"), str) or not check_password_hash(configured_admin_hash, data["password"]):
            return jsonify(error="Invalid username or password"), 401
        token = serializer.dumps({"role": "admin", "username": username})
        return jsonify(token=token, expires_in=28800, username=username)

    @app.get("/api/admin/overview")
    @admin_required
    def admin_overview():
        total = Conversation.query.count()
        faq_count = FAQ.query.count()
        top = db.session.query(Conversation.question, db.func.count(Conversation.id).label("count")).group_by(Conversation.question).order_by(db.func.count(Conversation.id).desc()).limit(6).all()
        return jsonify(total_conversations=total, total_faqs=faq_count,
                       matched_answers=Conversation.query.filter(Conversation.faq_id.isnot(None)).count(),
                       top_questions=[{"question": q, "count": c} for q, c in top])

    @app.get("/api/admin/faqs")
    @admin_required
    def admin_faqs():
        rows = FAQ.query.order_by(FAQ.category, FAQ.id).all()
        return jsonify(items=[faq_dict(f) for f in rows])

    def faq_dict(f):
        return {"id": f.id, "category": f.category, "question": f.question, "aliases": f.aliases,
                "answer": f.answer, "source_url": f.source_url, "verified_at": f.verified_at,
                "verified": f.verified, "active": f.active}

    def validate_faq(data):
        required = ["category", "question", "answer", "source_url", "verified_at"]
        if not isinstance(data, dict) or any(not isinstance(data.get(k), str) or not data[k].strip() for k in required):
            return "category, question, answer, source_url and verified_at are required"
        if len(data["question"]) > 500 or len(data["answer"]) > 8000 or len(data["category"]) > 80:
            return "FAQ fields exceed allowed length"
        if not data["source_url"].startswith("https://"):
            return "source_url must use HTTPS"
        aliases = data.get("aliases", [])
        if not isinstance(aliases, list) or len(aliases) > 30 or any(not isinstance(x, str) for x in aliases):
            return "aliases must be a list of up to 30 strings"
        return None

    @app.post("/api/admin/faqs")
    @admin_required
    def create_faq():
        data = request.get_json(silent=True)
        error = validate_faq(data)
        if error:
            return jsonify(error=error), 400
        faq = FAQ(category=data["category"].strip(), question=data["question"].strip(),
            aliases=data.get("aliases", []), answer=data["answer"].strip(), source_url=data["source_url"].strip(),
            verified_at=data["verified_at"].strip(), verified=bool(data.get("verified", False)),
            active=bool(data.get("active", True)))
        db.session.add(faq); db.session.commit(); refresh_retriever()
        return jsonify(item=faq_dict(faq)), 201

    @app.put("/api/admin/faqs/<int:faq_id>")
    @admin_required
    def update_faq(faq_id):
        faq = db.session.get(FAQ, faq_id)
        if not faq: return jsonify(error="FAQ not found"), 404
        data = request.get_json(silent=True); error = validate_faq(data)
        if error: return jsonify(error=error), 400
        for key in ("category", "question", "answer", "source_url", "verified_at"):
            setattr(faq, key, data[key].strip())
        faq.aliases = data.get("aliases", [])
        faq.verified = bool(data.get("verified", False)); faq.active = bool(data.get("active", True))
        db.session.commit(); refresh_retriever()
        return jsonify(item=faq_dict(faq))

    @app.delete("/api/admin/faqs/<int:faq_id>")
    @admin_required
    def delete_faq(faq_id):
        faq = db.session.get(FAQ, faq_id)
        if not faq: return jsonify(error="FAQ not found"), 404
        faq.active = False
        db.session.commit(); refresh_retriever()
        return jsonify(status="archived")

    @app.get("/api/admin/conversations")
    @admin_required
    def admin_conversations():
        rows = Conversation.query.order_by(Conversation.created_at.desc()).limit(250).all()
        return jsonify(items=[{"id": c.id, "question": c.question, "answer": c.answer,
            "confidence": c.confidence, "created_at": c.created_at.isoformat() if c.created_at else None,
            "category": c.faq.category if c.faq else "Unmatched"} for c in rows])

    @app.get("/api/admin/export.csv")
    @admin_required
    def export_csv():
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["id", "created_at", "session_id", "question", "answer", "confidence", "faq_id"])
        for c in Conversation.query.order_by(Conversation.created_at.desc()).all():
            writer.writerow([c.id, c.created_at.isoformat() if c.created_at else "", c.session_id, c.question, c.answer, c.confidence, c.faq_id or ""])
        return Response(output.getvalue(), mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=scsvmv-enquiries.csv"})

    with app.app_context():
        db.create_all()
        # Safe first-run seed: populate an empty database from the repository knowledge base.
        if FAQ.query.count() == 0:
            import json
            dataset_candidates = [
                os.path.join(BASE_DIR, "dataset", "faqs.json"),
                os.path.join(BASE_DIR, "..", "dataset", "faqs.json"),
            ]
            dataset_path = next((path for path in dataset_candidates if os.path.exists(path)), None)
            if dataset_path:
                try:
                    with open(dataset_path, encoding="utf-8") as handle:
                        for item in json.load(handle):
                            db.session.add(FAQ(**item))
                    db.session.commit()
                except Exception:
                    db.session.rollback()
                    app.logger.exception("Initial FAQ seeding failed")
        refresh_retriever()
    return app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=os.getenv("FLASK_ENV") == "development")
