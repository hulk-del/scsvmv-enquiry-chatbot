import json
import os
from app import app
from models import db, FAQ

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "dataset", "faqs.json")

with app.app_context():
    with open(DATA, encoding="utf-8") as handle:
        records = json.load(handle)
    inserted = 0
    for item in records:
        exists = FAQ.query.filter_by(question=item["question"]).first()
        if not exists:
            db.session.add(FAQ(**item))
            inserted += 1
    db.session.commit()
    app.extensions["faq_retriever"].refresh(FAQ.query.filter_by(active=True).all())
    print(f"Seed complete: {inserted} new FAQ records; {FAQ.query.count()} total.")
