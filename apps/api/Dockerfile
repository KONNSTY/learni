FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PYTHON_DOWNLOADS=never
WORKDIR /srv/apps/api
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*

COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN pip install --no-cache-dir uv==0.12.23 && uv sync --locked --no-dev --extra redis --no-install-project
COPY apps/api/learni_api ./learni_api
RUN uv sync --locked --no-dev --extra redis --no-editable

COPY packages/contracts/schemas /srv/packages/contracts/schemas
COPY content /srv/content
ENV PATH="/srv/apps/api/.venv/bin:$PATH" CONTENT_DIR=/srv/content CONTRACTS_DIR=/srv/packages/contracts APP_ENV=prod
RUN useradd -r -u 10001 app && install -d -o app -g app -m 0700 /var/lib/learni/public-audio /var/lib/learni/private-audio
USER app
EXPOSE 8000
CMD ["uvicorn", "learni_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
