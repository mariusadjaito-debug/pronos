"""Vérification rapide et automatique des pronostics de NIPER PRO après les matchs (python niper_verif.py, lancé toutes les 30 minutes par verif.yml).
Pour chaque match suivi qui vient de se terminer, lit sur ESPN (flux public gratuit) le score final et les statistiques réelles
(tirs, tirs cadrés, fautes, corners), et les écrit dans niper_resultats.json. L'application s'en sert pour afficher « réussi » ou « perdu »
sous chaque pronostic (buts ET statistiques) et le score dans l'onglet Analyses. Aucun calcul de NIPER PRO n'est touché."""
import difflib
import json
import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone

import predict as P

JOURNAL, PREDICTIONS, RESULTATS = "niper_journal.json", "predictions.json", "niper_resultats.json"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={day}"
ESPN_SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/summary?event={id}"
SLUGS = {"Ligue 1": "fra.1", "Premier League": "eng.1", "La Liga": "esp.1", "Serie A": "ita.1", "Bundesliga": "ger.1", "Championship": "eng.2",
         "Eredivisie": "ned.1", "Primeira Liga": "por.1", "Belgique": "bel.1", "Turquie": "tur.1", "Grèce": "gre.1", "Écosse": "sco.1",
         "Ligue 2": "fra.2", "Serie B": "ita.2", "La Liga 2": "esp.2", "Bundesliga 2": "ger.2", "League One": "eng.3", "League Two": "eng.4",
         "Écosse Championship": "sco.2", "Écosse League One": "sco.3", "Écosse League Two": "sco.4", "Conference": "eng.5"}
STATS = {"s": ("totalShots", "shots"), "c": ("shotsOnTarget", "shotsOnGoal"), "f": ("foulsCommitted", "fouls"), "r": ("wonCorners", "cornerKicks", "corners")}
STOP = {"fc", "cf", "afc", "sc", "ac", "as", "ss", "us", "ssc", "rc", "sv", "fk", "club", "de", "the", "fsv", "vfl", "vfb", "tsg", "1"}
ALIAS = {"man united": "manchester united", "man city": "manchester city", "nott m forest": "nottingham forest", "spurs": "tottenham hotspur",
         "wolves": "wolverhampton wanderers", "sheffield weds": "sheffield wednesday", "sheffield utd": "sheffield united", "west brom": "west bromwich albion",
         "qpr": "queens park rangers", "preston": "preston north end", "preston ne": "preston north end", "stoke": "stoke city", "hull": "hull city",
         "ath madrid": "atletico madrid", "ath bilbao": "athletic club", "betis": "real betis", "sociedad": "real sociedad", "vallecano": "rayo vallecano",
         "espanol": "espanyol", "m gladbach": "monchengladbach", "ein frankfurt": "eintracht frankfurt", "paris sg": "paris saint germain",
         "st etienne": "saint etienne", "inter": "internazionale", "verona": "hellas verona", "milan": "ac milan", "leeds": "leeds united",
         "newcastle": "newcastle united", "norwich": "norwich city", "coventry": "coventry city", "cardiff": "cardiff city", "swansea": "swansea city",
         "bristol city": "bristol city", "luton": "luton town", "derby": "derby county", "portsmouth": "portsmouth", "oxford": "oxford united"}


def lire(chemin, defaut):
    try:
        return json.load(open(chemin, encoding="utf-8")) if os.path.exists(chemin) else defaut
    except Exception:
        return defaut


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = " ".join(s.split())
    s = ALIAS.get(s, s)
    return " ".join(t for t in s.split() if t not in STOP)


def sim(a, b):
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return 0.0
    ta, tb = set(na.split()), set(nb.split())
    contenu = 0.9 if (ta <= tb or tb <= ta) else 0.0
    return max(difflib.SequenceMatcher(None, na, nb).ratio(), contenu)


