# Step 1: build the website
FROM node:24-slim AS website
WORKDIR /site
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
# Both values are public: every visitor's browser receives them. Never put a secret key here.
ARG VITE_SUPABASE_URL=https://zdbgxhtspchfvpeenwre.supabase.co
ARG VITE_SUPABASE_KEY=sb_publishable_VRvCNU4dDfPqpUHb6hOecg_sXj5iycT
RUN npm run build

# Step 2: the API, which also delivers the finished website
FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY . .
COPY --from=website /site/dist frontend/dist
RUN useradd --create-home terrascope && mkdir -p data/processed static/generated outputs && chown -R terrascope data static outputs
USER terrascope
# Limits for a small server with 2 GB of memory
ENV MALLOC_ARENA_MAX=2 GDAL_CACHEMAX=64 TERRASCOPE_MAX_PIXELS=600000 TERRASCOPE_KEEP_FOLDERS=40
CMD ["sh", "-c", "python -m uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
