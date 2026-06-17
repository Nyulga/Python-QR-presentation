FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml README.md ./
COPY app ./app
COPY database ./database
COPY scripts ./scripts
RUN pip install --no-cache-dir -U pip && pip install --no-cache-dir .
RUN addgroup --system apsys \
  && adduser --system --ingroup apsys apsys \
  && mkdir -p /app/backups \
  && chown -R apsys:apsys /app
USER apsys

EXPOSE 8000 8080
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--timeout-keep-alive", "10"]
