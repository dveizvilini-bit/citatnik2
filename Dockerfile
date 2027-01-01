FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core fonts-noto-color-emoji ffmpeg && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py meme.py ./
COPY fonts ./fonts

CMD ["python", "-u", "bot.py"]
