"""Calcul complet : clubs (predict4) + sélections nationales (intl) + NIPER PRO v2 (niper_core) + suivi réel de NIPER PRO (niper_suivi)
+ calendrier complété par ESPN pour les championnats qui dépendent du fichier football-data.co.uk (mis à jour seulement le mardi et le vendredi après-midi). Lancé par update.yml."""
import json
import os
from datetime import datetime, timedelta, timezone

import predict as P
import predict4  # noqa: F401  (règle le calcul des clubs)
import intl
import niper_core
import niper_suivi
import niper_verif as NV

HIST = []
NB_ESPN = [0]
_build = P.build
_fixtures_csv = P.fixtures_csv


def espn_calendrier(csv_fx, now):
    """Matchs des 4 prochains jours annoncés par ESPN et absents du fichier football-data.co.uk (2. Bundesliga, Ligue 2, Liga 2, Belgique, Turquie...)."""
    add, erreurs = [], 0
    for league, div in P.EXTRA.items():
        slug = NV.SLUGS.get(league)
        if not slug:
            continue
        mine = [m for m in csv_fx if m["key"] == div.lower()]
        for off in range(0, 4):
            try:
                events = json.loads(P.fetch(NV.ESPN.format(slug=slug, day=(now + timedelta(days=off)).strftime("%Y%m%d")))).get("events", [])
            except Exception:
                erreurs += 1
                continue
            for ev in events:
                try:
                    if (ev["status"]["type"]).get("state") != "pre":
                        continue
                    comp = ev["competitions"][0]["competitors"]
                    dom = next(c for c in comp if c.get("homeAway") == "home")["team"]["displayName"]
                    ext = next(c for c in comp if c.get("homeAway") == "away")["team"]["displayName"]
                    dt = NV.quand(ev["date"])
                except Exception:
                    continue
                if any(abs((NV.quand(m["d"]) - dt).total_seconds()) < 36 * 3600 and NV.sim(m["h"], dom) >= .6 and NV.sim(m["a"], ext) >= .6 for m in mine):
                    continue
                if any(x["key"] == div.lower() and x["h"] == dom and x["a"] == ext for x in add):
                    continue
                add.append({"key": div.lower(), "d": dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "h": dom, "a": ext, "hs": dom, "as": ext, "espn": 1})
    NB_ESPN[0] = len(add)
    print(f"calendrier ESPN : {len(add)} matchs ajoutés ({erreurs} erreurs)")
    return add


def _fixtures_plus(url):
    res = _fixtures_csv(url)
    if url == P.FX_URL:
        try:
            res = res + espn_calendrier(res, datetime.now(timezone.utc))
        except Exception as e:  # sans ESPN, le calendrier reste celui de football-data.co.uk
            print("calendrier ESPN : erreur", e)
    return res


def _build_et_garde(league, hist, fx, out, now):
    HIST.append(hist)
    if any(m.get("espn") for m in fx):  # mêmes noms d'équipes que dans l'historique, donc que dans le fichier de football-data.co.uk
        known = {P.norm(t): t for _, r in hist for t in (r["HomeTeam"], r["AwayTeam"])}
        for m in fx:
            if m.get("espn"):
                h, a = P.match_team(m["h"], known), P.match_team(m["a"], known)
                if h and a:
                    m["h"] = m["hs"] = h
                    m["a"] = m["as"] = a
    return _build(league, hist, fx, out, now)


P.fixtures_csv = _fixtures_plus
P.build = _build_et_garde
_prev = P.add_crests


def _avec_selections(out):
    now = datetime.now(timezone.utc)
    try:
        diag = intl.add(out, now)
    except Exception as e:  # une panne des sélections ne doit jamais bloquer les clubs
        diag = f"sélections : erreur {e}"
    try:
        if os.path.exists("niper_model.json"):
            modele = json.load(open("niper_model.json", encoding="utf-8"))
            diag += f" ; NIPER PRO v2 ({modele.get('date', '?')}) : {niper_core.annotate(out, modele)} matchs"
        else:
            diag += " ; NIPER PRO v2 : modèle absent (lance l'entraînement)"
    except Exception as e:  # sans modèle, l'application garde son calcul actuel
        diag += f" ; NIPER PRO v2 : erreur {e}"
    try:
        nouveaux, total = niper_suivi.mettre_a_jour(out, HIST, now)
        diag += f" ; suivi : {nouveaux} résultats ajoutés, {total} pronostics au journal"
    except Exception as e:
        diag += f" ; suivi : erreur {e}"
    diag += f" ; calendrier ESPN : {NB_ESPN[0]} matchs ajoutés"
    print(diag)
    out.sort(key=lambda m: m["d"])
    crests = _prev(out)
    crests["__intl"] = diag
    return crests


P.add_crests = _avec_selections

if __name__ == "__main__":
    P.main()
