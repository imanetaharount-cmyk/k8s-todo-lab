# ── Stage 1 : builder ────────────────────────────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /app
COPY app/requirements.txt .

# Installe les dépendances dans un venv isolé
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

# ── Stage 2 : image finale (légère) ─────────────────────────────────────────
FROM python:3.12-slim

# Bonne pratique : utilisateur non-root
RUN useradd --create-home appuser
WORKDIR /app

# Copie uniquement le venv compilé + le code
COPY --from=builder /opt/venv /opt/venv
COPY app/ .

USER appuser
ENV PATH="/opt/venv/bin:$PATH"

EXPOSE 8000

# Lancement avec uvicorn (prod : workers = 2×CPU+1)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
