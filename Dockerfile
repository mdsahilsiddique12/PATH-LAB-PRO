FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PLP_WEB_MODE=1 \
    PLP_AUTH_ENABLED=false \
    PLP_SKIP_ONBOARDING=true \
    PORT=8080

RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements_web.txt /app/requirements_web.txt
RUN pip install --no-cache-dir -r /app/requirements_web.txt

COPY . /app

EXPOSE 8080

CMD ["python", "web_server.py"]
