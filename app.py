import os
import requests

API_KEY = os.environ.get("ODDS_API_KEY")
TG_TOKEN = os.environ.get("TG_TOKEN")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID")

SEUIL_ERREUR = 12.0  # Alerte si cote > +12% par rapport à Pinnacle
MISE_TOTALE = 100.0  # Mise de référence pour calculer les parts

BOOKMAKERS_CIBLES = [
    "winamax_fr", "betclic_fr", "unibet_fr", "parionssport_fr",
    "zebet_fr", "netbet_fr", "pmu_fr", "pinnacle", "onexbet"
]

def envoyer_telegram(message):
    if not TG_TOKEN or not TG_CHAT_ID:
        print("Identifiants Telegram manquants.")
        return
    domaine_tg = "api.telegram" + ".org"
    url = f"https://{domaine_tg}/bot{TG_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": TG_CHAT_ID, "text": message, "parse_mode": "Markdown"})

def scanner():
    domaine_odds = "api.the-odds-api" + ".com"
    url = f"https://{domaine_odds}/v4/sports/upcoming/odds/?apiKey={API_KEY}&regions=fr,eu&markets=h2h&oddsFormat=decimal"
    res = requests.get(url)
    if res.status_code != 200:
        print(f"Erreur API : {res.status_code}")
        return

    matchs = res.json()
    alertes_envoyees = 0

    for match in matchs:
        sport = match['sport_title']
        rencontre = f"{match['home_team']} vs {match['away_team']}"
        meilleures_cotes = {}
        cotes_pinnacle = {}
        toutes_les_cotes = []

        for book in match.get('bookmakers', []):
            b_key = book['key']
            b_title = book['title']
            if b_key not in BOOKMAKERS_CIBLES and not b_key.endswith('_fr'):
                continue

            for market in book.get('markets', []):
                if market['key'] == 'h2h':
                    for outcome in market['outcomes']:
                        issue = outcome['name']
                        cote = outcome['price']
                        toutes_les_cotes.append({"book_key": b_key, "book_title": b_title, "issue": issue, "cote": cote})
                        if b_key == "pinnacle":
                            cotes_pinnacle[issue] = cote
                        if issue not in meilleures_cotes or cote > meilleures_cotes[issue]['cote']:
                            meilleures_cotes[issue] = {'cote': cote, 'bookmaker': b_title}

        # 1. Vérification Surebet
        if len(meilleures_cotes) >= 2:
            somme_inv = sum(1 / info['cote'] for info in meilleures_cotes.values())
            if somme_inv < 1.0:
                profit_pct = ((1 / somme_inv) - 1) * 100
                gain_net = MISE_TOTALE * (profit_pct / 100)
                details = "\n".join(
                    f"• {iss} @ *{inf['cote']}* ({inf['bookmaker']}) ➔ Miser *{(MISE_TOTALE / inf['cote']) / somme_inv:.2f}€*"
                    for iss, inf in meilleures_cotes.items()
                )
                msg = (
                    f"💰 *SUREBET DÉTECTÉ (+{profit_pct:.2f}%)*\n"
                    f"🏆 {sport} | ⚽ *{rencontre}*\n"
                    f"💵 Gain estimé : *{gain_net:.2f}€*\n\n{details}"
                )
                envoyer_telegram(msg)
                alertes_envoyees += 1

        # 2. Vérification Erreur de cote vs Pinnacle
        if len(cotes_pinnacle) >= 2:
            marge_pin = sum(1 / c for c in cotes_pinnacle.values())
            for item in toutes_les_cotes:
                if item['book_key'] != "pinnacle" and item['issue'] in cotes_pinnacle:
                    cote_juste = cotes_pinnacle[item['issue']] * marge_pin
                    ecart_pct = ((item['cote'] / cote_juste) - 1) * 100
                    if ecart_pct >= SEUIL_ERREUR:
                        msg = (
                            f"🚨 *ERREUR DE COTE (+{ecart_pct:.1f}%)*\n"
                            f"🏆 {sport} | ⚽ *{rencontre}*\n"
                            f"🏦 *{item['book_title']}* : {item['issue']} @ *{item['cote']}* (Juste : {cote_juste:.2f})"
                        )
                        envoyer_telegram(msg)
                        alertes_envoyees += 1

    print(f"Scan terminé. {alertes_envoyees} alerte(s) envoyée(s).")

if __name__ == "__main__":
    scanner()
    
