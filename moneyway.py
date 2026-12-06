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

# --- Réglages de vos alertes ---
SEUIL_EUROS = 10000      # Alerte si au moins 10 000 € sont misés sur le match
SEUIL_POURCENTAGE = 75.0 # Alerte si au moins 75 % de l'argent est sur une seule issue
COTE_MIN = 1.50          # Ignore les cotes inférieures à 1.50 (gros favoris)
FICHIER_MEMOIRE = "histo_moneyway.json"

def envoyer_telegram(message):
    if not TG_TOKEN or not TG_CHAT_ID:
        return
    domaine = "api.telegram" + ".org"
    url = f"https://{domaine}/bot{TG_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": TG_CHAT_ID, "text": message, "parse_mode": "Markdown"})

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
        json.dump(liste[-200:], f, indent=2)

def analyser_arbworld():
    domaine_site = "arbworld" + ".net"
    url_cible = f"https://{domaine_site}/fr/moneyway/football-1x2"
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

        print("Connexion à Arbworld...")
        try:
            page.goto(url_cible, wait_until="domcontentloaded", timeout=60000)
            time.sleep(6)
        except Exception as e:
            print(f"Erreur de chargement : {e}")
            browser.close()
            return

        lignes = page.query_selector_all("table tr")
        print(f"Nombre de lignes lues : {len(lignes)}")

        for ligne in lignes:
            colonnes = ligne.query_selector_all("td")
            if len(colonnes) < 6:
                continue

            textes = [c.inner_text().strip().replace("\n", " ") for c in colonnes]
            match_nom = ""
            volume_max = 0
            pct_max = 0.0
            cote_cible = 0.0

            for col in textes:
                if (" - " in col or " vs " in col.lower()) and len(col) > 6:
                    match_nom = col
                if "€" in col or "£" in col:
                    chiffres = re.sub(r"[^\d]", "", col)
                    if chiffres and int(chiffres) > volume_max:
                        volume_max = int(chiffres)
                if "%" in col:
                    # On récupère le pourcentage et l'éventuelle cote affichée dans la même cellule
                    m_pct = re.search(r"(\d+(?:[.,]\d+)?)\s*%", col)
                    if m_pct:
                        val_pct = float(m_pct.group(1).replace(",", "."))
                        if val_pct > pct_max:
                            pct_max = val_pct
                            # Recherche d'une cote décimale (ex: 1.85 ou 2.10) dans la même cellule
                            m_cote = re.search(r"\b([1-9]\d*[.,]\d{2})\b", col)
                            if m_cote:
                                cote_cible = float(m_cote.group(1).replace(",", "."))

            # Si la cote n'était pas dans la même cellule que le %, on prend la cote minimale trouvée sur la ligne
            if cote_cible == 0.0:
                cotes_ligne = []
                for col in textes:
                    if "%" not in col and "€" not in col and ":" not in col:
                        m_c = re.match(r"^([1-9]\d*[.,]\d{2})$", col.strip())
                        if m_c:
                            cotes_ligne.append(float(m_c.group(1).replace(",", ".")))
                if cotes_ligne:
                    cote_cible = min(cotes_ligne)

            # Vérification de tous les critères : Volume >= 10 000€, % >= 75%, et Cote >= 1.50
            if match_nom and volume_max >= SEUIL_EUROS and pct_max >= SEUIL_POURCENTAGE and cote_cible >= COTE_MIN:
                if match_nom not in deja_alertes:
                    msg = (
                        f"💸 *GROSSE MISE DÉTECTÉE (Moneyway)*\n"
                        f"⚽ *{match_nom}*\n"
                        f"🎯 Cote repérée : *{cote_cible:.2f}* (≥ {COTE_MIN})\n"
                        f"💰 Volume échangé : *{volume_max:,} €*\n"
                        f"📊 Concentration : *{pct_max}%* sur une issue\n"
                        f"📋 Détails : {' | '.join(textes[:6])}"
                    )
                    envoyer_telegram(msg)
                    deja_alertes.append(match_nom)
                    nouvelles_alertes += 1

        browser.close()

    sauvegarder_memoire(deja_alertes)
    print(f"Analyse terminée. {nouvelles_alertes} nouvelle(s) alerte(s) envoyée(s).")

if __name__ == "__main__":
    analyser_arbworld()
    
