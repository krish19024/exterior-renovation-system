# One container: builds the React app, then serves it together with the API.
FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user/app
ENV PATH=/home/user/.local/bin:$PATH PYTHONUNBUFFERED=1 COOKIE_SECURE=true PORT=7860
COPY --chown=user backend/requirements.txt backend/
RUN pip install --no-cache-dir --user -r backend/requirements.txt
COPY --chown=user backend/ backend/
COPY --chown=user --from=web /web/dist frontend/dist
WORKDIR /home/user/app/backend
# Fetch the AI models now, so the first visitor does not wait for them
RUN python -m app.scripts.download_models
EXPOSE 7860
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'"]
