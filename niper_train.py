"""Entraîne NIPER PRO v2 (python niper_train.py) : apprend sur des milliers de matchs passés quels pronostics réussissent.
Règle du champion : un nouvel entraînement n'est adopté que s'il fait mieux que le modèle actuel sur des matchs récents que NI L'UN NI L'AUTRE n'avaient vus.
Sinon il est rejeté et le modèle actuel est conservé. Écrit niper_model.json (si adopté), niper_history.json (historique des décisions) et rapport11.txt."""
import bisect
import json
import os
import random
from datetime import datetime, timedelta, timezone

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.preprocessing import StandardScaler

import backtest as B
import niper_core as K
import predict as P

HL_STATS, MAX_STATS = 180, 365
FORCER = os.environ.get("FORCER") == "1"  # adopter tout de suite le nouvel entraînement (l'ancien modèle est gardé)
mean = K.mean


def candidats(now):
    hists = {}
    ligues = dict(P.LEAGUES)
    if len(ligues) >= 8:  # entraînement normal : les 8 grands championnats ET les autres, comme les pronostics qui en sont donnés
        ligues.update({n: (d, "") for n, d in P.EXTRA.items()})
    for league, (div, code) in ligues.items():
        try:
            h = P.load_history(div)
            if len(h) > 600:
                hists[league] = sorted(h, key=lambda z: z[0])
        except Exception as e:
            print("  ! historique", league, e)
    seuil = 0.5 ** (MAX_STATS / HL_STATS)
    cols = {"s": ("HS", "AS"), "c": ("HST", "AST"), "f": ("HF", "AF"), "r": ("HC", "AC")}
    C = []
    for league, hist in hists.items():
        recs, dates, h2h = {}, {}, {}
        for d, r in hist:
            hg, ag = P.num(r.get("FTHG")), P.num(r.get("FTAG"))
            if hg is None or ag is None:
                continue
            tot = {}
            for k, (hc, ac) in cols.items():
                a_, b_ = P.num(r.get(hc)), P.num(r.get(ac))
                tot[k] = (a_ + b_) if a_ is not None and b_ is not None else None
            H, A = r["HomeTeam"], r["AwayTeam"]
            for t, home, gf, ga in ((H, True, hg, ag), (A, False, ag, hg)):
                recs.setdefault(t, []).append({"home": home, "gf": gf, "ga": ga, "tot": tot})
                dates.setdefault(t, []).append(d)
            h2h.setdefault(frozenset((H, A)), []).append((d, H, hg, ag))
        if not recs or sum(1 for rs in recs.values() for x in rs if x["tot"]["s"] is not None) < 500:
            continue
        for cd in B.CUTS[::2]:
            cut = now - timedelta(days=cd)
            data = [(0.5 ** ((cut - d).days / 240), r["HomeTeam"], r["AwayTeam"], P.num(r.get("FTHG")), P.num(r.get("FTAG")))
                    for d, r in hist if d < cut and (cut - d).days <= 770 and P.num(r.get("FTHG")) is not None and P.num(r.get("FTAG")) is not None]
            if len(data) < 150:
                continue
            mh, ma, att, dfn = P.fit(data)
            fits = {}
            for k, (hc, ac) in cols.items():
                dk = [(0.5 ** ((cut - d).days / HL_STATS), r["HomeTeam"], r["AwayTeam"], P.num(r.get(hc)), P.num(r.get(ac)))
                      for d, r in hist if d < cut and P.num(r.get(hc)) is not None and P.num(r.get(ac)) is not None]
                dk = [x for x in dk if x[0] >= seuil]
                if len(dk) >= 150:
                    fits[k] = P.fit(dk)
            recent = [(P.num(r2["FTHG"]) or 0) + (P.num(r2["FTAG"]) or 0) for d2, r2 in hist if 0 <= (cut - d2).days <= 400 and P.num(r2.get("FTHG")) is not None]
            la = mean(recent) / 2 if len(recent) > 100 else 1.35
            for d, r in hist:
                if not (cut <= d < cut + timedelta(days=120)):
                    continue
                H, A = r["HomeTeam"], r["AwayTeam"]
                hg, ag = P.num(r.get("FTHG")), P.num(r.get("FTAG"))
                if H not in att or A not in att or hg is None or ag is None or len(fits) < 4:
                    continue
                iH, iA = bisect.bisect_left(dates[H], d), bisect.bisect_left(dates[A], d)
                RH, RA = recs[H][max(0, iH - 30):iH], recs[A][max(0, iA - 30):iA]
                if len(RH) < 10 or len(RA) < 10:
                    continue
                tots = {k: ([x["tot"][k] for x in RH if x["tot"][k] is not None], [x["tot"][k] for x in RA if x["tot"][k] is not None]) for k in cols}
                if not all(len(v[0]) >= 8 and len(v[1]) >= 8 for v in tots.values()):
                    continue
                mus, reals, bon = {}, {}, True
                for k, (hc, ac) in cols.items():
                    m_h, m_a, a_k, d_k = fits[k]
                    ra, rb = P.num(r.get(hc)), P.num(r.get(ac))
                    if H not in a_k or A not in a_k or ra is None or rb is None:
                        bon = False
                        break
                    mus[k] = m_h * a_k[H] * d_k[A] + m_a * a_k[A] * d_k[H]
                    reals[k] = ra + rb
                if not bon:
                    continue
                HM = [(gh if hh == H else ga_, ga_ if hh == H else gh) for dd, hh, gh, ga_ in h2h.get(frozenset((H, A)), []) if dd < d][-10:]
                ctx = {"x": mh * att[H] * dfn[A], "y": ma * att[A] * dfn[H], "A30": [[g["gf"], g["ga"]] for g in RH], "B30": [[g["gf"], g["ga"]] for g in RA],
                       "GH": [[g["gf"], g["ga"]] for g in RH if g["home"]][-10:], "GA": [[g["gf"], g["ga"]] for g in RA if not g["home"]][-10:],
                       "HM": HM, "tots": tots, "mus": mus, "la": la, "hg": hg, "ag": ag, "reals": reals}
                key = f"{league}|{d:%Y-%m-%d}|{H}|{A}"
                for c in K.make_candidates(ctx):
                    c["key"], c["date"] = key, d.toordinal()
                    C.append(c)
    return C


