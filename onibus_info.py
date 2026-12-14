import os
import math
import requests
from datetime import datetime, timezone, timedelta
from playwright.sync_api import sync_playwright

# 1. Canal de notificação ntfy.sh
NTFY_TOPICO = "onibus0162-vitor-jlle"

# 2. Configuração das linhas e pontos de referência
LINHAS = {
    "0162": {
        "nome": "0162 - Norte / Pirabeiraba",
        "url": "https://onibus.info/linhas/0162",
        "lat": -26.2758,
        "lon": -48.8512,
        "raio_km": 4.0
    },
    "4017": {
        "nome": "4017 - Pirabeiraba / Bairro (Volta)",
        "url": "https://onibus.info/linhas/4017",
        "lat": -26.2248,  # Rua Conselheiro Pedreira, 1190 - Pirabeiraba
        "lon": -48.9001,
        "raio_km": 2.5
    }
}

def calcular_distancia_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    return R * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))

def enviar_notificacao(titulo, mensagem):
    resp = requests.post(
        f"https://ntfy.sh/{NTFY_TOPICO}",
        data=mensagem.encode("utf-8"),
        headers={
            "Title": titulo.encode("utf-8"),
            "Priority": "high",
            "Tags": "bus"
        },
        timeout=15
    )
    resp.raise_for_status()

def obter_dados_linhas(linhas_alvo):
    resultados = {codigo: [] for codigo in linhas_alvo}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="pt-BR"
        )
        page = context.new_page()

        for codigo in linhas_alvo:
            capturado = []

            def interceptar(response, lista=capturado):
                if "stoptrips" in response.url and response.status == 200:
                    try:
                        lista.append(response.json())
                    except Exception:
                        pass

            page.on("response", interceptar)
            page.goto(LINHAS[codigo]["url"], wait_until="networkidle", timeout=45000)
            page.wait_for_timeout(4000)
            page.remove_listener("response", interceptar)

            if capturado:
                resultados[codigo] = capturado[0]

        browser.close()

    return resultados

def verificar_onibus():
    fuso_br = timezone(timedelta(hours=-3))
    agora_br = datetime.now(fuso_br)
    hora_str = agora_br.strftime("%H:%M")
    eh_teste_manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"

    if eh_teste_manual:
        linhas_alvo = ["0162", "4017"]
    elif 6 <= agora_br.hour < 9:
        linhas_alvo = ["0162"]
    elif agora_br.hour == 17 or (agora_br.hour == 18 and agora_br.minute <= 10):
        # Inclui tolerância de até 10 min caso o cron das 18:00 atrase na fila do GitHub
        linhas_alvo = ["4017"]
    else:
        print(f"[{hora_str}] Fora das janelas de monitoramento.")
        return

    dados_por_linha = obter_dados_linhas(linhas_alvo)
    mensagens = []

    for codigo in linhas_alvo:
        cfg = LINHAS[codigo]
        dados = dados_por_linha[codigo]
        veiculos = dados if isinstance(dados, list) else dados.get("vehicles", dados.get("trips", []))

        for v in veiculos:
            lat = v.get("lat") or v.get("latitude") or (v.get("position", {}).get("lat"))
            lon = v.get("lng") or v.get("lon") or v.get("longitude") or (v.get("position", {}).get("lng"))

            if lat is None or lon is None:
                continue

            prefixo = v.get("vehicle") or v.get("prefixo") or v.get("id") or "N/A"
            sentido = v.get("direction") or v.get("sentido") or ""
            dist = calcular_distancia_km(cfg["lat"], cfg["lon"], float(lat), float(lon))

            if dist <= cfg["raio_km"]:
                info_sentido = f" ({sentido})" if sentido else ""
                mensagens.append(f"[{codigo}]{info_sentido} Prefixo {prefixo} a {dist:.2f} km do ponto.")

        print(f"[{hora_str}] Linha {codigo}: {len(veiculos)} veículos lidos.")

    if mensagens:
        enviar_notificacao(f"Onibus proximo ({hora_str})", "\n".join(mensagens))
        print(f"[{hora_str}] Notificação enviada com sucesso.")
    elif eh_teste_manual:
        enviar_notificacao(
            f"Teste OK ({hora_str})",
            f"Linhas verificadas: {', '.join(linhas_alvo)}. Nenhum veiculo no raio agora."
        )

if __name__ == "__main__":
    verificar_onibus()
