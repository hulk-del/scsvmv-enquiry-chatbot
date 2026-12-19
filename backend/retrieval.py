import os
import re
from functools import lru_cache
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

class FAQRetriever:
    def __init__(self):
        self.model = None
        self.mode = "tfidf-fallback"
        self.threshold = float(os.getenv("SEMANTIC_THRESHOLD", "0.43"))
        self.model_name = os.getenv("MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2")
        self.enable_transformers = os.getenv("ENABLE_SENTENCE_TRANSFORMERS", "false").lower() == "true"
        self.items = []
        self.vectorizer = None
        self.matrix = None
        self.embeddings = None
        self._load_model()

    def _load_model(self):
        if not self.enable_transformers:
            return
        try:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(self.model_name)
            self.mode = "sentence-transformers"
        except Exception:
            # The application remains usable in restricted/offline environments.
            self.model = None

    def _text(self, faq):
        return " ".join([faq.question] + (faq.aliases or []))

    def refresh(self, faqs):
        self.items = [f for f in faqs if f.active]
        corpus = [self._text(f) for f in self.items]
        if not corpus:
            self.matrix = None
            return
        if self.model:
            self.embeddings = self.model.encode(corpus, normalize_embeddings=True)
        else:
            self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
            self.matrix = self.vectorizer.fit_transform(corpus)

    def search(self, query):
        if not self.items:
            return None, 0.0
        if self.model:
            q = self.model.encode([query], normalize_embeddings=True)
            scores = (self.embeddings @ q[0]).tolist()
        else:
            qv = self.vectorizer.transform([query])
            scores = cosine_similarity(qv, self.matrix)[0].tolist()
        index = max(range(len(scores)), key=scores.__getitem__)
        return self.items[index], float(scores[index])

    def answer(self, query):
        faq, score = self.search(query)
        if faq is None or score < self.threshold or not faq.verified:
            return {
                "answer": "I couldn't find a verified answer to that question in the university information currently available. Please contact the SCSVMV administration through registrar@kanchiuniv.ac.in or use the official website for confirmation.",
                "source_url": "https://kanchiuniv.ac.in/contact_us/",
                "source_label": "Official university contact page",
                "category": "General enquiry",
                "confidence": round(score, 3),
                "matched": False,
                "conversation_faq_id": None
            }
        return {
            "answer": faq.answer,
            "source_url": faq.source_url,
            "source_label": "Official SCSVMV source",
            "category": faq.category,
            "confidence": round(score, 3),
            "matched": True,
            "conversation_faq_id": faq.id
        }
