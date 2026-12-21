FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev postgresql-client cron \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . /app/

# Collect static files at build time
RUN python manage.py collectstatic --noinput || true

EXPOSE 8000
CMD ["gunicorn", "nisdas.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]
