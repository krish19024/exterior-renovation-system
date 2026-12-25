# For a Hugging Face Docker Space. Same as the Dockerfile in the repository root,
# but it takes the code from GitHub, so the Space needs only this file and README.md.
FROM alpine/git AS source
RUN git clone --depth 1 https://github.com/krish19024/exterior-renovation-system.git /src

FROM node:24-slim AS web
WORKDIR /web
COPY --from=source /src/frontend/package.json /src/frontend/package-lock.json ./
RUN npm ci
COPY --from=source /src/frontend/ ./
RUN npm run build

FROM python:3.12-slim
RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user/app
ENV PATH=/home/user/.local/bin:$PATH PYTHONUNBUFFERED=1 COOKIE_SECURE=true PORT=7860
COPY --chown=user --from=source /src/backend/requirements.txt backend/
RUN pip install --no-cache-dir --user -r backend/requirements.txt
COPY --chown=user --from=source /src/backend/ backend/
COPY --chown=user --from=web /web/dist frontend/dist
WORKDIR /home/user/app/backend
# Fetch the AI models now, so the first visitor does not wait for them
RUN python -m app.scripts.download_models
EXPOSE 7860
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'"]