def pct(v):
    return f"{100 * v:.1f} %"


def modele_depuis(tr, ca, date):
    """Régression logistique sur la première partie, correction de calibration sur la seconde."""
    X = lambda cs: np.array([K.feat(c) for c in cs])
    Y = lambda cs: np.array([c["out"] for c in cs], dtype=int)
    Xtr, Xca, ytr, yca = X(tr), X(ca), Y(tr), Y(ca)
    sc = StandardScaler().fit(Xtr)
    scale = np.where(sc.scale_ == 0, 1.0, sc.scale_)
    lr = LogisticRegression(max_iter=800, C=0.5).fit((Xtr - sc.mean_) / scale, ytr)
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.02, y_max=0.98).fit(lr.predict_proba((Xca - sc.mean_) / scale)[:, 1], yca)
    return {"v": 1, "date": date, "names": K.NOMS, "mean": [round(float(v), 6) for v in sc.mean_], "scale": [round(float(v), 6) for v in scale],
            "coef": [round(float(v), 6) for v in lr.coef_[0]], "intercept": round(float(lr.intercept_[0]), 6),
            "iso": {"x": [round(float(v), 5) for v in iso.X_thresholds_], "y": [round(float(v), 5) for v in iso.y_thresholds_]}}


def predire(model, cs):
    return np.array([K.score(model, c) for c in cs])


def mesures(y, q):
    q = np.clip(q, 1e-4, 1 - 1e-4)
    return {"perte": round(float(log_loss(y, q)), 4), "erreur": round(float(brier_score_loss(y, q)), 4), "auc": round(float(roc_auc_score(y, q)), 4)}


