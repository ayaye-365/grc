FROM python:3.15-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY policies ./policies
COPY fixtures ./fixtures
COPY sdk ./sdk

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
