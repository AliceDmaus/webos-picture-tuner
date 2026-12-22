FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY profiles profiles
COPY tuner tuner
ENV TUNER_DATA=/data PYTHONUNBUFFERED=1 TUNER_COMMAND="docker compose run --rm tuner"
VOLUME /data
ENTRYPOINT ["python", "-m", "tuner"]
