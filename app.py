import os
import json
import requests

API_KEY = os.environ.get("ODDS_API_KEY")
TG_TOKEN = os.environ.get("TG_TOKEN")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID")

SEUIL_ERREUR = 12.0   # Alerte si cote > +12% vs Pinnacle
SEUIL_CHUTE = 10.0    # Alerte si une cote chute de >= 10% entre deux scans
MISE_TOTALE = 100.0   # Mise de référence pour les surebets
FICHIER_HISTO = "historique.json"

BOOKMAKERS_CIBLES = [
    "winamax_fr", "betclic_fr", "unibet_fr", "parionssport_fr",
    "zebet_fr", "netbet_fr", "pmu_fr", "pinnacle", "onexbet", "betfair_ex_eu"
]

def envoyer_telegram(message):
    if not TG_TOKEN or not TG_CHAT_ID:
        return
    domaine_tg = "api.telegram" + ".org"
    url = f"https://{domaine_tg}/bot{TG_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": TG_CHAT_ID, "text": message, "parse_mode": "Markdown"})

def charger_historique():
    if os.path.exists(FICHIER_HISTO):
        try:
            with open(FICHIER_HISTO, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def sauvegarder_historique(data):
    with open(FICHIER_HISTO, "w") as f:
        json.dump(data, f, indent=2)

def scanner():
    domaine_odds = "api.the-odds-api" + ".com"
    url = f"https://{domaine_odds}/v4/sports/upcoming/odds/?apiKey={API_KEY}&regions=fr,eu&markets=h2h&oddsFormat=decimal"
    
    res = requests.get(url)
    if res.status_code != 200:
        print(f"Erreur API : {res.status_code}")
        return

    matchs = res.json()
    ancien_histo = charger_historique()
    nouvel_histo = {}
    alertes = 0

    for match in matchs:
        match_id = match['id']
        sport = match['sport_title']
        rencontre = f"{match['home_team']} vs {match['away_team']}"
        
        meilleures_cotes = {}
        meilleures_cotes_fr = {}
        cotes_pinnacle = {}
        toutes_les_cotes = []
        nouvel_histo[match_id] = {}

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

                        if b_key.endswith('_fr'):
                            if issue not in meilleures_cotes_fr or cote > meilleures_cotes_fr[issue]['cote']:
                                meilleures_cotes_fr[issue] = {'cote': cote, 'bookmaker': b_title}

                        # Sauvegarde pour suivi des variations (priorité Pinnacle / Betfair / 1xBet)
                        cle_suivi = f"{b_key}_{issue}"
                        nouvel_histo[match_id][cle_suivi] = cote

                        # Vérification CHUTE DE COTE (Dropping Odds)
                        if match_id in ancien_histo and cle_suivi in ancien_histo[match_id]:
                            ancienne_cote = ancien_histo[match_id][cle_suivi]
                            if ancienne_cote > cote:
                                baisse_pct = ((ancienne_cote - cote) / ancienne_cote) * 100
                                if baisse_pct >= SEUIL_CHUTE and b_key in ["pinnacle", "betfair_ex_eu", "onexbet"]:
                                    info_fr = ""
                                    if issue in meilleures_cotes_fr:
                                        fr = meilleures_cotes_fr[issue]
                                        info_fr = f"\n🇫🇷 Dispo en France : *{fr['cote']}* chez *{fr['bookmaker']}*"
                                    
                                    msg_chute = (
                                        f"📉 *CHUTE DE COTE (-{baisse_pct:.1f}%)*\n"
                                        f"🏆 {sport} | ⚽ *{rencontre}*\n"
                                        f"🏦 *{b_title}* ({issue}) : {ancienne_cote} ➔ *{cote}*{info_fr}"
                                    )
                                    envoyer_telegram(msg_chute)
                                    alertes += 1

        # 1. Vérification SUREBET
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
                alertes += 1

        # 2. Vérification ERREUR DE COTE vs Pinnacle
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
                        alertes += 1

    sauvegarder_historique(nouvel_histo)
    print(f"Scan terminé. {alertes} alerte(s) envoyée(s). Historique mis à jour.")

if __name__ == "__main__":
    scanner()
    
    
