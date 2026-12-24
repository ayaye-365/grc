FROM python:3.13-slim

WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends iptables util-linux \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY policies ./policies
COPY fixtures ./fixtures
COPY sdk ./sdk
COPY docker/gateway-entrypoint.sh /usr/local/bin/gateway-entrypoint
RUN chmod 755 /usr/local/bin/gateway-entrypoint

ENTRYPOINT ["/usr/local/bin/gateway-entrypoint"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
