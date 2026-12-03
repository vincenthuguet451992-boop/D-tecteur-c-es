import os
import json
import requests

# Tu peux utiliser la même clé API_KEY ou une 2ème clé API_KEY_2 (si créée avec un autre mail)
API_KEY = os.environ.get('API_KEY')
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')

# --- RÉGLAGES DU ROBOT N°2 ---
SPORT = 'basketball_nba'    # Exemple : NBA (ou 'soccer_epl' pour la Premier League)
REGIONS = 'eu'
MARKETS = 'h2h'

MISE_TOTALE = 50
SEUIL_ERREUR_PCT = 25.0
SEUIL_SUREBET_PCT = 1.5
SEUIL_CHUTE_PCT = 15.0
SITES_A_IGNORER = ['Betfair', 'Betfair Exchange']
FICHIER_MEMOIRE = 'historique2.json' # Mémoire séparée du Robot n°1

def envoyer_telegram(message):
    s = chr(47)
    base_tg = "api." + "telegram.org"
    url = "https:" + s + s + base_tg + s + "bot" + str(TELEGRAM_TOKEN).strip() + s + "sendMessage"
    texte_propre = message.replace("<b>", "").replace("</b>", "")
    payload = {"chat_id": str(TELEGRAM_CHAT_ID).strip(), "text": texte_propre}
    try:
        requests.post(url, json=payload, timeout=15)
    except Exception as e:
        print(f"Erreur Telegram : {e}")

def charger_historique():
    if os.path.exists(FICHIER_MEMOIRE):
        try:
            with open(FICHIER_MEMOIRE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def sauvegarder_historique(donnees):
    with open(FICHIER_MEMOIRE, 'w', encoding='utf-8') as f:
        json.dump(donnees, f, indent=2)

def analyser_cotes():
    s = chr(47)
    base_odds = "api." + "the-odds-api.com"
    url = "https:" + s + s + base_odds + s + "v4" + s + "sports" + s + SPORT + s + "odds" + s
    params = {'apiKey': API_KEY, 'regions': REGIONS, 'markets': MARKETS, 'oddsFormat': 'decimal'}
    
    response = requests.get(url, params=params, timeout=15)
    if response.status_code != 200:
        print(f"Erreur API : {response.status_code}")
        return

    matchs = response.json()
    print(f"[Robot 2] {len(matchs)} matchs analysés.")
    ancien_historique = charger_historique()
    nouvel_historique = {}
    messages_alertes = []

    for match in matchs:
        match_id = match['id']
        sport_nom = match.get('sport_title', 'Sport')
        nom_match = f"[{sport_nom}] {match['home_team']} vs {match['away_team']}"
        cotes_par_issue = {}
        meilleures_cotes = {}

        for bookmaker in match['bookmakers']:
            nom_book = bookmaker['title']
            if nom_book in SITES_A_IGNORER:
                continue
            for market in bookmaker['markets']:
                if market['key'] == 'h2h':
                    for outcome in market['outcomes']:
                        issue = outcome['name']
                        prix = outcome['price']
                        cotes_par_issue.setdefault(issue, []).append((nom_book, prix))
                        if issue not in meilleures_cotes or prix > meilleures_cotes[issue]['cote']:
                            meilleures_cotes[issue] = {'cote': prix, 'bookmaker': nom_book}

        for issue, liste_cotes in cotes_par_issue.items():
            if len(liste_cotes) < 3:
                continue
            moyenne_actuelle = sum(c[1] for c in liste_cotes) / len(liste_cotes)
            cle_memoire = f"{match_id}_{issue}"
            nouvel_historique[cle_memoire] = round(moyenne_actuelle, 3)

            if cle_memoire in ancien_historique:
                ancienne_moyenne = ancien_historique[cle_memoire]
                if ancienne_moyenne > 0:
                    chute_pct = ((ancienne_moyenne - moyenne_actuelle) / ancienne_moyenne) * 100
                    if chute_pct >= SEUIL_CHUTE_PCT:
                        messages_alertes.append(
                            f"📉 [ROBOT 2] CHUTE (-{round(chute_pct, 1)}%) : {nom_match}\n"
                            f"👉 {issue} : de {round(ancienne_moyenne, 2)} à {round(moyenne_actuelle, 2)}"
                        )

            for book, cote in liste_cotes:
                ecart_pct = ((cote - moyenne_actuelle) / moyenne_actuelle) * 100
                if ecart_pct >= SEUIL_ERREUR_PCT:
                    messages_alertes.append(
                        f"🚨 [ROBOT 2] ERREUR (+{round(ecart_pct, 1)}%) : {nom_match}\n"
                        f"👉 {issue} @ {cote} sur {book} (Moy: {round(moyenne_actuelle, 2)})"
                    )

        if len(meilleures_cotes) >= 2:
            somme_probabilites = sum(1 / d['cote'] for d in meilleures_cotes.values())
            if somme_probabilites < 1.0:
                profit_pct = ((1 / somme_probabilites) - 1) * 100
                if profit_pct >= SEUIL_SUREBET_PCT:
                    gain_net = round(MISE_TOTALE * (profit_pct / 100), 2)
                    repartition = [f"• {k}: {v['cote']} ({v['bookmaker']} -> {round((MISE_TOTALE / v['cote']) / somme_probabilites, 2)}€)" for k, v in meilleures_cotes.items()]
                    messages_alertes.append(
                        f"💎 [ROBOT 2] SURE BET (+{round(profit_pct, 2)}% | +{gain_net}€)\n{nom_match}\n" + "\n".join(repartition)
                    )

    sauvegarder_historique(nouvel_historique)
    if messages_alertes:
        envoyer_telegram("\n\n".join(messages_alertes)[:4000])

if __name__ == '__main__':
    analyser_cotes()
  
