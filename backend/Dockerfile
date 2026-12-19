FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .

RUN useradd --create-home --uid 10001 firstgear
USER firstgear

EXPOSE 8000
# Migrations + idempotent seed run on every start; both are safe to repeat.
CMD ["sh", "-c", "python -m app.manage migrate && python -m app.manage seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
