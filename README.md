# piano-exam-reader

Piyano Sınav Asistanı'nın nota okuma sunucusu. Bir sayfa resmi alır, notaları (MusicXML) ve sayfadaki yazıları döndürür.

Sayfa yalnızca bellekte işlenir ve okuma bitince silinir. Resim, nota ve yazı ne saklanır ne de kayıtlara yazılır. Kullanılan kitaplıkların kullanım bilgisi göndermesi kapalıdır.

## İstek

`POST /read`, gövde: tek sayfa, JPEG ya da PNG (en çok 12 MB ve 40 megapiksel). Başlık: `Authorization: Bearer <READER_KEY>`

Yanıt: `{xml, words: [{text, conf, x, x1, y, h}], width, height, seconds}`. Sorun olursa `{error, message}`:

| Kod | error | Anlamı |
|---|---|---|
| 401 | `unauthorized` | Anahtar yanlış |
| 413 | `too-large` | Resim çok büyük |
| 415 | `bad-image` | JPEG ya da PNG değil, ya da bozuk |
| 422 | `no-music` | Sayfada nota yok |
| 500 | `failed` | Okunamadı |

## Çalıştırma

    docker build -t reader . && docker run --rm -p 8080:8080 -e READER_KEY=... reader

Bir kopya aynı anda bir sayfa okur; aynı anda gelen her sayfa için ayrı kopya açılır.

Deneme: `python tests/check.py http://127.0.0.1:8080 ANAHTAR` (Pillow gerekir)

## Google Cloud Run'a kurma

[Google Cloud](https://console.cloud.google.com) sayfasında bir proje seçip Cloud Shell'i açın ve şunu çalıştırın:

    git clone https://github.com/hannibalecter/piano-exam-reader && bash piano-exam-reader/kur.sh

Betik yeniden çalıştırılınca sunucuyu günceller, anahtarı değiştirmez. Kullanılmayan sunucu kapanır ve ücret işlemez; deneme aşamasında en fazla 3 kopya açılır (değiştirmek için: `KOPYA=10 bash kur.sh`).

## Lisans

AGPL-3.0 (`LICENSE`). Uses homr (https://github.com/liebharc/homr), licensed under AGPL-3.0. homr değiştirilmeden kullanılır.
homr model weights by the homr contributors, https://github.com/liebharc/homr, licensed under CC BY-SA 4.0.
Tesseract ve dil verisi: Apache-2.0.
