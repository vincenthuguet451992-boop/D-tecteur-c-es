import os
import re
import json
import time
import requests
from playwright.sync_api import sync_playwright

try:
    from playwright_stealth import Stealth
    UTILISER_NOUVEAU_STEALTH = True
except ImportError:
    from playwright_stealth import stealth_sync
    UTILISER_NOUVEAU_STEALTH = False

TG_TOKEN = os.environ.get("TG_TOKEN")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID")

# --- Règle 1 : Grands championnats (Gros volumes) ---
SEUIL_VOLUME_GRAND = 10000     # >= 10 000 £
SEUIL_PCT_GRAND = 75.0         # >= 75 % sur une issue

# --- Règle 2 : Petites ligues (Volumes moyens mais concentration extrême) ---
SEUIL_VOLUME_PETIT = 1000      # >= 1 000 £
SEUIL_PCT_PETIT = 90.0         # >= 90 % sur une seule issue

COTE_MIN = 1.50                # Ignore toutes les cotes inférieures à 1.50
FICHIER_MEMOIRE = "histo_moneyway.json"

def envoyer_telegram(message):
    if not TG_TOKEN or not TG_CHAT_ID:
        print("ERREUR : TG_TOKEN ou TG_CHAT_ID vide dans les secrets GitHub !")
        return
    domaine = "api.telegram" + ".org"
    url = f"https://{domaine}/bot{TG_TOKEN}/sendMessage"
    r = requests.post(url, json={"chat_id": TG_CHAT_ID, "text": message, "parse_mode": "Markdown"})
    if r.status_code != 200:
        print(f"Erreur Telegram ({r.status_code}) : {r.text}")

def charger_memoire():
    if os.path.exists(FICHIER_MEMOIRE):
        try:
            with open(FICHIER_MEMOIRE, "r") as f:
                return json.load(f)
        except Exception:
            return []
    return []

def sauvegarder_memoire(liste):
    with open(FICHIER_MEMOIRE, "w") as f:
        json.dump(liste[-800:], f, indent=2)

def analyser_arbworld():
    domaine_site = "arbworld" + ".net"
    
    # Liste des 9 marchés (Avant-match + En Direct / Live)
    pages_a_scanner = [
        ("⚽ Football 1X2", f"https://{domaine_site}/fr/moneyway/football-1x2"),
        ("⚽ Football Over/Under 1.5", f"https://{domaine_site}/moneyway/football/over-under-1-5"),
        ("⚽ Football Over/Under 2.5", f"https://{domaine_site}/moneyway/football/over-under-2-5"),
        ("⚽ Football Over/Under 3.5", f"https://{domaine_site}/moneyway/football/over-under-3-5"),
        ("🔴 LIVE Football 1X2", f"https://{domaine_site}/moneyway/football/1x2-live"),
        ("🔴 LIVE Football Over/Under 2.5", f"https://{domaine_site}/moneyway/football/over-under-2-5-live"),
        ("🎾 Tennis Vainqueur", f"https://{domaine_site}/moneyway/tennis"),
        ("🔴 LIVE Tennis", f"https://{domaine_site}/moneyway/tennis/live"),
        ("🏀 Basket Vainqueur", f"https://{domaine_site}/moneyway/basketball")
    ]
    
    deja_alertes = charger_memoire()
    nouvelles_alertes = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
        page = context.new_page()
        
        if UTILISER_NOUVEAU_STEALTH:
            Stealth().apply_stealth_sync(page)
        else:
            stealth_sync(page)

        for nom_marche, url_cible in pages_a_scanner:
            print(f"Connexion à Arbworld ({nom_marche})...")
            try:
                page.goto(url_cible, wait_until="domcontentloaded", timeout=60000)
                time.sleep(4)
            except Exception as e:
                print(f"Erreur sur {nom_marche} : {e}")
                continue

            lignes = page.query_selector_all("table tr")
            print(f"Lignes lues ({nom_marche}) : {len(lignes)}")

            for ligne in lignes:
                colonnes = ligne.query_selector_all("td")
                if len(colonnes) < 4:
                    continue

                textes = [c.inner_text().strip().replace("\n", " ") for c in colonnes]
                match_nom = ""
                volume_max = 0
                pct_max = 0.0
                cote_cible = 0.0

                for col in textes:
                    if ("—" in col or " - " in col or " vs " in col.lower()) and len(col) > 6:
                        match_nom = col
                    if "€" in col or "£" in col:
                        montants = re.findall(r"[£€]\s*([\d\s,]+)|([\d\s,]+)\s*[£€]", col)
                        for m1, m2 in montants:
                            brut = m1 if m1 else m2
                            chiffres = re.sub(r"[^\d]", "", brut)
                            if chiffres and int(chiffres) > volume_max:
                                volume_max = int(chiffres)
                    if "%" in col:
                        m_pct = re.search(r"(\d+(?:[.,]\d+)?)\s*%", col)
                        if m_pct:
                            val_pct = float(m_pct.group(1).replace(",", "."))
                            if val_pct > pct_max:
                                pct_max = val_pct
                                m_cote = re.search(r"\b([1-9]\d*[.,]\d{1,2})\b", col)
                                if m_cote:
                                    cote_cible = float(m_cote.group(1).replace(",", "."))

                if cote_cible == 0.0:
                    cotes_ligne = []
                    for col in textes:
                        if "%" not in col and "€" not in col and "£" not in col and ":" not in col:
                            m_c = re.match(r"^([1-9]\d*[.,]\d{1,2})$", col.strip())
                            if m_c:
                                cotes_ligne.append(float(m_c.group(1).replace(",", ".")))
                    if cotes_ligne:
                        cote_cible = min(cotes_ligne)

                cle_memoire = f"{nom_marche}_{match_nom}"

                if match_nom and cote_cible >= COTE_MIN and cle_memoire not in deja_alertes:
                    type_alerte = None
                    if volume_max >= SEUIL_VOLUME_GRAND and pct_max >= SEUIL_PCT_GRAND:
                        type_alerte = "💸 *GROSSE MISE DÉTECTÉE (Grand Volume)*"
                    elif volume_max >= SEUIL_VOLUME_PETIT and pct_max >= SEUIL_PCT_PETIT:
                        type_alerte = "🔎 *ANOMALIE PETITE LIGUE (≥ 90% sur 1 issue)*"

                    if type_alerte:
                        msg = (
                            f"{type_alerte}\n"
                            f"📊 Marché : *{nom_marche}*\n"
                            f"🏟️ *{match_nom}*\n"
                            f"🎯 Cote repérée : *{cote_cible:.2f}* (≥ {COTE_MIN})\n"
                            f"💰 Volume échangé : *{volume_max:,} £*\n"
                            f"📈 Concentration : *{pct_max}%* sur une issue\n"
                            f"📋 Détails : {' | '.join(textes[:4])}"
                        )
                        envoyer_telegram(msg)
                        deja_alertes.append(cle_memoire)
                        nouvelles_alertes += 1

        browser.close()

    sauvegarder_memoire(deja_alertes)
    print(f"Analyse terminée. {nouvelles_alertes} nouvelle(s) alerte(s) envoyée(s).")

if __name__ == "__main__":
    analyser_arbworld()
    
