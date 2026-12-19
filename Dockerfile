FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY guess ./guess
COPY repository ./repository
COPY run.py ./
COPY docker ./docker

EXPOSE 5000

CMD ["python", "docker/backend-start.py"]
