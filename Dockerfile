# Base image comes from PYTHON_IMAGE in .env (docker-compose.yml passes it as a build arg).
ARG PYTHON_IMAGE
FROM ${PYTHON_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY app ./app

RUN pip install --no-cache-dir . \
    && useradd --create-home --user-group --shell /usr/sbin/nologin app \
    && chown -R app:app /app

USER app

# API_HOST and API_PORT come from .env at run time. The Celery services in
# docker-compose.yml replace this command with their own.
CMD ["sh", "-c", "exec uvicorn app.main:app --host \"${API_HOST:?Set API_HOST in .env}\" --port \"${API_PORT:?Set API_PORT in .env}\""]
