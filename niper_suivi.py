"""Suivi réel de NIPER PRO : journal des pronostics donnés, résultats une fois les matchs joués, bilan par semaine (niper_stats.json).
Appelé à chaque mise à jour (predict5.py). Les résultats viennent des fichiers de résultats de football-data.co.uk : ils arrivent avec un ou deux jours de retard."""
import json
import os
import re
from datetime import datetime, timedelta, timezone

import predict as P

JOURNAL, HISTORIQUE, STATS, MODELE = "niper_journal.json", "niper_history.json", "niper_stats.json", "niper_model.json"
STAT = {"Tirs totaux": ("HS", "AS"), "Tirs cadrés": ("HST", "AST"), "Fautes": ("HF", "AF"), "Corn.": ("HC", "AC")}


def lire(chemin, defaut):
    try:
        return json.load(open(chemin, encoding="utf-8")) if os.path.exists(chemin) else defaut
    except Exception:
        return defaut


def ecrire(chemin, obj):
    open(chemin, "w", encoding="utf-8").write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def coup_denvoi(e):
    return datetime.fromisoformat(str(e["d"]).replace("Z", "+00:00"))


def nombre(s):
    return float(s.replace(",", "."))


def issue(lab, h, a, row):
    """Le pronostic (texte de l'application) est-il réussi ? None si on ne peut pas le savoir."""
    hg, ag = P.num(row.get("FTHG")), P.num(row.get("FTAG"))
    if hg is None or ag is None:
        return None
    m = re.match(r"^(Tirs totaux|Tirs cadrés|Fautes|Corn\.) : (plus|moins) de ([\d,]+)$", lab)
    if m:
        hc, ac = STAT[m.group(1)]
        x, y = P.num(row.get(hc)), P.num(row.get(ac))
        if x is None or y is None:
            return None
        l = nombre(m.group(3))
        return (x + y > l) if m.group(2) == "plus" else (x + y < l)
    if lab == f"Victoire {h} (V1)":
        return hg > ag
    if lab == f"Victoire {a} (V2)":
        return ag > hg
    if lab == "Match nul (X)":
        return hg == ag
    if lab == f"Double chance : {h} ou nul":
        return hg >= ag
    if lab == f"Double chance : nul ou {a}":
        return ag >= hg
    if lab == f"Double chance : {h} ou {a}":
        return hg != ag
    if lab == "Les deux marquent : oui":
        return hg > 0 and ag > 0
    if lab == "Les deux marquent : non":
        return not (hg > 0 and ag > 0)
    m = re.match(r"^Handicap (.+) ([+-])([\d,]+)$", lab)
    if m:
        d = (hg - ag) if m.group(1) == h else (ag - hg)
        return d + nombre(m.group(3)) * (-1 if m.group(2) == "-" else 1) > 0
    m = re.match(r"^(Plus|Moins) de ([\d,]+) buts$", lab)
    if m:
        return (hg + ag > nombre(m.group(2))) if m.group(1) == "Plus" else (hg + ag < nombre(m.group(2)))
    m = re.match(r"^(.+) : (plus|moins) de ([\d,]+) buts?$", lab)
    if m and m.group(1) in (h, a):
        g = hg if m.group(1) == h else ag
        return (g > nombre(m.group(3))) if m.group(2) == "plus" else (g < nombre(m.group(3)))
    return None


def bilan(J, now):
    sem, tot = {}, {"p": [0, 0, 0.0], "u": [0, 0, 0.0], "s": [0, 0]}
    for e in J:
        r = e.get("r")
        if not r:
            continue
        d = coup_denvoi(e)
        lundi = (d - timedelta(days=d.weekday())).strftime("%Y-%m-%d")
        s = sem.setdefault(lundi, {"p": [0, 0, 0.0], "u": [0, 0, 0.0], "s": [0, 0]})
        for cle, lab, res in (("p", e.get("p"), r.get("p")), ("u", e.get("u"), r.get("u"))):
            if lab and res is not None:
                for z in (s, tot):
                    z[cle][0] += 1
                    z[cle][1] += 1 if res else 0
                    z[cle][2] += lab[1]
        if e.get("s") and r.get("p") is not None:
            for z in (s, tot):
                z["s"][0] += 1
                z["s"][1] += 1 if r["p"] else 0
    mise = lambda v: {"p": [v["p"][0], v["p"][1], round(v["p"][2] / v["p"][0], 3) if v["p"][0] else None],
                      "u": [v["u"][0], v["u"][1], round(v["u"][2] / v["u"][0], 3) if v["u"][0] else None], "s": v["s"]}
    modele = lire(MODELE, {})
    suivant = (now.replace(day=1) + timedelta(days=32)).replace(day=1).strftime("%Y-%m-%d")
    return {"maj": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "modele": {"date": modele.get("date"), "auc": (modele.get("test") or {}).get("auc"), "perte": (modele.get("test") or {}).get("perte")},
            "suivant": suivant, "train": lire(HISTORIQUE, [])[-10:][::-1],
            "weeks": [dict(sem=k, **mise(v)) for k, v in sorted(sem.items(), reverse=True)[:12]], "total": mise(tot),
            "attente": sum(1 for e in J if not e.get("r"))}


def mettre_a_jour(out, hists, now):
    J = lire(JOURNAL, [])
    par = {e["k"]: e for e in J}
    for m in out:
        nip = m.get("nip")
        if not nip or m.get("st", "pre") != "pre":
            continue
        key = f"{str(m['d'])[:10]}|{m['h']}|{m['a']}"
        rec = {"k": key, "d": m["d"], "l": m.get("l"), "h": m["h"], "a": m["a"], "p": nip["p"], "u": nip.get("a"), "s": 1 if nip.get("s") else 0, "r": None}
        e = par.get(key)
        if e is None:
            J.append(rec)
            par[key] = rec
        elif e["r"] is None and coup_denvoi(e) > now:
            e.update({k: rec[k] for k in ("p", "u", "s")})
    idx = {}
    for hist in hists:
        for d, r in hist:
            if P.num(r.get("FTHG")) is not None:
                idx.setdefault((r["HomeTeam"], r["AwayTeam"]), []).append((d, r))
    nouveaux = 0
    for e in J:
        if e.get("r") is not None or coup_denvoi(e) + timedelta(hours=3) > now:
            continue
        row = None
        for d, r in idx.get((e["h"], e["a"]), []):
            if abs((d.date() - coup_denvoi(e).date()).days) <= 2:
                row = r
        if row is None:
            if (now - coup_denvoi(e)).days > 14:
                e["r"] = {"p": None, "u": None}
            continue
        e["r"] = {"p": issue(e["p"][0], e["h"], e["a"], row), "u": issue(e["u"][0], e["h"], e["a"], row) if e.get("u") else None}
        nouveaux += 1
    J = [e for e in J if (now - coup_denvoi(e)).days <= 400]
    ecrire(JOURNAL, J)
    ecrire(STATS, bilan(J, now))
    return nouveaux, len(J)
