FROM python:3.11-slim

WORKDIR /workspace

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-swa \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt backend/requirements-docker.txt /workspace/backend/
RUN pip install --no-cache-dir -r /workspace/backend/requirements-docker.txt

COPY backend /workspace/backend
COPY ai /workspace/ai
COPY data /workspace/data

ENV PYTHONPATH=/workspace/backend:/workspace
WORKDIR /workspace/backend

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
