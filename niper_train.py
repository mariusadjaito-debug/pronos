"""Entraîne NIPER PRO v2 (python niper_train.py) : apprend sur des milliers de matchs passés quels pronostics réussissent,
corrige la calibration, juge le résultat sur des matchs jamais vus, et écrit niper_model.json (utilisé chaque jour par predict5.py) et rapport11.txt."""
import bisect
import json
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
mean = K.mean


def candidats(now):
    hists = {}
    for league, (div, code) in P.LEAGUES.items():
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


def run():
    now = datetime.now(timezone.utc)
    C = candidats(now)
    L = ["RAPPORT n°11 : NIPER PRO v2 (modèle appris)", datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC"), ""]
    if len(C) < 8000:
        L.append("Pas assez de pronostics pour apprendre : modèle non publié.")
        open("rapport11.txt", "w", encoding="utf-8").write("\n".join(L))
        print("\n".join(L))
        return
    C.sort(key=lambda c: c["date"])
    n = len(C)
    d1, d2 = C[int(n * .6)]["date"], C[int(n * .8)]["date"]
    tr, ca, te = [c for c in C if c["date"] < d1], [c for c in C if d1 <= c["date"] < d2], [c for c in C if c["date"] >= d2]
    X = lambda cs: np.array([K.feat(c) for c in cs])
    Y = lambda cs: np.array([c["out"] for c in cs], dtype=int)
    Xtr, Xca, Xte, ytr, yca, yte = X(tr), X(ca), X(te), Y(tr), Y(ca), Y(te)
    sc = StandardScaler().fit(Xtr)
    scale = np.where(sc.scale_ == 0, 1.0, sc.scale_)
    lr = LogisticRegression(max_iter=800, C=0.5).fit((Xtr - sc.mean_) / scale, ytr)
    raw = lambda M: lr.predict_proba((M - sc.mean_) / scale)[:, 1]
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.02, y_max=0.98).fit(raw(Xca), yca)
    q = iso.predict(raw(Xte))
    base = LogisticRegression(max_iter=300).fit(Xtr[:, [1]], ytr)
    pb = base.predict_proba(Xte[:, [1]])[:, 1]
    model = {"v": 1, "date": now.strftime("%Y-%m-%d"), "names": K.NOMS, "mean": [round(float(v), 6) for v in sc.mean_], "scale": [round(float(v), 6) for v in scale],
             "coef": [round(float(v), 6) for v in lr.coef_[0]], "intercept": round(float(lr.intercept_[0]), 6),
             "iso": {"x": [round(float(v), 5) for v in iso.X_thresholds_], "y": [round(float(v), 5) for v in iso.y_thresholds_]},
             "test": {"perte": round(float(log_loss(yte, np.clip(q, 1e-4, 1 - 1e-4))), 4), "auc": round(float(roc_auc_score(yte, q)), 4)}}
    open("niper_model.json", "w", encoding="utf-8").write(json.dumps(model, ensure_ascii=False))
    L.append(f"Pronostics : {n} (apprentissage {len(tr)}, calibration {len(ca)}, test sur des matchs plus récents jamais vus {len(te)}). Modèle publié : niper_model.json")
    L += ["", "1) Qualité sur le test :", f"   probabilité du calcul seule : perte {log_loss(yte, pb):.4f} | erreur {brier_score_loss(yte, pb):.4f} | AUC {roc_auc_score(yte, pb):.4f}",
          f"   modèle NIPER PRO v2         : perte {log_loss(yte, np.clip(q, 1e-4, 1 - 1e-4)):.4f} | erreur {brier_score_loss(yte, q):.4f} | AUC {roc_auc_score(yte, q):.4f}"]
    L += ["", "2) Le modèle dit-il vrai ? (annoncé / réel) :"]
    for nom, lo, hi in (("moins de 50 %", 0, .5), ("50 à 60 %", .5, .6), ("60 à 70 %", .6, .7), ("70 à 80 %", .7, .8), ("80 % et plus", .8, 1.01)):
        idx = (q >= lo) & (q < hi)
        if idx.sum() >= 30:
            L.append(f"   {nom:<14}: {int(idx.sum())} pronostics | annoncé {pct(q[idx].mean())} | réel {pct(yte[idx].mean())}")
    par, aud = {}, {}
    for i, c in enumerate(te):
        if .58 <= q[i] <= .7143:
            par.setdefault(c["key"], []).append(i)
        elif .50 <= q[i] < .58:
            aud.setdefault(c["key"], []).append(i)
    L += ["", "3) Pronostic principal (un par match, probabilité du modèle de 58 à 71 %, cote juste 1,4 à 1,7) :"]
    pri = [max(ix, key=lambda i: q[i]) for ix in par.values()]
    if pri:
        L.append(f"   {len(pri)} matchs ({100 * len(pri) / len({c['key'] for c in te}):.0f} % des matchs) | cote juste moyenne {1 / mean([q[i] for i in pri]):.2f} | annoncé {pct(mean([q[i] for i in pri]))} | RÉEL {pct(mean([yte[i] for i in pri]))}")
    L += ["", "4) Pronostic audacieux (un par match, probabilité du modèle de 50 à 58 %, cote juste 1,7 à 2,0) :"]
    au = [max(ix, key=lambda i: q[i]) for ix in aud.values()]
    if au:
        L.append(f"   {len(au)} matchs | cote juste moyenne {1 / mean([q[i] for i in au]):.2f} | annoncé {pct(mean([q[i] for i in au]))} | RÉEL {pct(mean([yte[i] for i in au]))}")
    L += ["", "5) ⭐ Meilleurs pronostics de la journée (15 % des matchs de chaque jour, probabilité d'au moins 66 %) :"]
    jours = {}
    for ix in par.values():
        j = max(ix, key=lambda i: q[i])
        jours.setdefault(te[j]["date"], []).append((q[j], yte[j]))
    top = []
    for lst in jours.values():
        random.Random(7).shuffle(lst)
        lst.sort(key=lambda t: -t[0])
        top += [t for t in lst[:max(1, round(len(lst) * .15))] if t[0] >= .66]
    if top:
        L.append(f"   {len(top)} pronostics | cote juste moyenne {1 / mean([a for a, _ in top]):.2f} | annoncé {pct(mean([a for a, _ in top]))} | RÉEL {pct(mean([o for _, o in top]))}")
    L += ["", "6) Ce que le modèle juge le plus important :"]
    for n_, w_ in sorted(zip(K.NOMS, lr.coef_[0]), key=lambda t: -abs(t[1]))[:8]:
        L.append(f"   {n_:<28}: {w_:+.3f}")
    open("rapport11.txt", "w", encoding="utf-8").write("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    run()
