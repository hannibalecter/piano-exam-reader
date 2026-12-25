#!/bin/bash
# Nota okuma sunucusunu Google Cloud Run'a kurar ya da günceller. Google Cloud Shell'de çalıştırın.
set -euo pipefail
cd "$(dirname "$0")"
AD=nota-okuyucu
BOLGE=${BOLGE:-europe-west1}
KOPYA=${KOPYA:-3} # aynı anda en fazla kaç sayfa okunur; harcamanın üst sınırını da bu belirler
PROJE=$(gcloud config get-value project 2>/dev/null || true)
if [ -z "$PROJE" ] || [ "$PROJE" = "(unset)" ]; then
  echo "Önce proje seçin: gcloud config set project PROJE_KİMLİĞİ"; exit 1
fi
if [ "$(gcloud billing projects describe "$PROJE" --format='value(billingEnabled)' 2>/dev/null || true)" = "False" ]; then
  echo "Bu projeye ödeme hesabı bağlı değil. Google Cloud'da Faturalandırma bölümünden bağlayıp yeniden deneyin."; exit 1
fi
echo "Proje: $PROJE, bölge: $BOLGE"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com --quiet

# Kurulu sunucu varsa anahtarı korunur, yoksa yenisi üretilir
ANAHTAR=$(gcloud run services describe "$AD" --region "$BOLGE" --format=json 2>/dev/null | python3 -c "import json,sys; e=json.load(sys.stdin)['spec']['template']['spec']['containers'][0].get('env',[]); print(next((x.get('value','') for x in e if x['name']=='READER_KEY'),''))" 2>/dev/null || true)
[ -n "$ANAHTAR" ] || ANAHTAR=$(openssl rand -hex 24)

echo "Paket derleniyor ve kuruluyor, birkaç dakika sürer…"
gcloud run deploy "$AD" --source . --region "$BOLGE" --quiet \
  --cpu 2 --memory 4Gi --concurrency 1 --min-instances 0 --max-instances "$KOPYA" --timeout 300 \
  --cpu-throttling --cpu-boost --execution-environment gen2 --allow-unauthenticated \
  --set-env-vars "READER_KEY=$ANAHTAR"

# Eski paketler depolama ücreti doğurmasın: yalnızca son iki paket saklanır
KURAL=$(mktemp); echo '[{"name":"eskiler","action":{"type":"Delete"},"condition":{"olderThan":"1d"}},{"name":"son-ikisi","action":{"type":"Keep"},"mostRecentVersions":{"keepCount":2}}]' > "$KURAL"
gcloud artifacts repositories set-cleanup-policies cloud-run-source-deploy --location "$BOLGE" --policy "$KURAL" --no-dry-run --quiet >/dev/null || echo "Eski paketleri silme kuralı kurulamadı; kurulum etkilenmez."

ADRES=$(gcloud run services describe "$AD" --region "$BOLGE" --format='value(status.url)')
echo "Deneme sayfası okunuyor…"
if curl -sf -m 280 -X POST -H "Authorization: Bearer $ANAHTAR" -H "Content-Type: application/octet-stream" --data-binary @tests/page.png "$ADRES/read" \
  | python3 -c "import json,sys; r=json.load(sys.stdin); n=r['xml'].count('<pitch>'); print(f\"Okunan nota: {n} / 72, süre: {r['seconds']} sn\"); sys.exit(n!=72)"; then
  echo; echo "Kurulum tamam."
else
  echo; echo "Sunucu kuruldu ama deneme sayfası doğru okunmadı."
fi
echo "Adres  : $ADRES"
echo "Anahtar: $ANAHTAR"
echo "Anahtarı kimseyle paylaşmayın; telefonda Hesap > Nota sunucusu bölümüne yazın."
