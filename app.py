import streamlit as st
import requests
import pandas as pd

st.set_page_config(page_title="Scanner Surebets & Erreurs de Cotes", layout="wide")
st.title("⚡ Scanner Surebets & Erreurs de Cotes (FR + Pinnacle + 1xBet)")

# --- Barre latérale : Configuration ---
st.sidebar.header("⚙️ Configuration")
api_key = st.sidebar.text_input("Clé API (The Odds API)", type="password")
seuil_erreur = st.sidebar.slider("Seuil d'alerte Erreur de cote vs Pinnacle (%)", 5, 30, 12)
capital = st.sidebar.number_input("Mise totale pour calcul Surebet (€)", min_value=10, value=100)

BOOKMAKERS_CIBLES = [
    # Bookmakers Français (région fr)
    "winamax_fr", "betclic_fr", "unibet_fr", "parionssport_fr", "zebet_fr", "netbet_fr", "pmu_fr",
    # Références internationales (région eu)
    "pinnacle", "onexbet"
]

def obtenir_sports_actifs(key):
    url = f"https://the-odds-api.com{key}"
    res = requests.get(url)
    if res.status_code == 200:
        return [s['key'] for s in res.json() if not s['has_outrights']]
    return []

def analyser_marches(api_key, seuil_val, mise_totale):
    surebets = []
    erreurs_cotes = []
    
    # L'endpoint 'upcoming' scanne automatiquement les prochains matchs de TOUS les sports
    url = (
        f"https://the-odds-api.com"
        f"?apiKey={api_key}&regions=fr,eu&markets=h2h&oddsFormat=decimal"
    )
    
    response = requests.get(url)
    if response.status_code != 200:
        st.error(f"Erreur API ({response.status_code}) : Vérifiez votre clé API.")
        return [], []

    matchs = response.json()
    st.sidebar.info(f"Requettes restantes : {response.headers.get('x-requests-remaining', 'N/A')}")

    for match in matchs:
        sport = match['sport_title']
        rencontre = f"{match['home_team']} vs {match['away_team']}"
        heure = match['commence_time']
        
        meilleures_cotes = {}
        cotes_pinnacle = {}
        toutes_les_cotes = []

        # 1. Extraction et filtrage des bookmakers demandés
        for book in match.get('bookmakers', []):
            b_key = book['key']
            b_title = book['title']
            
            # On filtre sur les books FR, Pinnacle et 1xBet (ou on garde tout si liste non exhaustive)
            if b_key not in BOOKMAKERS_CIBLES and not b_key.endswith('_fr'):
                continue

            for market in book.get('markets', []):
                if market['key'] == 'h2h':
                    for outcome in market['outcomes']:
                        issue = outcome['name']
                        cote = outcome['price']
                        
                        toutes_les_cotes.append({
                            "book_key": b_key,
                            "book_title": b_title,
                            "issue": issue,
                            "cote": cote
                        })

                        if b_key == "pinnacle":
                            cotes_pinnacle[issue] = cote

                        if issue not in meilleures_cotes or cote > meilleures_cotes[issue]['cote']:
                            meilleures_cotes[issue] = {'cote': cote, 'bookmaker': b_title}

        # 2. Détection des SUREBETS
        if len(meilleures_cotes) >= 2:
            somme_inv = sum(1 / info['cote'] for info in meilleures_cotes.values())
            if somme_inv < 1.0:
                profit_pct = ((1 / somme_inv) - 1) * 100
                details_paris = []
                for issue, info in meilleures_cotes.items():
                    mise_issue = (mise_totale / info['cote']) / somme_inv
                    details_paris.append(f"{issue} @ {info['cote']} ({info['bookmaker']}) -> Miser {mise_issue:.2f}€")
                
                surebets.append({
                    "Sport": sport,
                    "Match": rencontre,
                    "Profit (%)": round(profit_pct, 2),
                    "Gain Net (€)": round(mise_totale * (profit_pct / 100), 2),
                    "Détails des mises": " | ".join(details_paris)
                })

        # 3. Détection des ERREURS DE COTE (Comparaison vs Pinnacle sans marge)
        if len(cotes_pinnacle) >= 2:
            marge_pinnacle = sum(1 / c for c in cotes_pinnacle.values())
            for item in toutes_les_cotes:
                if item['book_key'] != "pinnacle" and item['issue'] in cotes_pinnacle:
                    # Calcul de la cote réelle estimée (No-Vig Pinnacle)
                    cote_pin = cotes_pinnacle[item['issue']]
                    cote_juste = cote_pin * marge_pinnacle
                    
                    ecart_pct = ((item['cote'] / cote_juste) - 1) * 100
                    if ecart_pct >= seuil_val:
                        erreurs_cotes.append({
                            "Sport": sport,
                            "Match": rencontre,
                            "Bookmaker": item['book_title'],
                            "Issue": item['issue'],
                            "Cote Détectée": item['cote'],
                            "Cote Juste (Pinnacle)": round(cote_juste, 2),
                            "Avantage / Erreur (%)": round(ecart_pct, 2)
                        })

    return surebets, erreurs_cotes

# --- Interface Principale ---
if st.button("🔍 Lancer le scan sur tous les sports", type="primary"):
    if not api_key:
        st.warning("Veuillez entrer votre clé API dans le menu de gauche.")
    else:
        with st.spinner("Analyse des cotes FR, Pinnacle et 1xBet en cours..."):
            liste_surebets, liste_erreurs = analyser_marches(api_key, seuil_erreur, capital)

        col1, col2 = st.tabs(["💰 Surebets Détectés", "🚨 Erreurs de Cotes (Value Bets)"])

        with col1:
            if liste_surebets:
                st.success(f"{len(liste_surebets)} surebet(s) trouvé(s) !")
                st.dataframe(pd.DataFrame(liste_surebets), use_container_width=True)
            else:
                st.info("Aucun surebet détecté à cet instant entre ces bookmakers.")

        with col2:
            if liste_erreurs:
                st.warning(f"{len(liste_erreurs)} anomalie(s) de cote détectée(s) !")
                st.dataframe(pd.DataFrame(liste_erreurs).sort_values(by="Avantage / Erreur (%)", ascending=False), use_container_width=True)
            else:
                st.info("Aucune erreur de cote supérieure au seuil choisi.")
              
