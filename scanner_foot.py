import os
import json
import requests
from datetime import datetime, timezone

API_FOOTBALL_KEY = os.environ.get('API_FOOTBALL_KEY')
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')

# --- RÉGLAGES ROBOT FOOTBALL (API-SPORTS) ---
MISE_TOTALE = 50
SEUIL_ERREUR_PCT = 18.0
SEUIL_SUREBET_PCT = 1.2
SEUIL_CHUTE_PCT = 15.0
FICHIER_MEMOIRE = 'historique_foot.json'

def envoyer_telegram(message):
    s = chr(47)
    base_tg = "api." + "telegram.org"
    url = "https:" + s + s + base_tg + s + "bot" + str(TELEGRAM_TOKEN).strip() + s + "sendMessage"
    texte_propre = message.replace("<b>", "").replace("</b>", "")
    payload = {"chat_id": str(TELEGRAM_CHAT_ID).strip(), "text": texte_propre}
    try:
        r = requests.post(url, json=payload, timeout=15)
        print(f"Statut Telegram : {r.status_code}")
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

def analyser_football():
    s = chr(47)
    date_jour = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    base_api = "v3.football." + "api-sports.io"
    url = "https:" + s + s + base_api + s + "odds"
    
    headers = {
        'x-apisports-key': str(API_FOOTBALL_KEY).strip()
    }
    params = {
        'date': date_jour,
        'bet': '1'
    }

    response = requests.get(url, headers=headers, params=params, timeout=20)
    if response.status_code != 200:
        print(f"Erreur API-Football : {response.status_code}")
        return

    donnees = response.json().get('response', [])
    print(f"[Robot Foot] {len(donnees)} matchs du jour récupérés.")

    ancien_historique = charger_historique()
    nouvel_historique = {}
    messages_alertes = []

    for item in donnees:
        fixture = item.get('fixture', {})
        league = item.get('league', {})
        match_id = str(fixture.get('id'))
        nom_match = f"[{league.get('name', 'Foot')}] Match ID {match_id}"
        
        cotes_par_issue = {}
        meilleures_cotes = {}

        for bookmaker in item.get('bookmakers', []):
            nom_book = bookmaker.get('name')
            for bet in bookmaker.get('bets', []):
                if bet.get('id') == 1:
                    for val in bet.get('values', []):
                        issue = str(val.get('value'))
                        try:
                            prix = float(val.get('odd'))
                        except ValueError:
                            continue
                        
                        cotes_par_issue.setdefault(issue, []).append((nom_book, prix))
                        if issue not in meilleures_cotes or prix > meilleures_cotes[issue]['cote']:
                            meilleures_cotes[issue] = {'cote': prix, 'bookmaker': nom_book}

        # 1. Erreurs de cotes & Chutes de cotes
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
                            f"📉 [FOOT] CHUTE (-{round(chute_pct, 1)}%) : {nom_match}\n"
                            f"👉 Issue {issue} : de {round(ancienne_moyenne, 2)} à {round(moyenne_actuelle, 2)}"
                        )

            for book, cote in liste_cotes:
                ecart_pct = ((cote - moyenne_actuelle) / moyenne_actuelle) * 100
                if ecart_pct >= SEUIL_ERREUR_PCT:
                    messages_alertes.append(
                        f"🚨 [FOOT] ERREUR (+{round(ecart_pct, 1)}%) : {nom_match}\n"
                        f"👉 Issue {issue} @ {cote} sur {book} (Moy: {round(moyenne_actuelle, 2)})"
                    )

        # 2. Sure Bets (1N2 complet = 3 issues)
        if len(meilleures_cotes) == 3:
            somme_probabilites = sum(1 / d['cote'] for d in meilleures_cotes.values())
            if somme_probabilites < 1.0:
                profit_pct = ((1 / somme_probabilites) - 1) * 100
                if profit_pct >= SEUIL_SUREBET_PCT:
                    gain_net = round(MISE_TOTALE * (profit_pct / 100), 2)
                    repartition = [
                        f"• {k}: {v['cote']} ({v['bookmaker']} -> {round((MISE_TOTALE / v['cote']) / somme_probabilites, 2)}€)"
                        for k, v in meilleures_cotes.items()
                    ]
                    messages_alertes.append(
                        f"💎 [FOOT] SURE BET (+{round(profit_pct, 2)}% | +{gain_net}€)\n"
                        f"{nom_match}\n" + "\n".join(repartition)
                    )

    sauvegarder_historique(nouvel_historique)
    print(f"[Robot Foot] {len(messages_alertes)} alerte(s) trouvée(s).")
    if messages_alertes:
        envoyer_telegram("\n\n".join(messages_alertes)[:4000])

if __name__ == '__main__':
    analyser_football()
  
