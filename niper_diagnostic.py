"""Rapport n°12 (python niper_diagnostic.py) : diagnostic de NIPER PRO.
A) Les résultats réels enregistrés par le serveur : réussite jour par jour, par type de pronostic (buts, tirs, tirs cadrés, fautes, corners),
   grands championnats contre autres, par championnat, principal contre audacieux, avec une note « écart normal ou anormal ».
B) Contrôle de la vérification : ESPN et football-data comptent-ils pareil les tirs, tirs cadrés, fautes et corners ? Combien de ✔ / ✘ changeraient ?
Lit niper_journal.json et niper_resultats.json. N'écrit que rapport12.txt."""
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone

import predict as P
import niper_suivi as S

GRANDS = {"Ligue 1", "Premier League", "La Liga", "Serie A", "Bundesliga", "Championship", "Eredivisie", "Primeira Liga"}
STAT = re.compile(r"^(Tirs totaux|Tirs cadrés|Fautes|Corn\.) :")
COL = {"Tirs totaux": ("s", "HS", "AS"), "Tirs cadrés": ("c", "HST", "AST"), "Fautes": ("f", "HF", "AF"), "Corn.": ("r", "HC", "AC")}
CACHE = {}


def lire(chemin, defaut):
    try:
        return json.load(open(chemin, encoding="utf-8")) if os.path.exists(chemin) else defaut
    except Exception:
        return defaut


def genre(lab):
    m = STAT.match(lab)
    return m.group(1) if m else "Buts"


def ligne(nom, items):
    n = len(items)
    if n == 0:
        return f"   {nom:<30}: aucun"
    obs, exp = sum(i["ok"] for i in items) / n, sum(i["q"] for i in items) / n
    sd = math.sqrt(sum(i["q"] * (1 - i["q"]) for i in items)) / n
    z = (obs - exp) / sd if sd > 0 else 0
    etat = "échantillon petit" if n < 15 else "écart normal" if abs(z) < 2 else ("TROP BAS" if z < 0 else "trop haut")
    return f"   {nom:<30}: {n:>4} pronostics | réel {100 * obs:3.0f} % | annoncé {100 * exp:3.0f} % | écart {100 * (obs - exp):+3.0f} pts | {etat}"


def division(l):
    if l in P.LEAGUES:
        return P.LEAGUES[l][0]
    return getattr(P, "EXTRA", {}).get(l)


def ligne_csv(l, h, a, kick):
    """La ligne de résultat de football-data.co.uk pour ce match (None si absente)."""
    div = division(l)
    if div is None:
        return None
    if div not in CACHE:
        try:
            hist = P.load_history(div)
        except Exception:
            hist = []
        known = {P.norm(t): t for _, r in hist for t in (r["HomeTeam"], r["AwayTeam"])}
        idx = {}
        for d, r in hist:
            idx.setdefault((r["HomeTeam"], r["AwayTeam"]), []).append((d, r))
        CACHE[div] = (known, idx)
    known, idx = CACHE[div]
    hh, aa = P.match_team(h, known), P.match_team(a, known)
    for d, r in idx.get((hh, aa), []):
        if abs((d.date() - kick.date()).days) <= 2 and P.num(r.get("FTHG")) is not None:
            return r
    return None


