# Proofline public demo (S6, D-076). Build from the repository root with the demo bank as a second context:
#   docker buildx build --platform linux/amd64 --build-context demobank=../proofline-demo-bank -t proofline .
# Secrets (GEMINI_API_KEY, MRF_GITHUB_TOKEN) come from the environment at run time, never from the image.

FROM node:20-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM rocker/r-ver:4.6.1
# git: the app reads the model repo's commits; R's scorecard package: M9 (prebuilt binaries via rocker's repository)
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && Rscript -e 'install.packages("scorecard"); library(scorecard)'
COPY --from=ghcr.io/astral-sh/uv:0.5.27 /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /srv/proofline
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY config ./config
COPY data ./data
COPY legacy_models ./legacy_models
COPY scripts ./scripts
COPY results ./results
COPY tests ./tests
COPY README.md LICENSE ./
RUN uv sync --frozen --no-dev
COPY --from=web /web/dist ./web/dist
COPY --from=demobank . /srv/demo-bank

ENV MRF_MODEL_REPO=/srv/demo-bank \
    MRF_LLM_MODE=replay \
    MRF_WORKSPACES=1 \
    MRF_WORKSPACES_DIR=/data/workspaces \
    MRF_WORKSPACE_TEMPLATE=/srv/template \
    MRF_COMPUTE_CACHE=/srv/compute-cache \
    MRF_SECURE_COOKIE=1

# The seeded start every visitor copies, built here from the recorded answers (no LLM calls); building it also
# fills the compute cache, so every visitor's G2 and G3 answer at once (S7)
RUN MRF_WORKSPACES_DIR=/tmp/ws MRF_WORKSPACE_TEMPLATE=/srv/template uv run --no-sync mrf workspace-template \
    && rm -rf /tmp/ws

# gh: "Open issue" calls the GitHub CLI, only ever on the sandbox repo (D-076)
RUN apt-get update && apt-get install -y --no-install-recommends gh && rm -rf /var/lib/apt/lists/*

# Generated code runs without OS isolation on Linux (D-044): the container is the boundary, so not as root
RUN useradd --create-home --uid 10001 app && mkdir -p /data/workspaces \
    && chown -R app /data /srv/proofline /srv/template /srv/compute-cache \
    && git config --system --add safe.directory '*'
USER app
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "mrf", "serve", "--host", "0.0.0.0", "--port", "8000"]
