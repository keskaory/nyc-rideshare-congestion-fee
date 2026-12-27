FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends curl openjdk-17-jre-headless procps && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "-m", "pytest", "-q"]
