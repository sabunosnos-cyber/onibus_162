import os
import math
import requests
from datetime import datetime, timezone, timedelta

# 1. Configurações da API do Ônibus (Linha 0162 - Norte/Pirabeiraba)
API_ONIBUS_URL = "https://onibus.info/api/stoptrips/-0162"
HEADERS_ONIBUS = {
    "accept": "application/json, text/plain, */*",
    "referer": "https://onibus.info/linhas/0162",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
}

# 2. Configurações do Telegram (via GitHub Secrets)
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

# 3. Coordenadas da parada: Rua Tenente Antônio João, 1498 - Bom Retiro
PONTO_LAT = -26.2758
PONTO_LON = -48.8512

def calcular_distancia_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    return R * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))

def enviar_telegram(mensagem):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        raise ValueError("Secrets TELEGRAM_TOKEN ou TELEGRAM_CHAT_ID não configuradas.")
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": mensagem,
        "parse_mode": "Markdown"
    }
    resp = requests.post(url, json=payload, timeout=15)
    resp.raise_for_status()

def verificar_onibus():
    fuso_br = timezone(timedelta(hours=-3))
    agora_br = datetime.now(fuso_br)

    resp = requests.get(API_ONIBUS_URL, headers=HEADERS_ONIBUS, timeout=15)
    resp.raise_for_status()

    dados = resp.json()
    veiculos = dados if isinstance(dados, list) else dados.get("vehicles", dados.get("trips", []))

    mensagens = []
    for v in veiculos:
        lat = v.get("lat") or v.get("latitude") or (v.get("position", {}).get("lat"))
        lon = v.get("lng") or v.get("lon") or v.get("longitude") or (v.get("position", {}).get("lng"))

        if lat is None or lon is None:
            continue

        prefixo = v.get("vehicle") or v.get("prefixo") or v.get("id") or "N/A"
        sentido = v.get("direction") or v.get("sentido") or ""

        dist = calcular_distancia_km(PONTO_LAT, PONTO_LON, float(lat), float(lon))

        # Filtra veículos a menos de 4 km do ponto
        if dist <= 4.0:
            info_sentido = f" ({sentido})" if sentido else ""
            mensagens.append(f"🚌 *0162{info_sentido}* — Prefixo `{prefixo}` está a *{dist:.2f} km* do ponto.")

    hora_str = agora_br.strftime("%H:%M")
    if mensagens:
        texto = f"📍 *Atualização Linha 0162 ({hora_str})*\n\n" + "\n".join(mensagens)
        enviar_telegram(texto)
        print(f"[{hora_str}] Notificação enviada com sucesso.")
    else:
        print(f"[{hora_str}] Nenhum ônibus num raio de 4 km.")
        # Se foi acionado manualmente pelo botão "Run workflow", envia confirmação de teste
        if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
            enviar_telegram(f"✅ *Teste concluído ({hora_str})!* Conexão ativa. Nenhum ônibus 0162 num raio de 4 km agora.")

if __name__ == "__main__":
    verificar_onibus()
