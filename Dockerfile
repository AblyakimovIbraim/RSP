FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HTTP_HOST=0.0.0.0

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && groupadd --system --gid 10001 stayrent \
    && useradd --system --uid 10001 --gid stayrent --no-create-home stayrent

COPY app/ ./app/

USER stayrent
EXPOSE 8000
CMD ["python", "-m", "app.main"]