def tableaux(L, te, y, q, modele):
    L += ["", "Le modèle dit-il vrai ? (annoncé / réel) :"]
    for nom, lo, hi in (("moins de 50 %", 0, .5), ("50 à 60 %", .5, .6), ("60 à 70 %", .6, .7), ("70 à 80 %", .7, .8), ("80 % et plus", .8, 1.01)):
        idx = (q >= lo) & (q < hi)
        if idx.sum() >= 30:
            L.append(f"   {nom:<14}: {int(idx.sum())} pronostics | annoncé {pct(q[idx].mean())} | réel {pct(y[idx].mean())}")
    par, aud = {}, {}
    for i, c in enumerate(te):
        if .58 <= q[i] <= .7143:
            par.setdefault(c["key"], []).append(i)
        elif .50 <= q[i] < .58:
            aud.setdefault(c["key"], []).append(i)
    pri = [max(ix, key=lambda i: q[i]) for ix in par.values()]
    au = [max(ix, key=lambda i: q[i]) for ix in aud.values()]
    L += ["", "Pronostic principal (un par match, probabilité du modèle de 58 à 71 %, cote juste 1,4 à 1,7) :"]
    if pri:
        L.append(f"   {len(pri)} matchs | cote juste moyenne {1 / mean([q[i] for i in pri]):.2f} | annoncé {pct(mean([q[i] for i in pri]))} | RÉEL {pct(mean([y[i] for i in pri]))}")
    L += ["", "Pronostic audacieux (un par match, probabilité de 50 à 58 %, cote juste 1,7 à 2,0) :"]
    if au:
        L.append(f"   {len(au)} matchs | cote juste moyenne {1 / mean([q[i] for i in au]):.2f} | annoncé {pct(mean([q[i] for i in au]))} | RÉEL {pct(mean([y[i] for i in au]))}")
    L += ["", "⭐ Meilleurs pronostics de la journée (15 % des matchs de chaque jour, probabilité d'au moins 66 %) :"]
    jours = {}
    for ix in par.values():
        j = max(ix, key=lambda i: q[i])
        jours.setdefault(te[j]["date"], []).append((q[j], y[j]))
    top = []
    for lst in jours.values():
        random.Random(7).shuffle(lst)
        lst.sort(key=lambda t: -t[0])
        top += [t for t in lst[:max(1, round(len(lst) * .15))] if t[0] >= .66]
    if top:
        L.append(f"   {len(top)} pronostics | cote juste moyenne {1 / mean([a for a, _ in top]):.2f} | annoncé {pct(mean([a for a, _ in top]))} | RÉEL {pct(mean([o for _, o in top]))}")
    L += ["", "Ce que le modèle juge le plus important :"]
    for n_, w_ in sorted(zip(K.NOMS, modele["coef"]), key=lambda t: -abs(t[1]))[:8]:
        L.append(f"   {n_:<28}: {w_:+.3f}")
    return (len(pri), mean([y[i] for i in pri]) if pri else None, mean([q[i] for i in pri]) if pri else None)


def lire(chemin, defaut):
    try:
        return json.load(open(chemin, encoding="utf-8")) if os.path.exists(chemin) else defaut
    except Exception:
        return defaut


