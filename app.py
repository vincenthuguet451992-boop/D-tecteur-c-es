import os
import json
import requests
from datetime import datetime
from zoneinfo import ZoneInfo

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

def formater_heure_paris(iso_str):
    try:
        dt_utc = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        dt_paris = dt_utc.astimezone(ZoneInfo("Europe/Paris"))
        return dt_paris.strftime("%d/%m à %H:%M")
    except Exception:
        return iso_str

def envoyer_telegram(message):
    if not TG_TOKEN or not TG_CHAT_ID:
        print("ERREUR : TG_TOKEN ou TG_CHAT_ID vide dans les secrets GitHub !")
        return
    domaine_tg = "api.telegram" + ".org"
    url = f"https://{domaine_tg}/bot{TG_TOKEN}/sendMessage"
    r = requests.post(url, json={"chat_id": TG_CHAT_ID, "text": message, "parse_mode": "Markdown"})
    if r.status_code != 200:
        print(f"Erreur Telegram ({r.status_code}) : {r.text}")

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
    url = f"https://{domaine_odds}/v4/sports/upcoming/odds/?apiKey={API_KEY}&regions=fr,eu&markets=h2h,totals&oddsFormat=decimal"
    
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
        horaire = formater_heure_paris(match.get('commence_time', ''))
        nouvel_histo[match_id] = {}

        marches_groupes = {}

        for book in match.get('bookmakers', []):
            b_key = book['key']
            b_title = book['title']
            if b_key not in BOOKMAKERS_CIBLES and not b_key.endswith('_fr'):
                continue

            for market in book.get('markets', []):
                m_key = market['key']
                if m_key not in ['h2h', 'totals']:
                    continue

                for outcome in market['outcomes']:
                    point = outcome.get('point', '')
                    groupe_id = f"{m_key}_{point}" if point != '' else m_key
                    nom_marche = f"Over/Under {point}" if m_key == 'totals' else "1N2 / Vainqueur"
                    issue = f"{outcome['name']} {point}".strip()
                    cote = outcome['price']

                    if groupe_id not in marches_groupes:
                        marches_groupes[groupe_id] = {
                            "nom": nom_marche,
                            "meilleures": {},
                            "meilleures_fr": {},
                            "pinnacle": {},
                            "toutes": []
                        }

                    g = marches_groupes[groupe_id]
                    g["toutes"].append({"book_key": b_key, "book_title": b_title, "issue": issue, "cote": cote})

                    if b_key == "pinnacle":
                        g["pinnacle"][issue] = cote

                    if issue not in g["meilleures"] or cote > g["meilleures"][issue]['cote']:
                        g["meilleures"][issue] = {'cote': cote, 'bookmaker': b_title}

                    if b_key.endswith('_fr'):
                        if issue not in g["meilleures_fr"] or cote > g["meilleures_fr"][issue]['cote']:
                            g["meilleures_fr"][issue] = {'cote': cote, 'bookmaker': b_title}

                    # Sauvegarde pour suivi des chutes de cotes
                    cle_suivi = f"{b_key}_{groupe_id}_{issue}"
                    nouvel_histo[match_id][cle_suivi] = cote

                    if match_id in ancien_histo and cle_suivi in ancien_histo[match_id]:
                        ancienne_cote = ancien_histo[match_id][cle_suivi]
                        if ancienne_cote > cote:
                            baisse_pct = ((ancienne_cote - cote) / ancienne_cote) * 100
                            if baisse_pct >= SEUIL_CHUTE and b_key in ["pinnacle", "betfair_ex_eu", "onexbet"]:
                                info_fr = ""
                                if issue in g["meilleures_fr"]:
                                    fr = g["meilleures_fr"][issue]
                                    info_fr = f"\n🇫🇷 Dispo en France : *{fr['cote']}* chez *{fr['bookmaker']}*"
                                
                                msg_chute = (
                                    f"📉 *CHUTE DE COTE (-{baisse_pct:.1f}%)*\n"
                                    f"🏆 {sport} | 🕒 {horaire}\n"
                                    f"⚽ *{rencontre}*\n"
                                    f"📊 Marché : {nom_marche}\n"
                                    f"🏦 *{b_title}* ({issue}) : {ancienne_cote} ➔ *{cote}*{info_fr}"
                                )
                                envoyer_telegram(msg_chute)
                                alertes += 1

        # Analyse des Surebets et Erreurs de cote pour chaque marché du match
        for groupe_id, g in marches_groupes.items():
            # 1. SUREBET
            if len(g["meilleures"]) >= 2:
                somme_inv = sum(1 / info['cote'] for info in g["meilleures"].values())
                if somme_inv < 1.0:
                    profit_pct = ((1 / somme_inv) - 1) * 100
                    gain_net = MISE_TOTALE * (profit_pct / 100)
                    details = "\n".join(
                        f"• {iss} @ *{inf['cote']}* ({inf['bookmaker']}) ➔ Miser *{(MISE_TOTALE / inf['cote']) / somme_inv:.2f}€*"
                        for iss, inf in g["meilleures"].items()
                    )
                    msg = (
                        f"💰 *SUREBET DÉTECTÉ (+{profit_pct:.2f}%)*\n"
                        f"🏆 {sport} | 🕒 {horaire}\n"
                        f"⚽ *{rencontre}*\n"
                        f"📊 Marché : {g['nom']}\n"
                        f"💵 Gain estimé : *{gain_net:.2f}€*\n\n{details}"
                    )
                    envoyer_telegram(msg)
                    alertes += 1

            # 2. ERREUR DE COTE vs Pinnacle
            if len(g["pinnacle"]) >= 2:
                marge_pin = sum(1 / c for c in g["pinnacle"].values())
                for item in g["toutes"]:
                    if item['book_key'] != "pinnacle" and item['issue'] in g["pinnacle"]:
                        cote_juste = g["pinnacle"][item['issue']] * marge_pin
                        ecart_pct = ((item['cote'] / cote_juste) - 1) * 100
                        if ecart_pct >= SEUIL_ERREUR:
                            msg = (
                                f"🚨 *ERREUR DE COTE (+{ecart_pct:.1f}%)*\n"
                                f"🏆 {sport} | 🕒 {horaire}\n"
                                f"⚽ *{rencontre}*\n"
                                f"📊 Marché : {g['nom']}\n"
                                f"🏦 *{item['book_title']}* : {item['issue']} @ *{item['cote']}* (Juste : {cote_juste:.2f})"
                            )
                            envoyer_telegram(msg)
                            alertes += 1

    sauvegarder_historique(nouvel_histo)
    print(f"Scan terminé. {alertes} alerte(s) envoyée(s). Historique mis à jour.")

if __name__ == "__main__":
    scanner()
    
