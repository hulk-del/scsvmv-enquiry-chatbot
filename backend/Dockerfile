FROM python:3.11-slim
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY dataset/ /dataset/
ENV PORT=10000
CMD ["gunicorn", "--bind", "0.0.0.0:10000", "app:app"]
