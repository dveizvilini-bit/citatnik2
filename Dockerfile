FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core fonts-noto-color-emoji ffmpeg && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py meme.py boy_kisser.gif boy_kisser_dance.gif boy_kisser_furry.gif humiliate_sauna.jpg humiliate_child.jpg theatre_audience.gif bottle.webp soldering_iron.png slap_hand.gif cucumber.png spin_star.png ./

CMD ["python", "-u", "bot.py"]
