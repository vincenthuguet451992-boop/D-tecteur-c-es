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

def extraire_texte(valeur, defaut=''):
    if isinstance(valeur, dict):
        return str(valeur.get('name') or valeur.get('title') or defaut)
    if valeur is not None:
        return str(valeur)
    return defaut

def suivre_tennis_direct():
    s = chr(47)
    base_api = "api." + "livetennisapi.com"
    url = "https:" + s + s + base_api + s + "api" + s + "public" + s + "v1" + s + "matches"
    
    headers = {'X-API-Key': str(LIVE_TENNIS_KEY).strip()}
    params = {'status': 'live'}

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

    for m in matchs[:15]:
        tournoi = extraire_texte(m.get('tournament'), 'Tournoi')
        p1 = extraire_texte(m.get('player1') or m.get('home_team'), 'Joueur 1')
        p2 = extraire_texte(m.get('player2') or m.get('away_team'), 'Joueur 2')
        
        score_raw = m.get('score')
        if isinstance(score_raw, dict):
            sets = score_raw.get('sets', '')
            pts = score_raw.get('points', '')
            info_score = f"{sets} ({pts})".strip() if (sets or pts) else "En cours"
        else:
            info_score = extraire_texte(score_raw, 'En cours')
            
        lignes.append(f"• [{tournoi}] {p1} vs {p2} -> {info_score}")

    envoyer_telegram("\n".join(lignes)[:4000])

if __name__ == '__main__':
    suivre_tennis_direct()
    
