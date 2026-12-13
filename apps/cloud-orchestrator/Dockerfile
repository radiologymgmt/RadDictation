FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY packages/event-schemas ./packages/event-schemas
COPY apps/cloud-orchestrator ./apps/cloud-orchestrator
COPY seeds ./seeds

RUN pip install --no-cache-dir ./packages/event-schemas "./apps/cloud-orchestrator[gcp]"

EXPOSE 8000
CMD ["uvicorn", "radscribe_orchestrator.main:app", "--host", "0.0.0.0", "--port", "8000"]
