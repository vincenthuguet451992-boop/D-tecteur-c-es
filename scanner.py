import os
import requests

API_KEY = os.environ.get('API_KEY')
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')

SPORT = 'soccer_france_ligue_one'
REGIONS = 'eu'
MARKETS = 'h2h'

def envoyer_telegram(message):
    s = chr(47)
    base_tg = "api." + "telegram.org"
    url = "https:" + s + s + base_tg + s + "bot" + str(TELEGRAM_TOKEN) + s + "sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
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
    print(f"{len(matchs)} matchs analysés.")
    messages_alertes = []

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

        # 1. Erreurs / Value Bets (> 15% sur le marché EU)
        for issue, liste_cotes in cotes_par_issue.items():
            if len(liste_cotes) < 3:
                continue
            moyenne = sum(c[1] for c in liste_cotes) / len(liste_cotes)
            for book, cote in liste_cotes:
                ecart_pct = ((cote - moyenne) / moyenne) * 100
                if ecart_pct >= 15.0:
                    messages_alertes.append(
                        f"🚨 <b>VALUE ({round(ecart_pct, 1)}%)</b> : {nom_match}\n"
                        f"👉 {issue} @ <b>{cote}</b> sur {book} (Moy: {round(moyenne, 2)})"
                    )

        # 2. Sure Bets
        if len(meilleures_cotes) >= 2:
            somme_probabilites = sum(1 / data['cote'] for data in meilleures_cotes.values())
            if somme_probabilites < 1.0:
                profit_pct = ((1 / somme_probabilites) - 1) * 100
                repartition = []
                for k, v in meilleures_cotes.items():
                    mise = round((100 / v['cote']) / somme_probabilites, 2)
                    repartition.append(f"• {k}: {v['cote']} ({v['bookmaker']} -> {mise}€)")
                
                messages_alertes.append(
                    f"💎 <b>SURE BET (+{round(profit_pct, 2)}%)</b> : {nom_match}\n" + "\n".join(repartition)
                )

    print(f"{len(messages_alertes)} alerte(s) trouvée(s).")
    if messages_alertes:
        # Envoi groupé (limite à 4000 caractères pour Telegram)
        bloc = "\n\n".join(messages_alertes)[:4000]
        envoyer_telegram(bloc)

if __name__ == '__main__':
    analyser_cotes()
    
  
