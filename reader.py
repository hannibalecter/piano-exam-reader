"""Bir nota sayfasını okur: resim → MusicXML ve sayfadaki yazılar.

Notaları homr (https://github.com/liebharc/homr, AGPL-3.0) okur; homr değiştirilmeden kitaplık olarak kullanılır.
Yazıları Tesseract okur. Sayfa yalnızca bellekteki geçici klasörde (/dev/shm) durur ve okuma bitince silinir.
"""
import contextlib
import io
import os
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

# onnxruntime varsayılan olarak Microsoft'a kullanım bilgisi gönderir; yüklenmeden önce kapatılır
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import onnxruntime as ort  # noqa: E402

ort.disable_telemetry_events()
ort.set_default_logger_severity(3)

from homr import main as homr  # noqa: E402
from homr.music_xml_generator import XmlGeneratorArguments, generate_xml  # noqa: E402
from homr.staff_parsing import parse_staffs  # noqa: E402
from homr.system_repair import repair_systems  # noqa: E402
from homr.transformer.configs import Config  # noqa: E402

MAX_BYTES = 12 * 1024 * 1024  # bir sayfa resmi
MAX_PIXELS = 40_000_000
RAM = "/dev/shm" if os.path.isdir("/dev/shm") else None
TESSDATA = os.environ.get("TESSDATA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "tessdata"))
_texts = ThreadPoolExecutor(1)
_config = Config()
_config.use_gpu_inference = False
_config.use_coreml_encoder = False


class PageError(Exception):
    """Kullanıcının düzeltebileceği sorun. code: uygulamanın tanıdığı ad."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def decode(data: bytes) -> np.ndarray:
    if len(data) > MAX_BYTES:
        raise PageError("too-large", "Sayfa resmi çok büyük.")
    if not (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"):
        raise PageError("bad-image", "Yalnızca JPEG ve PNG okunur.")
    from PIL import Image  # boyut, resim açılmadan önce denetlenir

    try:
        w, h = Image.open(io.BytesIO(data)).size
    except Exception as e:
        raise PageError("bad-image", "Resim açılamadı.") from e
    if w * h > MAX_PIXELS:
        raise PageError("too-large", "Sayfa resmi çok büyük.")
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise PageError("bad-image", "Resim açılamadı.")
    return image


def read_words(image: np.ndarray, folder: str) -> list[dict]:
    """Yazı satırları: {text, conf, x, x1, y, h}, sayfa pikseliyle. Okunamazsa boş liste döner."""
    h, w = image.shape[:2]
    k = min(2, 2600 / max(h, w))
    path = os.path.join(folder, "text.png")
    cv2.imwrite(path, cv2.resize(image, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC))
    try:
        out = subprocess.run(
            ["tesseract", path, "-", "--tessdata-dir", TESSDATA, "-l", "eng", "--oem", "1", "--psm", "11", "--dpi", "200", "-c", "tessedit_create_tsv=1", "-c", "tessedit_create_txt=0"],
            capture_output=True, timeout=45, check=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        ).stdout.decode()
    except (subprocess.SubprocessError, OSError):
        return []
    lines: dict[tuple, dict] = {}
    for row in out.splitlines()[1:]:
        c = row.split("\t")
        if len(c) < 12:
            continue
        key = tuple(c[1:5])
        if c[0] == "4":
            x, y, lw, lh = map(int, c[6:10])
            lines[key] = {"x": x / k, "x1": (x + lw) / k, "y": y / k, "h": lh / k, "t": [], "c": []}
        elif c[0] == "5" and c[11].strip() and key in lines:
            lines[key]["t"].append(c[11])
            lines[key]["c"].append(float(c[10]))
    return [{"text": " ".join(v["t"]), "conf": round(sum(v["c"]) / len(v["c"]), 1), "x": round(v["x"], 1), "x1": round(v["x1"], 1), "y": round(v["y"], 1), "h": round(v["h"], 1)}
            for v in lines.values() if v["t"]]


def prints_time(voices) -> bool:
    """Ölçü işareti ilk notadan önce sayfada gerçekten yazıyor mu? homr yazmıyorsa bir tane üretir."""
    for voice in voices:
        for s in voice:
            if s.rhythm.startswith("timeSignature"):
                return True
            if s.rhythm.startswith("note_"):
                return False
    return False


def drop_first_time(root: ET.Element) -> None:
    for parent in root.iter():
        for child in list(parent):
            if child.tag == "time":
                parent.remove(child)
                return


def read_music(image: np.ndarray, folder: str) -> str:
    path = os.path.join(folder, "page.png")
    cv2.imwrite(path, image)
    config = homr.ProcessingConfig(False, False, False, False, -1, False, False, False, False)
    # homr okuduğu notaları stderr'e yazar; sunucunun kayıtlarına nota düşmesin diye susturulur
    with open(os.devnull, "w") as quiet, contextlib.redirect_stderr(quiet), contextlib.redirect_stdout(quiet):
        try:
            staffs, page, debug, _, _, to_input = homr.detect_staffs_in_image(path, config)
        except homr.NoStaffDetectedError as e:
            raise PageError("no-music", "Bu sayfada nota bulunamadı.") from e
        staffs = repair_systems(debug, staffs)
        voices = parse_staffs(debug, staffs, page, config=_config, page_to_input_image=to_input)
        if not any(s.rhythm.startswith("note_") for v in voices for s in v):
            raise PageError("no-music", "Bu sayfada nota bulunamadı.")
        root = generate_xml(XmlGeneratorArguments(None, None, None), voices, "", None)
    if not prints_time(voices):
        drop_first_time(root)
    return ET.tostring(root, encoding="unicode")


def read_page(data: bytes) -> dict:
    start = time.monotonic()
    image = decode(data)
    with tempfile.TemporaryDirectory(dir=RAM) as folder:
        words = _texts.submit(read_words, image, folder)
        try:
            xml = read_music(image, folder)
        finally:
            lines = words.result()  # klasör silinmeden önce biter
    h, w = image.shape[:2]
    return {"xml": xml, "words": lines, "width": w, "height": h, "seconds": round(time.monotonic() - start, 1)}
