FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_DEFAULT_TIMEOUT=180 PIP_RETRIES=10 HF_HOME=/models
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --upgrade pip && pip install --resume-retries 20 --index-url https://download.pytorch.org/whl/cpu torch && pip install --resume-retries 20 -r requirements.txt
COPY app.py .
COPY src ./src
COPY web ./web
COPY scripts ./scripts
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
