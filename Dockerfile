# Backend image: FastAPI app served by uvicorn as a non-root user.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATABASE_URL=sqlite+aiosqlite:////app/data/trustagent.db

WORKDIR /app
COPY Backend/requirements.txt .
RUN pip install -r requirements.txt

COPY Backend/ ./Backend/
RUN useradd --create-home --uid 10001 app && mkdir -p /app/data && chown app /app/data
USER app

WORKDIR /app/Backend
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
