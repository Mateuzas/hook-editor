# One image: Python 3.11 pipeline + Node 22 / Remotion renderer + ffmpeg + Chromium runtime libs.
FROM node:22-bookworm-slim AS node

FROM python:3.11-slim-bookworm

COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

# ffmpeg (Debian build has zscale/libzimg for HDR tone mapping, lut3d, loudnorm, sidechaincompress),
# espeak-ng (piper phonemizer fallback), and the shared libs Remotion's headless Chrome needs.
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg make git ca-certificates espeak-ng \
      libnss3 libdbus-1-3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 \
      libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 libpango-1.0-0 \
      libcairo2 libgomp1 fonts-liberation \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # CPU-only PyTorch wheels (avoids multi-GB CUDA downloads on x86)
    PIP_EXTRA_INDEX_URL=https://download.pytorch.org/whl/cpu \
    # model caches live in the named volume mounted at /models
    HF_HOME=/models/huggingface \
    TORCH_HOME=/models/torch \
    XDG_CACHE_HOME=/models/cache \
    HOOK_EDITOR_ROOT=/app \
    TQDM_DISABLE=1

WORKDIR /app

# Python deps first (cached layer), installed editable so the bind-mounted source is used live.
COPY pipeline/pyproject.toml pipeline/pyproject.toml
COPY pipeline/hook_editor/__init__.py pipeline/hook_editor/__init__.py
RUN pip install -e "./pipeline[align,fixture,dev]"

# Node deps + Remotion's headless Chrome. compose mounts an anonymous volume over
# render/node_modules so the bind-mounted repo (with macOS node_modules) can't hide these.
WORKDIR /app/render
COPY render/package.json render/package-lock.json ./
RUN npm ci && npx remotion browser ensure

WORKDIR /app
COPY . .

CMD ["hook-editor", "--help"]
