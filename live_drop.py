import os
import json
import time
import requests

FICHIER_CONFIG = "config_tg.json"
SEUIL_CHUTE_PCT = 15.0  # Alerte si une cote chute de >= 15% en direct
INTERVALLE_SEC = 15     # Scan toutes les 15 secondes

def obtenir_identifiants():
    if os.path.exists(FICHIER_CONFIG):
        try:
            with open(FICHIER_CONFIG, "r") as f:
                cfg = json.load(f)
                if cfg.get("token") and cfg.get("chat_id"):
                    return cfg["token"], cfg["chat_id"]
        except Exception:
            pass

    print("=== Configuration Telegram (à faire une seule fois) ===")
    token = input("Collez votre TG_TOKEN : ").strip()
    chat_id = input("Collez votre TG_CHAT_ID : ").strip()
    with open(FICHIER_CONFIG, "w") as f:
        json.dump({"token": token, "chat_id": chat_id}, f)
    return token, chat_id

TG_TOKEN, TG_CHAT_ID = obtenir_identifiants()
historique_cotes = {}

def envoyer_telegram(message):
    domaine = "api.telegram" + ".org"
    url = f"https://{domaine}/bot{TG_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TG_CHAT_ID, "text": message, "parse_mode": "Markdown"}, timeout=5)
    except Exception:
        pass

def scanner_live_sofascore():
    domaine_sofa = "api.sofascore" + ".com"
    url_live = f"https://{domaine_sofa}/api/v1/sport/football/events/live"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    try:
        res = requests.get(url_live, headers=headers, timeout=10)
        if res.status_code != 200:
            return
        matchs = res.json().get("events", [])
    except Exception:
        return

    for m in matchs:
        event_id = m["id"]
        ligue = m.get("tournament", {}).get("name", "Inconnue")
        pays = m.get("tournament", {}).get("category", {}).get("name", "")
        rencontre = f"{m['homeTeam']['name']} vs {m['awayTeam']['name']}"
        score = f"{m.get('homeScore', {}).get('current', 0)}-{m.get('awayScore', {}).get('current', 0)}"

        url_odds = f"https://{domaine_sofa}/api/v1/event/{event_id}/odds/1/all"
        try:
            r_odds = requests.get(url_odds, headers=headers, timeout=5)
            if r_odds.status_code != 200:
                continue
            marches = r_odds.json().get("markets", [])
        except Exception:
            continue

        for market in marches:
            nom_marche = market.get("marketName", "")
            for choice in market.get("choices", []):
                issue = choice.get("name", "")
                frac = choice.get("fractionalValue", "")
                if "/" not in frac:
                    continue
                
                num, den = map(int, frac.split("/"))
                cote = round((num / den) + 1, 2)

                cle = f"{event_id}_{nom_marche}_{issue}"
                if cle in historique_cotes:
                    ancienne_cote = historique_cotes[cle]
                    if ancienne_cote > cote:
                        baisse = ((ancienne_cote - cote) / ancienne_cote) * 100
                        if baisse >= SEUIL_CHUTE_PCT:
                            msg = (
                                f"⚡ *CHUTE LIVE (-{baisse:.1f}%)*\n"
                                f"🌍 {pays} — {ligue}\n"
                                f"⚽ *{rencontre}* (Score: {score})\n"
                                f"📊 {nom_marche} : *{issue}*\n"
                                f"📉 Cote : {ancienne_cote} ➔ *{cote}*"
                            )
                            envoyer_telegram(msg)
                            print(f"Alerte envoyée : {rencontre} ({ancienne_cote} -> {cote})")
                
                historique_cotes[cle] = cote

print("🚀 Scanner Live démarré (1 scan toutes les 15 secondes)...")
envoyer_telegram("🚀 *Scanner Live téléphone démarré !* Surveillance toutes les 15s.")

while True:
    scanner_live_sofascore()
    time.sleep(INTERVALLE_SEC)
