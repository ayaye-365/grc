FROM python:3.13-slim

WORKDIR /service
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.7.1+cpu && \
    pip install --no-cache-dir -r requirements.txt
COPY app.py .
COPY download_model.py .

EXPOSE 8001
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8001"]