def quand(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00") if len(str(s)) > 17 else str(s).replace("Z", ":00+00:00"))


def nombre(v):
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def trouver(events, h, a, kick):
    """L'évènement ESPN qui correspond au match (les deux noms d'équipe se ressemblent et l'heure est proche)."""
    meilleur = None
    for ev in events:
        try:
            comp = ev["competitions"][0]["competitors"]
            dom = next(c for c in comp if c.get("homeAway") == "home")
            ext = next(c for c in comp if c.get("homeAway") == "away")
            if abs((quand(ev["date"]) - kick).total_seconds()) > 8 * 3600:
                continue
            sh, sa = sim(h, dom["team"]["displayName"]), sim(a, ext["team"]["displayName"])
        except Exception:
            continue
        if sh >= .5 and sa >= .5 and (meilleur is None or sh + sa > meilleur[0]):
            meilleur = (sh + sa, ev, dom, ext)
    return meilleur


def statistiques(slug, ev_id):
    """Totaux des deux équipes : tirs, tirs cadrés, fautes, corners (None si ESPN ne les donne pas)."""
    d = json.loads(P.fetch(ESPN_SUMMARY.format(slug=slug, id=ev_id)))
    out = {k: None for k in STATS}
    for eq in d["boxscore"]["teams"]:
        vals = {str(s.get("name")): nombre(s.get("displayValue", s.get("value"))) for s in eq.get("statistics", [])}
        for k, noms in STATS.items():
            v = next((vals[n] for n in noms if vals.get(n) is not None), None)
            if v is not None:
                out[k] = (out[k] or 0) + v
    return nettoyer(out)


def nettoyer(st):
    """ESPN met des zéros quand il n'a pas de statistiques (petits championnats) : un zéro impossible n'est pas une vraie valeur."""
    st = dict(st)
    if st.get("s") is not None and st["s"] < 8:
        return {k: None for k in STATS}
    for k, mini in (("f", 10), ("r", 2)):
        if st.get(k) is not None and st[k] < mini:
            st[k] = None
    return st


def a_verifier(now):
    """Tous les matchs connus (avec ou sans pronostic NIPER PRO) dont le coup d'envoi date de plus de 105 minutes (et de moins de 4 jours)."""
    vus, res = {}, []
    for e in lire(JOURNAL, []):
        vus[e["k"]] = {"k": e["k"], "d": e["d"], "l": e.get("l"), "h": e["h"], "a": e["a"]}
    pred = lire(PREDICTIONS, {})
    for m in (pred.get("matches", []) if isinstance(pred, dict) else []):
        k = f"{str(m['d'])[:10]}|{m['h']}|{m['a']}"
        vus.setdefault(k, {"k": k, "d": m["d"], "l": m.get("l"), "h": m["h"], "a": m["a"]})
    for e in vus.values():
        try:
            age = now - quand(e["d"])
        except Exception:
            continue
        if timedelta(minutes=105) <= age <= timedelta(days=4):
            res.append(e)
    return res


def run(now=None):
    now = now or datetime.now(timezone.utc)
    R = lire(RESULTATS, {}).get("r", {})
    for v in R.values():
        v.update(nettoyer({k: v.get(k) for k in STATS}))
    jours, diag = {}, {"ok": 0, "stats": 0, "absent": 0, "erreur": 0}
    for e in a_verifier(now):
        deja = R.get(e["k"])
        if deja and (all(deja.get(k) is not None for k in STATS) or (now - quand(e["d"])) > timedelta(hours=30)):
            continue
        slug = SLUGS.get(e.get("l"))
        if slug is None:
            continue
        kick = quand(e["d"])
        for off in (0, -1, 1):
            jours.setdefault((slug, (kick + timedelta(days=off)).strftime("%Y%m%d")), []).append(e)
    cache = {}
    for (slug, jour), liste in jours.items():
        try:
            cache[(slug, jour)] = json.loads(P.fetch(ESPN.format(slug=slug, day=jour))).get("events", [])
        except Exception:
            diag["erreur"] += 1
    traites = set()
    for (slug, jour), liste in jours.items():
        evs = cache.get((slug, jour), [])
        for e in liste:
            if e["k"] in traites:
                continue
            t = trouver(evs, e["h"], e["a"], quand(e["d"]))
            if t is None:
                continue
            _, ev, dom, ext = t
            etat = (ev.get("status") or {}).get("type") or {}
            if not (etat.get("completed") or etat.get("state") == "post"):
                continue
            g = [nombre(dom.get("score")), nombre(ext.get("score"))]
            if g[0] is None or g[1] is None:
                continue
            try:
                st = statistiques(slug, ev["id"])
            except Exception:
                st = {k: None for k in STATS}
                diag["erreur"] += 1
            R[e["k"]] = {"g": [int(g[0]), int(g[1])], **st, "src": "espn", "t": now.strftime("%Y-%m-%dT%H:%M:%SZ")}
            traites.add(e["k"])
            diag["ok"] += 1
            diag["stats"] += 1 if all(v is not None for v in st.values()) else 0
    diag["absent"] = len({e["k"] for liste in jours.values() for e in liste if e["k"] not in R})
    R = {k: v for k, v in R.items() if (now - quand(k.split("|")[0] + "T00:00:00+00:00")).days <= 10}
    ecrit = {"t": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "diag": diag, "r": R}
    open(RESULTATS, "w", encoding="utf-8").write(json.dumps(ecrit, ensure_ascii=False, separators=(",", ":")))
    print("vérification :", diag, "|", len(R), "résultats")
    return diag


if __name__ == "__main__":
    run()