def rapport():
    now = datetime.now(timezone.utc)
    J = [e for e in S.lire(S.JOURNAL, []) if e.get("r")]
    RES = lire("niper_resultats.json", {}).get("r", {})
    items = []
    for e in J:
        for cle, lab in (("p", e.get("p")), ("u", e.get("u"))):
            res = e["r"].get(cle)
            if lab and res is not None:
                items.append({"q": lab[1], "ok": 1 if res else 0, "cle": cle, "lab": lab[0], "l": e.get("l") or "?", "jour": S.coup_denvoi(e).strftime("%Y-%m-%d"),
                              "etoile": bool(e.get("s")) and cle == "p", "e": e, "genre": genre(lab[0]), "grand": (e.get("l") in GRANDS)})
    L = ["RAPPORT n°12 : DIAGNOSTIC DE NIPER PRO", now.strftime("%d/%m/%Y %H:%M UTC"), "",
         f"Pronostics vérifiés dans le journal : {len(items)} (principal + audacieux), sur {len(J)} matchs. « écart normal » = dans la marge du hasard."]
    if len(items) < 10:
        L.append("Pas assez de résultats pour un diagnostic.")
    else:
        L += ["", "A1) Vue d'ensemble :", ligne("Principal", [i for i in items if i["cle"] == "p"]), ligne("Audacieux", [i for i in items if i["cle"] == "u"]),
              ligne("⭐ (principal étoilé)", [i for i in items if i["etoile"]])]
        jours = sorted({i["jour"] for i in items})[-8:]
        L += ["", "A2) Jour par jour (date du match) :"]
        for j in jours:
            L.append(ligne(f"{j} principal", [i for i in items if i["jour"] == j and i["cle"] == "p"]))
            L.append(ligne(f"{j} audacieux", [i for i in items if i["jour"] == j and i["cle"] == "u"]))
        L += ["", "A3) Par type de pronostic (principal + audacieux) :"]
        for g in ("Buts", "Tirs totaux", "Tirs cadrés", "Fautes", "Corn."):
            L.append(ligne(g, [i for i in items if i["genre"] == g]))
        L += ["", "A4) Grands championnats (les 8 de la clé) contre autres championnats :"]
        for nom, flt in (("Grands championnats", True), ("Autres championnats", False)):
            L.append(ligne(nom, [i for i in items if i["grand"] == flt]))
            for g in ("Buts", "Tirs totaux", "Tirs cadrés", "Fautes", "Corn."):
                sel = [i for i in items if i["grand"] == flt and i["genre"] == g]
                if sel:
                    L.append(ligne("   " + g, sel))
        L += ["", "A5) Par championnat (au moins 8 pronostics) :"]
        for l in sorted({i["l"] for i in items}):
            sel = [i for i in items if i["l"] == l]
            if len(sel) >= 8:
                L.append(ligne(l, sel))
        recents = sorted({i["jour"] for i in items})[-2:]
        L += ["", f"A6) Les deux derniers jours ({', '.join(recents)}) : pronostics perdus (valeur réelle ESPN / football-data) :"]
        for i in [i for i in items if i["jour"] in recents and not i["ok"]][:30]:
            e = i["e"]
            m = STAT.match(i["lab"])
            x = RES.get(e["k"])
            detail = ""
            if m and x:
                k, hc, ac = COL[m.group(1)]
                row = ligne_csv(e.get("l"), e["h"], e["a"], S.coup_denvoi(e))
                csv = (P.num(row.get(hc)) or 0) + (P.num(row.get(ac)) or 0) if row and P.num(row.get(hc)) is not None and P.num(row.get(ac)) is not None else None
                detail = f" | ESPN {x.get(k)} | football-data {csv if csv is not None else '-'}"
            elif x:
                detail = f" | score {x['g'][0]}-{x['g'][1]}"
            L.append(f"   {i['jour']} {e.get('l')}: {e['h']}-{e['a']} | {i['lab']} ({100 * i['q']:.0f} %){detail}")
    # B : ESPN contre football-data
    cal = {c["k"]: c for c in lire("niper_calendrier.json", [])}
    for e in S.lire(S.JOURNAL, []):
        cal.setdefault(e["k"], e)
    diffs = {k: [] for k in "scfr"}
    gros = []
    flips = [0, 0]
    for k, x in RES.items():
        c = cal.get(k)
        if not c or any(x.get(s) is None for s in "scfr"):
            continue
        row = ligne_csv(c.get("l"), c["h"], c["a"], S.coup_denvoi(c))
        if row is None:
            continue
        for g, (s, hc, ac) in COL.items():
            a_, b_ = P.num(row.get(hc)), P.num(row.get(ac))
            if a_ is None or b_ is None:
                continue
            d = x[s] - (a_ + b_)
            diffs[s].append((d, x[s], a_ + b_))
            if abs(d) >= 5:
                gros.append((abs(d), f"{k} | {g} : ESPN {x[s]:.0f} contre football-data {a_ + b_:.0f}"))
    L += ["", "B1) ESPN contre football-data, mêmes matchs, mêmes statistiques (différence = ESPN moins football-data) :"]
    noms = {"s": "Tirs totaux", "c": "Tirs cadrés", "f": "Fautes", "r": "Corners"}
    for s in "scfr":
        v = diffs[s]
        if len(v) < 5:
            L.append(f"   {noms[s]:<12}: pas assez de matchs comparables ({len(v)})")
            continue
        moy = sum(d for d, _, _ in v) / len(v)
        mad = sum(abs(d) for d, _, _ in v) / len(v)
        ex = sum(1 for d, _, _ in v if abs(d) < .5) / len(v)
        pr = sum(1 for d, _, _ in v if abs(d) <= 2) / len(v)
        xs, ys = [a for _, a, _ in v], [b for _, _, b in v]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        cov = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
        sx, sy = math.sqrt(sum((a - mx) ** 2 for a in xs)), math.sqrt(sum((b - my) ** 2 for b in ys))
        L.append(f"   {noms[s]:<12}: {len(v)} matchs | écart moyen {moy:+.1f} | écart absolu moyen {mad:.1f} | identiques {100 * ex:.0f} % | à 2 près {100 * pr:.0f} % | corrélation {cov / (sx * sy) if sx and sy else 0:.2f}")
    if gros:
        L += ["   Plus gros écarts (5 ou plus) :"] + ["      " + t for _, t in sorted(gros, reverse=True)[:8]]
    # B2 : verdicts qui changeraient avec l'autre source
    for e in J:
        x = RES.get(e["k"])
        if not x or any(x.get(s) is None for s in "scfr"):
            continue
        row = ligne_csv(e.get("l"), e["h"], e["a"], S.coup_denvoi(e))
        if row is None:
            continue
        espn_row = {"FTHG": x["g"][0], "FTAG": x["g"][1], "HS": x["s"], "AS": 0, "HST": x["c"], "AST": 0, "HF": x["f"], "AF": 0, "HC": x["r"], "AC": 0}
        for cle in ("p", "u"):
            lab = e.get(cle)
            if lab and STAT.match(lab[0]):
                a1, a2 = S.issue(lab[0], e["h"], e["a"], espn_row), S.issue(lab[0], e["h"], e["a"], row)
                if a1 is not None and a2 is not None:
                    flips[0] += 1
                    flips[1] += 1 if a1 != a2 else 0
    L += ["", "B2) Pronostics sur statistiques jugés avec les deux sources :",
          f"   {flips[0]} pronostics comparés, {flips[1]} dont le verdict change selon la source ({100 * flips[1] / flips[0]:.0f} %)" if flips[0] else "   pas assez de pronostics comparables (les résultats de football-data arrivent un à deux jours plus tard)"]
    L += ["", "Lecture : si « TROP BAS » apparaît pour un type ou un championnat en A3, A4 ou A5, c'est là qu'est le problème. Si B1 montre de gros écarts (écart moyen loin de 0, peu d'identiques), les deux sources ne comptent pas pareil : le verdict est alors à corriger, pas NIPER PRO."]
    open("rapport12.txt", "w", encoding="utf-8").write("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    rapport()