def run():
    now = datetime.now(timezone.utc)
    aujourdhui = now.strftime("%Y-%m-%d")
    C = candidats(now)
    L = ["RAPPORT n°11 : NIPER PRO v2 (modèle appris)", now.strftime("%d/%m/%Y %H:%M UTC"), ""]
    historique = lire("niper_history.json", [])
    if len(C) < 8000:
        L.append("Pas assez de pronostics pour apprendre : modèle conservé.")
        open("rapport11.txt", "w", encoding="utf-8").write("\n".join(L))
        print("\n".join(L))
        return
    C.sort(key=lambda c: c["date"])
    champion = lire("niper_model.json", None)
    entree = {"date": aujourdhui, "decision": None, "raison": "", "n": 0, "ancien": None, "nouveau": None}
    publie, te, q, y = None, [], None, None
    if champion is None or FORCER:
        n = len(C)
        d1, d2 = C[int(n * .6)]["date"], C[int(n * .8)]["date"]
        tr, ca, te = [c for c in C if c["date"] < d1], [c for c in C if d1 <= c["date"] < d2], [c for c in C if c["date"] >= d2]
        publie = modele_depuis(tr, ca, aujourdhui)
        y, q = np.array([c["out"] for c in te], dtype=int), predire(publie, te)
        entree.update(decision="premier", raison="premier entraînement", n=len(te), nouveau=mesures(y, q))
        evalue = publie
        if champion is not None:  # adoption demandée : on garde l'ancien modèle de côté, et le nouveau apprend sur tous les matchs connus
            import shutil
            shutil.copy("niper_model.json", "niper_model_prev.json")
            cut2 = int(len(C) * .75)
            publie = modele_depuis(C[:cut2], C[cut2:], aujourdhui)
            entree.update(decision="adopté", raison="adoption demandée (forcée), validée par le rapport n°13 sur des matchs jamais vus")
    else:
        dc = datetime.strptime(champion["date"], "%Y-%m-%d").toordinal()
        H, anciens = [c for c in C if c["date"] >= dc], [c for c in C if c["date"] < dc]
        entree["n"] = len(H)
        if len(H) < 1500 or len(anciens) < 8000:
            entree.update(decision="reporté", raison=f"seulement {len(H)} pronostics de matchs nouveaux depuis le {champion['date']} : modèle actuel conservé")
            evalue = champion
            if H:
                te, y = H, np.array([c["out"] for c in H], dtype=int)
                q = predire(champion, H)
        else:
            cut = int(len(anciens) * .75)
            challenger = modele_depuis(anciens[:cut], anciens[cut:], aujourdhui)
            te, y = H, np.array([c["out"] for c in H], dtype=int)
            qo, qn = predire(champion, H), predire(challenger, H)
            mo, mn = mesures(y, qo), mesures(y, qn)
            entree.update(ancien=mo, nouveau=mn)
            L += ["Comparaison sur les " + str(len(H)) + f" pronostics de matchs joués depuis le {champion['date']}, que ni l'ancien ni le nouveau modèle n'avaient vus :",
                  f"   ancien modèle ({champion['date']}) : perte {mo['perte']} | erreur {mo['erreur']} | AUC {mo['auc']}",
                  f"   nouveau modèle ({aujourdhui})   : perte {mn['perte']} | erreur {mn['erreur']} | AUC {mn['auc']}", ""]
            if mn["perte"] < mo["perte"] - 0.0002 and mn["erreur"] <= mo["erreur"] + 0.00001:
                cut2 = int(len(C) * .75)
                publie = modele_depuis(C[:cut2], C[cut2:], aujourdhui)
                publie["test"] = mn
                entree.update(decision="adopté", raison="le nouveau modèle fait mieux que l'ancien sur des matchs récents jamais vus")
                evalue, q = challenger, qn
            else:
                entree.update(decision="rejeté", raison="le nouveau modèle ne fait pas mieux que l'ancien sur des matchs récents jamais vus : l'ancien est conservé")
                evalue, q = champion, qo
    if publie is not None:
        if "test" not in publie and entree["nouveau"]:
            publie["test"] = entree["nouveau"]
        open("niper_model.json", "w", encoding="utf-8").write(json.dumps(publie, ensure_ascii=False))
    L.append(f"DÉCISION : {entree['decision'].upper()} - {entree['raison']}.")
    if q is not None and len(te) > 0:
        L += ["", f"Résultats du modèle retenu sur ces matchs récents :"]
        p_n, p_reel, p_ann = tableaux(L, te, y, q, evalue)
        entree["principal"] = {"n": p_n, "reel": round(p_reel, 3) if p_reel is not None else None, "annonce": round(p_ann, 3) if p_ann is not None else None}
    historique.append(entree)
    open("niper_history.json", "w", encoding="utf-8").write(json.dumps(historique[-24:], ensure_ascii=False))
    open("rapport11.txt", "w", encoding="utf-8").write("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    run()
