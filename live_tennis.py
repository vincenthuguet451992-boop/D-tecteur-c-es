import os
import requests
from datetime import datetime
from zoneinfo import ZoneInfo

LIVE_TENNIS_KEY = os.environ.get('LIVE_TENNIS_KEY')
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')

def envoyer_telegram(message):
    s = chr(47)
    base_tg = "api." + "telegram.org"
    url = "https:" + s + s + base_tg + s + "bot" + str(TELEGRAM_TOKEN).strip() + s + "sendMessage"
    payload = {"chat_id": str(TELEGRAM_CHAT_ID).strip(), "text": message}
    try:
        r = requests.post(url, json=payload, timeout=15)
        print(f"Statut Telegram : {r.status_code}")
    except Exception as e:
        print(f"Erreur Telegram : {e}")

def suivre_tennis_direct():
    s = chr(47)
    base_api = "api." + "livetennisapi.com"
    url = "https:" + s + s + base_api + s + "api" + s + "public" + s + "v1" + s + "matches"
    
    headers = {
        'X-API-Key': str(LIVE_TENNIS_KEY).strip()
    }
    params = {
        'status': 'live'
    }

    response = requests.get(url, headers=headers, params=params, timeout=15)
    if response.status_code != 200:
        print(f"Erreur Live Tennis API : {response.status_code} | {response.text}")
        return

    matchs = response.json().get('data', [])
    print(f"[Live Tennis] {len(matchs)} match(s) en cours actuellement.")

    if not matchs:
        return

    heure_fr = datetime.now(ZoneInfo('Europe/Paris')).strftime('%Hh%M')
    lignes = [f"🎾 TENNIS EN DIRECT ({heure_fr}) — {len(matchs)} match(s) :\n"]

    for m in matchs[:15]: # Limite aux 15 premiers matchs pour garder un message lisible
        tournoi = m.get('tournament', {}).get('name', 'Tournoi')
        p1 = m.get('player1', {}).get('name', 'Joueur 1')
        p2 = m.get('player2', {}).get('name', 'Joueur 2')
        score = m.get('score', {}).get('sets', '')
        points = m.get('score', {}).get('points', '')
        
        info_score = f"{score} ({points})".strip() if score or points else "En cours"
        lignes.append(f"• [{tournoi}] {p1} vs {p2} -> {info_score}")

    envoyer_telegram("\n".join(lignes)[:4000])

if __name__ == '__main__':
    suivre_tennis_direct()
  
