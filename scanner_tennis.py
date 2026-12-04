import os
import json
import requests

API_KEY = os.environ.get('API_KEY')
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')

# --- RÉGLAGES ROBOT SPÉCIAL TENNIS ---
MISE_TOTALE = 50            # Budget en euros pour la répartition des Sure Bets
SEUIL_SUREBET_PCT = 0.8     # Sure Bet tennis dès +0.8% de gain garanti
SEUIL_ERREUR_PCT = 15.0     # Erreur de cote (+15% au-dessus de la moyenne)
SEUIL_CHUTE_PCT = 12.0      # Chute de cote (-12% en 1h)
SITES_A_IGNORER = ['Betfair', 'Betfair Exchange', 'Matchbook']
FICHIER_MEMOIRE = 'historique_tennis.json'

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

def analyser_tennis():
    s = chr(47)
    base_odds = "api." + "the-odds-api.com"
    
    # 1. Lister tous les tournois de tennis actifs (coûte 0 crédit API)
    url_sports = "https:" + s + s + base_odds + s + "v4" + s + "sports" + s
    resp_sports = requests.get(url_sports, params={'apiKey': API_KEY}, timeout=15)
    if resp_sports.status_code != 200:
        print(f"Erreur API sports : {resp_sports.status_code}")
        return

    tournois_tennis = [sp['key'] for sp in resp_sports.json() if 'tennis' in sp['key']]
    print(f"[Robot Tennis] {len(tournois_tennis)} tournoi(s) actif(s) détecté(s).")

    ancien_historique = charger_historique()
    nouvel_historique = {}
    messages_alertes = []

    # 2. Analyser chaque tournoi de tennis actif
    for tournoi in tournois_tennis:
        url = "https:" + s + s + base_odds + s + "v4" + s + "sports" + s + tournoi + s + "odds" + s
        params = {'apiKey': API_KEY, 'regions': 'eu', 'markets': 'h2h', 'oddsFormat': 'decimal'}
        r = requests.get(url, params=params, timeout=15)
        if r.status_code != 200:
            continue

        for match in r.json():
            match_id = match['id']
            tournoi_nom = match.get('sport_title', 'Tennis')
            nom_match = f"[{tournoi_nom}] {match['home_team']} vs {match['away_team']}"
            cotes_par_joueur = {}
            meilleures_cotes = {}

            for bookmaker in match['bookmakers']:
                nom_book = bookmaker['title']
                if nom_book in SITES_A_IGNORER:
                    continue
                for market in bookmaker['markets']:
                    if market['key'] == 'h2h':
                        for outcome in market['outcomes']:
                            joueur = outcome['name']
                            prix = outcome['price']
                            cotes_par_joueur.setdefault(joueur, []).append((nom_book, prix))
                            if joueur not in meilleures_cotes or prix > meilleures_cotes[joueur]['cote']:
                                meilleures_cotes[joueur] = {'cote': prix, 'bookmaker': nom_book}

            # Erreurs & Chutes de cotes Tennis
            for joueur, liste_cotes in cotes_par_joueur.items():
                if len(liste_cotes) < 3:
                    continue
                moyenne_actuelle = sum(c[1] for c in liste_cotes) / len(liste_cotes)
                cle_memoire = f"{match_id}_{joueur}"
                nouvel_historique[cle_memoire] = round(moyenne_actuelle, 3)

                if cle_memoire in ancien_historique:
                    ancienne_moy = ancien_historique[cle_memoire]
                    if ancienne_moy > 0:
                        chute_pct = ((ancienne_moy - moyenne_actuelle) / ancienne_moy) * 100
                        if chute_pct >= SEUIL_CHUTE_PCT:
                            messages_alertes.append(
                                f"📉 [TENNIS] CHUTE (-{round(chute_pct, 1)}%) : {nom_match}\n"
                                f"👉 {joueur} : de {round(ancienne_moy, 2)} à {round(moyenne_actuelle, 2)}"
                            )

                for book, cote in liste_cotes:
                    ecart_pct = ((cote - moyenne_actuelle) / moyenne_actuelle) * 100
                    if ecart_pct >= SEUIL_ERREUR_PCT:
                        messages_alertes.append(
                            f"🚨 [TENNIS] ERREUR (+{round(ecart_pct, 1)}%) : {nom_match}\n"
                            f"👉 {joueur} @ {cote} sur {book} (Moy: {round(moyenne_actuelle, 2)})"
                        )

            # Sure Bets Tennis (2 joueurs)
            if len(meilleures_cotes) == 2:
                somme_prob = sum(1 / d['cote'] for d in meilleures_cotes.values())
                if somme_prob < 1.0:
                    profit_pct = ((1 / somme_prob) - 1) * 100
                    if profit_pct >= SEUIL_SUREBET_PCT:
                        gain_net = round(MISE_TOTALE * (profit_pct / 100), 2)
                        repartition = [
                            f"• {k}: {v['cote']} ({v['bookmaker']} -> miser {round((MISE_TOTALE / v['cote']) / somme_prob, 2)}€)"
                            for k, v in meilleures_cotes.items()
                        ]
                        messages_alertes.append(
                            f"🎾 SURE BET TENNIS (+{round(profit_pct, 2)}% | +{gain_net}€ sur {MISE_TOTALE}€)\n"
                            f"{nom_match}\n" + "\n".join(repartition)
                        )

    sauvegarder_historique(nouvel_historique)
    print(f"[Robot Tennis] {len(messages_alertes)} alerte(s) trouvée(s).")
    if messages_alertes:
        envoyer_telegram("\n\n".join(messages_alertes)[:4000])

if __name__ == '__main__':
    analyser_tennis()
  
