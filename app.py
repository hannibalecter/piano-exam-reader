"""HTTP arayüzü. POST /read: gövdede tek sayfa (JPEG ya da PNG) → {xml, words, width, height, seconds}."""
import hmac
import logging
import os

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

import reader

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024  # bundan küçükse gövde okunur ve düzgün yanıt verilir (sınır: reader.MAX_BYTES)
KEY = os.environ.get("READER_KEY", "")  # deneme anahtarı; üyelik gelince yerini kullanıcı oturumu alacak
if not KEY and os.environ.get("READER_OPEN") != "1":
    raise SystemExit("READER_KEY verilmeli (yalnızca yerel deneme için READER_OPEN=1).")
SOURCE = os.environ.get("SOURCE_URL", "https://github.com/hannibalecter/piano-exam-reader")
# Mağaza uygulamasının web görünümü bu adreslerden istek yapar (Android, iPhone)
ORIGINS = set(filter(None, os.environ.get("ALLOWED_ORIGINS", "https://localhost,capacitor://localhost").split(",")))
STATUS = {"too-large": 413, "bad-image": 415, "no-music": 422}


def fail(code, message, status):
    return jsonify(error=code, message=message), status


@app.after_request
def headers(r):
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Source-Code"] = SOURCE  # AGPL-3.0, madde 13
    origin = request.headers.get("Origin")
    if origin in ORIGINS:
        r.headers["Access-Control-Allow-Origin"] = origin
        r.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
        r.headers["Access-Control-Allow-Methods"] = "POST"
        r.headers["Access-Control-Max-Age"] = "86400"
    r.headers["Vary"] = "Origin"
    return r


@app.get("/")
def about():
    return jsonify(service="piano-exam-reader", source=SOURCE, license="AGPL-3.0")


@app.post("/read")
def read():
    if KEY and not hmac.compare_digest(request.headers.get("Authorization", "").encode(), ("Bearer " + KEY).encode()):
        return fail("unauthorized", "Yetkisiz istek.", 401)
    try:
        return jsonify(reader.read_page(request.get_data()))
    except reader.PageError as e:
        return fail(e.code, str(e), STATUS[e.code])
    except HTTPException:
        raise
    except Exception as e:  # ayrıntıda nota ya da resim bulunabilir; yalnızca hatanın türü yazılır
        logging.getLogger("reader").error("okuma hatası: %s", type(e).__name__)
        return fail("failed", "Sayfa okunamadı.", 500)


@app.errorhandler(413)
def too_large(_):
    return fail("too-large", "Sayfa resmi çok büyük.", 413)
