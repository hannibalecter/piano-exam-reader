FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr ca-certificates curl && rm -rf /var/lib/apt/lists/*
# onnxruntime'ın Microsoft'a kullanım bilgisi göndermesi kapalı
ENV ORT_DISABLE_TELEMETRY=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Modeller pakete konur; sunucu çalışırken hiçbir şey indirmez
RUN python -c "from homr.main import download_weights; download_weights(False, False, False)"
# Uygulamanın tarayıcı sürümüyle aynı dil verisi (npm: @tesseract.js-data/eng 1.0.0)
RUN mkdir tessdata && curl -fsSL https://registry.npmjs.org/@tesseract.js-data/eng/-/eng-1.0.0.tgz | tar -xzO package/4.0.0_best_int/eng.traineddata.gz | gunzip > tessdata/eng.traineddata
COPY reader.py app.py LICENSE README.md ./
RUN useradd -r okuyucu
USER okuyucu
ENV PYTHONUNBUFFERED=1 PORT=8080
# Bir kopya aynı anda bir sayfa okur; aynı anda gelen sayfalar için kopya sayısı artar
CMD exec gunicorn --no-control-socket --preload -w 1 -t 300 -b 0.0.0.0:$PORT app:app
