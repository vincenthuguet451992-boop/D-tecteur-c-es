import os
import requests

API_KEY = os.environ.get('API_KEY')
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')

# --- TES RÉGLAGES PERSONNALISÉS ---
SPORT = 'upcoming'        # Tous les sports (Foot, Tennis, NBA, Hockey, Rugby...)
REGIONS = 'eu'            # Marché européen
MARKETS = 'h2h'           # Vainqueur du match (1N2 ou 1-2)

MISE_TOTALE = 50          # Ton budget en euros pour le calcul des Sure Bets
SEUIL_ERREUR_PCT = 30.0   # Alerte si cote +30% au-dessus de la moyenne
SEUIL_SUREBET_PCT = 1.5   # Alerte si profit garanti >= 1.5%
SITES_A_IGNORER = ['Betfair', 'Betfair Exchange']

def envoyer_telegram(message):
    s = chr(47)
    base_tg = "api." + "telegram.org"
    url = "https:" + s + s + base_tg + s + "bot" + str(TELEGRAM_TOKEN).strip() + s + "sendMessage"
    texte_propre = message.replace("<b>", "").replace("</b>", "")
    payload = {"chat_id": str(TELEGRAM_CHAT_ID).strip(), "text": texte_propre}
    try:
        r = requests.post(url, json=payload, timeout=15)
        print(f"Statut envoi Telegram : {r.status_code}")
    except Exception as e:
        print(f"Erreur réseau Telegram : {e}")

def analyser_cotes():
    s = chr(47)
    base_odds = "api." + "the-odds-api.com"
    url = "https:" + s + s + base_odds + s + "v4" + s + "sports" + s + SPORT + s + "odds" + s
    params = {
        'apiKey': API_KEY,
        'regions': REGIONS,
        'markets': MARKETS,
        'oddsFormat': 'decimal'
    }
    
    response = requests.get(url, params=params, timeout=15)
    if response.status_code != 200:
        print(f"Erreur API : {response.status_code}")
        return

    matchs = response.json()
    print(f"{len(matchs)} matchs analysés tous sports confondus.")
    messages_alertes = []

    for match in matchs:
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

        # 1. Détection des grosses erreurs de cotes (>= +30%)
        for issue, liste_cotes in cotes_par_issue.items():
            if len(liste_cotes) < 4:
                continue
            moyenne = sum(c[1] for c in liste_cotes) / len(liste_cotes)
            for book, cote in liste_cotes:
                ecart_pct = ((cote - moyenne) / moyenne) * 100
                if ecart_pct >= SEUIL_ERREUR_PCT:
                    messages_alertes.append(
                        f"🚨 GROSSE ERREUR (+{round(ecart_pct, 1)}%) : {nom_match}\n"
                        f"👉 {issue} @ {cote} sur {book} (Moyenne: {round(moyenne, 2)})"
                    )

        # 2. Détection des Sure Bets rentables (>= +1.5%)
        if len(meilleures_cotes) >= 2:
            somme_probabilites = sum(1 / data['cote'] for data in meilleures_cotes.values())
            if somme_probabilites < 1.0:
                profit_pct = ((1 / somme_probabilites) - 1) * 100
                if profit_pct >= SEUIL_SUREBET_PCT:
                    gain_net = round(MISE_TOTALE * (profit_pct / 100), 2)
                    repartition = []
                    for k, v in meilleures_cotes.items():
                        mise = round((MISE_TOTALE / v['cote']) / somme_probabilites, 2)
                        repartition.append(f"• {k}: {v['cote']} ({v['bookmaker']} -> miser {mise}€)")
                    
                    messages_alertes.append(
                        f"💎 SURE BET (+{round(profit_pct, 2)}% | +{gain_net}€ sur {MISE_TOTALE}€)\n"
                        f"{nom_match}\n" + "\n".join(repartition)
                    )

    print(f"{len(messages_alertes)} alerte(s) majeure(s) trouvée(s).")
    if messages_alertes:
        bloc = "\n\n".join(messages_alertes)[:4000]
        envoyer_telegram(bloc)

if __name__ == '__main__':
    analyser_cotes()
    
  
