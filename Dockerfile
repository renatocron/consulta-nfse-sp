FROM python:3.12-slim

WORKDIR /app

# System deps for lxml and cryptography
RUN apt-get update && apt-get install -y --no-install-recommends \
        libxml2-dev libxslt1-dev gcc libssl-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY consultar_nfse.py app.py ./
COPY templates/ templates/

# /app/config is mounted at runtime — contains the .pfx and pfx_password file
ENV CONFIG_DIR=/app/config

EXPOSE 5000

CMD ["python", "app.py"]
