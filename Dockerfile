
# Stage 1: Build React frontend
FROM node:22-alpine AS frontend-builder

WORKDIR /frontend

COPY frontend/package*.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build


# Stage 2: Python backend and web server
FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
ENV ESG_SKIP_DOTENV=1
ENV STORAGE_DIR=/app/storage
ENV HF_HOME=/app/storage/huggingface

# Install Nginx and Supervisor
RUN apt-get update && apt-get install -y --no-install-recommends \
    nginx \
    supervisor \
    && rm -rf /var/lib/apt/lists/*

# Install CPU-only PyTorch (avoid unnecessary NVIDIA GPU libraries)
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch

# Install remaining Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend and data
COPY app/ ./app/
COPY data/ ./data/
COPY tests/ ./tests/

# Copy frontend production build
COPY --from=frontend-builder /frontend/dist /usr/share/nginx/html

# Install web server configurations
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY supervisord.conf /etc/supervisor/supervisord.conf

# Create storage directories
RUN mkdir -p /app/storage/uploads \
    /app/storage/cache \
    /app/storage/runs \
    /app/storage/reports \
    /app/storage/questionnaires \
    /app/storage/huggingface

EXPOSE 10000

CMD ["supervisord", "-n", "-c", "/etc/supervisor/supervisord.conf"]
