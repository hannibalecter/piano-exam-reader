"""Çalışan sunucuyu dener: python tests/check.py ADRES ANAHTAR [sayfa.jpeg]
Sayfa verilmezse tests/page.png okunur ve bütün notaları tek tek karşılaştırılır."""
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw

url, key = sys.argv[1].rstrip("/"), sys.argv[2]
own = os.path.join(os.path.dirname(os.path.abspath(__file__)), "page.png")
page = sys.argv[3] if len(sys.argv) > 3 else own


def post(body, k=key):
    q = urllib.request.Request(url + "/read", body, {"Authorization": "Bearer " + k, "Content-Type": "application/octet-stream"})
    try:
        with urllib.request.urlopen(q, timeout=300) as r:
            return r.status, json.load(r), r.headers
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read()), e.headers


def png(size, text=""):
    im = Image.new("RGB", size, "white")
    ImageDraw.Draw(im).text((100, 100), text, fill="black")
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


good = open(page, "rb").read()
bad = 0
for name, args, want in [
    ("yanlış anahtar", (good, "yanlis"), (401, "unauthorized")),
    ("boş gövde", (b"",), (415, "bad-image")),
    ("resim olmayan dosya", (b"%PDF-1.7 deneme",), (415, "bad-image")),
    ("yarım JPEG", (good[:200],), (415, "bad-image")),
    ("çok büyük dosya", (good + b"\0" * 13_000_000,), (413, "too-large")),
    ("çok büyük resim", (png((8000, 6000)),), (413, "too-large")),
    ("beyaz sayfa", (png((1000, 1400)),), (422, "no-music")),
    ("yalnız yazı", (png((1000, 1400), "Merhaba " * 12),), (422, "no-music")),
    ("sağlam sayfa", (good,), (200, None)),
]:
    status, body, head = post(*args)
    ok = (status, body.get("error")) == want and head["Cache-Control"] == "no-store" and head["X-Source-Code"]
    if status == 200:
        ok = ok and body["xml"].count("<note") > 10
    bad += not ok
    print("tamam" if ok else "HATA ", name, status, body.get("error") or f"{body.get('seconds')} sn")
if page == own:
    from make_page import LEFT, RIGHT

    def notes(body):
        got = {"1": [], "2": []}
        for n in ET.fromstring(body["xml"]).iter("note"):
            if n.find("pitch") is not None:
                got[n.findtext("staff") or "1"].append(n.findtext("pitch/step") + n.findtext("pitch/octave"))
        return got

    want = {"1": " ".join(RIGHT).split(), "2": " ".join(LEFT).split()}
    start = time.time()
    with ThreadPoolExecutor(3) as pool:  # aynı anda üç sayfa
        all_ = list(pool.map(lambda _: post(good), range(3)))
    for i, (status, body, _) in enumerate(all_):
        ok = status == 200 and notes(body) == want and body["words"][0]["text"] == "Practice Scale"
        bad += not ok
        print("tamam" if ok else "HATA ", f"72 nota ve başlık, aynı anda okunan sayfa {i + 1}", status, body.get("seconds"), "sn")
    print(f"üç sayfa toplam {time.time() - start:.0f} sn")
sys.exit(bad > 0)
