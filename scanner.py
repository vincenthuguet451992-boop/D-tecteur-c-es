import os
import requests

# Récupération sécurisée des clés depuis GitHub
API_KEY = os.environ.get('API_KEY')
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')

SPORT = 'soccer_france_ligue_one' # Ou 'upcoming' pour tous les sports
REGIONS = 'eu' # Coûte 1 seul crédit par scan et inclut les sites FR
BOOKMAKERS_FR = 'betclic_fr,unibet_fr,pmu_fr,winamax_fr'
MARKETS = 'h2h'

def envoyer_telegram(message):
    url = f"https://telegram.org{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
    requests.post(url, json=payload)

def analyser_cotes():
        s = chr(47)
    domaine = "://the-odds-api.com"
    url = "https:" + s + s + domaine + s + "v4" + s + "sports" + s + SPORT + s + "odds" + s


    
    params = {
        'apiKey': API_KEY,
        'regions': REGIONS,
        'bookmakers': BOOKMAKERS_FR,
        'markets': MARKETS,
        'oddsFormat': 'decimal'
    }
    
    response = requests.get(url, params=params)
    if response.status_code != 200:
        print(f"Erreur API : {response.status_code}")
        return

    matchs = response.json()
    print(f"{len(matchs)} matchs analysés.")

    for match in matchs:
        nom_match = f"{match['home_team']} vs {match['away_team']}"
        cotes_par_issue = {}
        meilleures_cotes = {}

        for bookmaker in match['bookmakers']:
            nom_book = bookmaker['title']
            for market in bookmaker['markets']:
                if market['key'] == 'h2h':
                    for outcome in market['outcomes']:
                        issue = outcome['name']
                        prix = outcome['price']
                        cotes_par_issue.setdefault(issue, []).append((nom_book, prix))
                        
                        if issue not in meilleures_cotes or prix > meilleures_cotes[issue]['cote']:
                            meilleures_cotes[issue] = {'cote': prix, 'bookmaker': nom_book}

        # 1. Détection Erreur / Value Bet FR (> 12%)
        for issue, liste_cotes in cotes_par_issue.items():
            if len(liste_cotes) < 2:
                continue
            moyenne = sum(c[1] for c in liste_cotes) / len(liste_cotes)
            for book, cote in liste_cotes:
                ecart_pct = ((cote - moyenne) / moyenne) * 100
                if ecart_pct >= 12.0:
                    msg = (
                        f"🚨 <b>ERREUR DE COTE DÉTECTÉE</b>\n\n"
                        f"⚽ <b>Match :</b> {nom_match}\n"
                        f"🎯 <b>Pari :</b> {issue}\n"
                        f"🏦 <b>Site :</b> {book}\n"
                        f"📈 <b>Cote :</b> {cote} (Moyenne : {round(moyenne, 2)})\n"
                        f"💰 <b>Avantage :</b> +{round(ecart_pct, 1)}%"
                    )
                    envoyer_telegram(msg)

        # 2. Détection Sure Bet FR
        if len(meilleures_cotes) >= 2:
            somme_probabilites = sum(1 / data['cote'] for data in meilleures_cotes.values())
            if somme_probabilites < 1.0:
                profit_pct = ((1 / somme_probabilites) - 1) * 100
                repartition = []
                for k, v in meilleures_cotes.items():
                    mise = round((100 / v['cote']) / somme_probabilites, 2)
                    repartition.append(f"{k}: {v['cote']} ({v['bookmaker']} -> {mise}€)")
                
                msg = (
                    f"💎 <b>SURE BET (GAIN GARANTI)</b>\n\n"
                    f"⚽ <b>Match :</b> {nom_match}\n"
                    f"📊 <b>Répartition (100€) :</b>\n" + "\n".join(repartition) +
                    f"\n\n✅ <b>Profit net :</b> +{round(profit_pct, 2)}%"
                )
                envoyer_telegram(msg)

if __name__ == '__main__':
    analyser_cotes()
  
