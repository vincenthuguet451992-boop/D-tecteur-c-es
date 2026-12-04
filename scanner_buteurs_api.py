import os
import requests
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

API_FOOTBALL_KEY = os.environ.get('API_FOOTBALL_KEY')
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')

# --- RÉGLAGES DÉTECTEUR BUTEURS (API-FOOTBALL) ---
SEUIL_ERREUR_BUTEUR_PCT = 25.0   # Alerte si cote buteur +25% au-dessus de la moyenne
PAGES_A_SCANNER = 3              # Scanne les 30 premiers matchs du jour (4 crédits au total)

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

def analyser_buteurs_api():
    s = chr(47)
    date_jour = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    base_api = "v3.football." + "api-sports.io"
    headers = {'x-apisports-key': str(API_FOOTBALL_KEY).strip()}

    # 1. Récupérer le nom des équipes des matchs du jour (1 crédit)
    noms_matchs = {}
    url_fix = "https:" + s + s + base_api + s + "fixtures"
    r_fix = requests.get(url_fix, headers=headers, params={'date': date_jour}, timeout=20)
    if r_fix.status_code == 200:
        for f in r_fix.json().get('response', []):
            fid = str(f.get('fixture', {}).get('id'))
            home = f.get('teams', {}).get('home', {}).get('name', 'Domicile')
            away = f.get('teams', {}).get('away', {}).get('name', 'Extérieur')
            ligue = f.get('league', {}).get('name', 'Foot')
            noms_matchs[fid] = f"[{ligue}] {home} vs {away}"

    # 2. Récupérer les cotes (dont Anytime Goal Scorer)
    url_odds = "https:" + s + s + base_api + s + "odds"
    tous_les_matchs = []
    for page in range(1, PAGES_A_SCANNER + 1):
        r = requests.get(url_odds, headers=headers, params={'date': date_jour, 'page': page}, timeout=20)
        if r.status_code != 200:
            print(f"Erreur API-Football (page {page}) : {r.status_code}")
            break
        tous_les_matchs.extend(r.json().get('response', []))

    print(f"[Buteurs API] {len(tous_les_matchs)} matchs scannés.")
    messages_alertes = []

    for item in tous_les_matchs:
        fid = str(item.get('fixture', {}).get('id'))
        nom_match = noms_matchs.get(fid, f"Match #{fid}")
        cotes_par_joueur = {}

        for bookmaker in item.get('bookmakers', []):
            nom_book = bookmaker.get('name')
            for bet in bookmaker.get('bets', []):
                nom_pari = str(bet.get('name', '')).lower()
                # Cible uniquement "Anytime Goal Scorer" (buteur à tout moment)
                if 'anytime goal' in nom_pari:
                    for val in bet.get('values', []):
                        joueur = str(val.get('value', '')).strip()
                        if not joueur or joueur.lower() in ['yes', 'no', 'no goalscorer']:
                            continue
                        try:
                            prix = float(val.get('odd'))
                        except ValueError:
                            continue
                        cotes_par_joueur.setdefault(joueur, []).append((nom_book, prix))

        # Comparaison des cotes pour chaque joueur
        for joueur, liste_cotes in cotes_par_joueur.items():
            if len(liste_cotes) < 3:
                continue
            moyenne = sum(c[1] for c in liste_cotes) / len(liste_cotes)
            for book, cote in liste_cotes:
                ecart_pct = ((cote - moyenne) / moyenne) * 100
                if ecart_pct >= SEUIL_ERREUR_BUTEUR_PCT:
                    messages_alertes.append(
                        f"⚽ ERREUR BUTEUR (+{round(ecart_pct, 1)}%) : {nom_match}\n"
                        f"👉 {joueur} @ {cote} sur {book} (Moyenne: {round(moyenne, 2)})"
                    )

    print(f"[Buteurs API] {len(messages_alertes)} erreur(s) buteur trouvée(s).")
    if messages_alertes:
        heure_fr = datetime.now(ZoneInfo('Europe/Paris')).strftime('%Hh%M')
        entete = f"🎯 ALERTES BUTEURS ({heure_fr})\n\n"
        envoyer_telegram((entete + "\n\n".join(messages_alertes))[:4000])

if __name__ == '__main__':
    analyser_buteurs_api()
  
