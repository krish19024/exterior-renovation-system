# For a Hugging Face Docker Space. Same as the Dockerfile in the repository root,
# but it takes the code from GitHub, so the Space needs only this file and README.md.
FROM alpine/git@sha256:9715cfe170c5ace9f686bf65e325bca30296b8ad7ba20a910e4db2df17a224d5 AS source
# Put a full commit id (40 characters) here instead of main to always build the same code
ARG VERSION=main
RUN git init -q /src && cd /src \
 && git fetch -q --depth 1 https://github.com/krish19024/exterior-renovation-system.git "$VERSION" && git checkout -q FETCH_HEAD

FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS web
WORKDIR /web
COPY --from=source /src/frontend/package.json /src/frontend/package-lock.json ./
RUN npm ci
COPY --from=source /src/frontend/ ./
RUN npm run build

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user/app
ENV PATH=/home/user/.local/bin:$PATH PYTHONUNBUFFERED=1 COOKIE_SECURE=true PORT=7860
# A public server forgets guests who stay away for 30 days, and does not need the API pages
ENV GUEST_DAYS=30 API_DOCS=false
# Believe the visitor's address only from a proxy on a private network. Anyone can send that header
ENV FORWARDED_ALLOW_IPS=127.0.0.0/8,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,100.64.0.0/10,fc00::/7
COPY --chown=user --from=source /src/backend/requirements.lock backend/
# Exact versions, and only files with a known hash
RUN pip install --no-cache-dir --user --require-hashes --only-binary=:all: -r backend/requirements.lock
COPY --chown=user --from=source /src/backend/ backend/
COPY --chown=user --from=web /web/dist frontend/dist
WORKDIR /home/user/app/backend
# Fetch the AI models now, so the first visitor does not wait for them
RUN python -m app.scripts.download_models
EXPOSE 7860
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers"]
