FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt ./
RUN pip install --default-timeout=60 --no-cache-dir -r requirements.txt

COPY simulator.py ./simulator.py

CMD ["python", "simulator.py"]
