FROM node:24-bookworm-slim AS frontend
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home researcher && mkdir /state && chown researcher /state
COPY canscan/ canscan/
COPY --from=frontend /web/dist /app/web/dist
USER researcher
ENV CANSCAN_DB=/state/reviews.sqlite3
CMD ["uvicorn", "canscan.app:local_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
