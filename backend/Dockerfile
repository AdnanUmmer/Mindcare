# MindCare API (Django + Channels on Daphne). The same image runs the Celery worker and
# beat; docker-compose picks the command. Production settings by default.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod

WORKDIR /app

COPY requirements/base.txt requirements/base.txt
RUN pip install -r requirements/base.txt

COPY . .

# Never run as root. Private uploads (encrypted) live in a mounted volume.
RUN useradd --create-home --uid 10001 mindcare \
    && mkdir -p /data/media \
    && chown -R mindcare:mindcare /data /app
USER mindcare

EXPOSE 8000
CMD ["daphne", "-b", "0.0.0.0", "-p", "8000", "--proxy-headers", "config.asgi:application"]
