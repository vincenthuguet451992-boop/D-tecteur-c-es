import os
import json
import requests
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

API_KEY = os.environ.get('API_KEY')
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')

# --- TES RÉGLAGES PERSONNALISÉS ---
SPORT = 'upcoming'          # Tous les sports (y compris Chine / Asie)
REGIONS = 'eu'
MARKETS = 'h2h'

# Sélection stricte : Bookmakers FR + 1xBet + Pinnacle
BOOKMAKERS_CIBLES = 'betclic_fr,unibet_fr,pmu_fr,winamax_fr,onexbet,pinnacle'

MISE_TOTALE = 50            # Budget en euros pour les Sure Bets
SEUIL_ERREUR_PCT = 15.0     # Alerte 1 : Cote +15% au-dessus de la moyenne
SEUIL_SUREBET_PCT = 1.0     # Alerte 2 : Profit garanti >= 1.0%
SEUIL_CHUTE_PCT = 12.0      # Alerte 3 : Chute de cote >= 12% depuis le dernier scan
FICHIER_MEMOIRE = 'historique.json'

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
    maintenant_utc = datetime.now(timezone.utc)
    heure_detection = maintenant_utc.astimezone(ZoneInfo('Europe/Paris')).strftime('%Hh%M')
    
    base_odds = "api." + "the-odds-api.com"
    url = "https:" + s + s + base_odds + s + "v4" + s + "sports" + s + SPORT + s + "odds" + s
    params = {
        'apiKey': API_KEY,
        'regions': REGIONS,
        'bookmakers': BOOKMAKERS_CIBLES,
        'markets': MARKETS,
        'oddsFormat': 'decimal'
    }
    
    response = requests.get(url, params=params, timeout=15)
    if response.status_code != 200:
        print(f"Erreur API : {response.status_code}")
        return

    matchs = response.json()
    ancien_historique = charger_historique()
    nouvel_historique = {}
    messages_alertes = []
    matchs_a_venir = 0

    for match in matchs:
        date_str = match.get('commence_time', '')
        if not date_str:
            continue

        # --- FILTRE ANTI-MATCH TERMINÉ OU EN COURS ---
        debut_match_utc = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
        if (debut_match_utc - maintenant_utc).total_seconds() < 300:
            continue # Ignore si match fini, en cours ou coup d'envoi dans moins de 5 min

        matchs_a_venir += 1
        heure_match_fr = debut_match_utc.astimezone(ZoneInfo('Europe/Paris')).strftime('%d/%m à %Hh%M')
        match_id = match['id']
        sport_nom = match.get('sport_title', 'Sport')
        nom_match = f"[{sport_nom}] {match['home_team']} vs {match['away_team']} (Match le {heure_match_fr})"
        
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

        # 1. Erreurs de cotes (>= +15%) & Chutes (>= 12%)
        for issue, liste_cotes in cotes_par_issue.items():
            if len(liste_cotes) < 2:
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
                            f"📉 CHUTE (-{round(chute_pct, 1)}%) [Détecté à {heure_detection}] : {nom_match}\n"
                            f"👉 {issue} : de {round(ancienne_moyenne, 2)} à {round(moyenne_actuelle, 2)}"
                        )

            for book, cote in liste_cotes:
                ecart_pct = ((cote - moyenne_actuelle) / moyenne_actuelle) * 100
                if ecart_pct >= SEUIL_ERREUR_PCT:
                    messages_alertes.append(
                        f"🚨 ERREUR / VALUE (+{round(ecart_pct, 1)}%) [Détecté à {heure_detection}] : {nom_match}\n"
                        f"👉 {issue} @ {cote} sur {book} (Moyenne: {round(moyenne_actuelle, 2)})"
                    )

        # 2. Sure Bets (>= +1.0%)
        if len(meilleures_cotes) >= 2:
            somme_probabilites = sum(1 / d['cote'] for d in meilleures_cotes.values())
            if somme_probabilites < 1.0:
                profit_pct = ((1 / somme_probabilites) - 1) * 100
                if profit_pct >= SEUIL_SUREBET_PCT:
                    gain_net = round(MISE_TOTALE * (profit_pct / 100), 2)
                    repartition = []
                    for k, v in meilleures_cotes.items():
                        mise = round((MISE_TOTALE / v['cote']) / somme_probabilites, 2)
                        repartition.append(f"• {k}: {v['cote']} ({v['bookmaker']} -> miser {mise}€)")
                    
                    messages_alertes.append(
                        f"💎 SURE BET (+{round(profit_pct, 2)}% | +{gain_net}€ sur {MISE_TOTALE}€) [Détecté à {heure_detection}]\n"
                        f"{nom_match}\n" + "\n".join(repartition)
                    )

    sauvegarder_historique(nouvel_historique)

    print(f"{matchs_a_venir} match(s) à venir analysé(s). {len(messages_alertes)} alerte(s) trouvée(s).")
    if messages_alertes:
        bloc = "\n\n".join(messages_alertes)[:4000]
        envoyer_telegram(bloc)

if __name__ == '__main__':
    analyser_cotes()
    
