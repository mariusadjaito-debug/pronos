"""Expérience n°13 (python niper_experience.py) : qu'est-ce qui améliorerait NIPER PRO ? Chaque piste est jugée sur des matchs jamais vus.
 V0  modèle actuel : appris sur les 8 grands championnats seulement (comme aujourd'hui) ;
 V1  appris aussi sur les 14 autres championnats (Ligue 2, Serie B, 2. Bundesliga, Belgique, Turquie...) : beaucoup plus de matchs ;
 V2  V1 + le championnat comme information ;
 V3  V2 + les cotes des bookmakers (quand le fichier football-data.co.uk les donne) ;
 V4  V3 avec un modèle plus puissant (arbres de décision) ;
 V5  V1 + deux périodes plus anciennes (plus d'historique).
Écrit rapport13.txt."""
import json
import time
from datetime import datetime, timezone

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.preprocessing import StandardScaler

import backtest as B
import niper_core as K
import niper_train as N
import predict as P

LIMITE_RECENT, LIMITE_ANCIEN = 3.2 * 3600, 4.2 * 3600  # temps maximal (secondes depuis le début) pour fabriquer les données
mean = K.mean


def cotes(row):
    """Probabilités du marché (sans la marge du bookmaker) : domicile, nul, extérieur, plus de 2,5 buts. None si le fichier n'a pas de cotes."""
    for h, d, a, o, u in (("B365H", "B365D", "B365A", "B365>2.5", "B365<2.5"), ("AvgH", "AvgD", "AvgA", "Avg>2.5", "Avg<2.5")):
        x = [P.num(row.get(k)) for k in (h, d, a)]
        if all(v is not None and v > 1 for v in x):
            s = sum(1 / v for v in x)
            pH, pD, pA = [(1 / v) / s for v in x]
            ou = [P.num(row.get(k)) for k in (o, u)]
            pO = (1 / ou[0]) / ((1 / ou[0]) + (1 / ou[1])) if all(v is not None and v > 1 for v in ou) else None
            return (pH, pD, pA, pO)
    return None


def cote_marche(c, od):
    if od is None:
        return None
    pH, pD, pA, pO = od
    n = c["nom"]
    if c["fam"] == "r":
        return {"V1": pH, "X": pD, "V2": pA}[n]
    if c["fam"] == "d":
        return {"1X": pH + pD, "X2": pD + pA, "12": pH + pA}[n]
    if c["fam"] == "g" and pO is not None and n in ("Plus 2.5", "Moins 2.5"):
        return pO if n == "Plus 2.5" else 1 - pO
    return None


def colonnes(c, ligues):
    base = K.feat(c)
    lg = [1 if c["lg"] == L else 0 for L in ligues]
    od = c["od"]
    op = cote_marche(c, od)
    m = list(od[:3]) + [od[3] if od[3] is not None else .5] if od else [.42, .27, .31, .5]
    odf = [1 if op is not None else 0, (op - c["p"]) if op is not None else 0, op if op is not None else c["p"]] + m + [1 if od else 0]
    return base, lg, odf


def fabriquer(now, cuts, toutes, t0, limite):
    """Les pronostics possibles (avec leur résultat) pour chaque championnat, avec le championnat et les cotes du marché."""
    C, orig = [], P.load_history
    cache = {}
    P.load_history = lambda div: cache.setdefault(div, orig(div))
    B.CUTS = cuts
    try:
        for nom, (div, code) in toutes.items():
            if time.time() - t0 > limite:
                print("  ! budget de temps atteint avant", nom)
                break
            P.LEAGUES = {nom: (div, code)}
            try:
                cs = N.candidats(now)
            except Exception as e:
                print("  ! erreur", nom, e)
                continue
            od = {}
            for d, r in cache.get(div, []):
                od[f"{nom}|{d:%Y-%m-%d}|{r['HomeTeam']}|{r['AwayTeam']}"] = cotes(r)
            for c in cs:
                c["lg"], c["od"] = nom, od.get(c["key"])
            C += cs
            print(f"  {nom}: {len(cs)} pronostics ({time.time() - t0:.0f} s)")
    finally:
        P.load_history = orig
    return C


def entraine(Xtr, ytr, Xca, yca, gbm=False):
    if gbm:
        m = HistGradientBoostingClassifier(max_depth=4, learning_rate=0.06, max_iter=250, l2_regularization=1.0, min_samples_leaf=200, random_state=1).fit(Xtr, ytr)
        raw = lambda X: m.predict_proba(X)[:, 1]
    else:
        sc = StandardScaler().fit(Xtr)
        sd = np.where(sc.scale_ == 0, 1.0, sc.scale_)
        lr = LogisticRegression(max_iter=800, C=0.5).fit((Xtr - sc.mean_) / sd, ytr)
        raw = lambda X: lr.predict_proba((X - sc.mean_) / sd)[:, 1]
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.02, y_max=0.98).fit(raw(Xca), yca)
    return lambda X: iso.predict(raw(X))


def principal(te, q, y, idx):
    """Un pronostic par match (probabilité 58 à 71 %) : nombre de matchs, annoncé, réel."""
    par = {}
    for i in idx:
        if .58 <= q[i] <= .7143:
            par.setdefault(te[i]["key"], []).append(i)
    pri = [max(ix, key=lambda i: q[i]) for ix in par.values()]
    return (len(pri), mean([q[i] for i in pri]) if pri else 0, mean([y[i] for i in pri]) if pri else 0)


def run():
    now = datetime.now(timezone.utc)
    t0 = time.time()
    grands, extra = dict(P.LEAGUES), {n: (d, "") for n, d in P.EXTRA.items()}
    toutes = {**grands, **extra}
    L = ["RAPPORT n°13 : QU'EST-CE QUI AMÉLIORERAIT NIPER PRO ?", now.strftime("%d/%m/%Y %H:%M UTC"), ""]
    print("Matchs récents :")
    C = fabriquer(now, [480, 420, 360, 300, 240, 180, 120, 60], toutes, t0, LIMITE_RECENT)
    print("Matchs plus anciens :")
    ancien = fabriquer(now, [840, 780, 720, 660], toutes, t0, LIMITE_ANCIEN)
    P.LEAGUES = grands
    if len(C) < 15000:
        L.append("Pas assez de pronostics pour l'expérience.")
        open("rapport13.txt", "w", encoding="utf-8").write("\n".join(L))
        return
    C.sort(key=lambda c: c["date"])
    n = len(C)
    d1, d2 = C[int(n * .6)]["date"], C[int(n * .8)]["date"]
    tr, ca, te = [c for c in C if c["date"] < d1], [c for c in C if d1 <= c["date"] < d2], [c for c in C if c["date"] >= d2]
    ligues = sorted({c["lg"] for c in C})
    GR = set(grands)
    L.append(f"Pronostics : {n} dans {len(ligues)} championnats (apprentissage {len(tr)}, calibration {len(ca)}, TEST sur des matchs plus récents jamais vus {len(te)}) ; plus anciens : {len(ancien)}.")
    L.append("Championnats : " + ", ".join(ligues))
    L.append(f"Dont championnats avec cotes de bookmakers : {100 * mean([1 if c['od'] else 0 for c in C]):.0f} % des pronostics.")
    cols = lambda cs: [colonnes(c, ligues) for c in cs]
    ctr, cca, cte, can = cols(tr), cols(ca), cols(te), cols(ancien) if ancien else []
    mk = lambda cc, parts: np.array([sum((x[i] for i in parts), []) for x in cc]) if cc else np.zeros((0, 1))
    Y = lambda cs: np.array([c["out"] for c in cs], dtype=int)
    ytr, yca, yte, yan = Y(tr), Y(ca), Y(te), Y(ancien)
    gr_tr = [i for i, c in enumerate(tr) if c["lg"] in GR]
    gr_ca = [i for i, c in enumerate(ca) if c["lg"] in GR]
    idx_all, idx_gr, idx_ex = list(range(len(te))), [i for i, c in enumerate(te) if c["lg"] in GR], [i for i, c in enumerate(te) if c["lg"] not in GR]
    variantes = []
    f0 = lambda cc: mk(cc, [0])
    f2 = lambda cc: mk(cc, [0, 1])
    f3 = lambda cc: mk(cc, [0, 1, 2])
    m = entraine(f0(ctr)[gr_tr], ytr[gr_tr], f0(cca)[gr_ca], yca[gr_ca]); variantes.append(("V0 modèle actuel (8 grands championnats)", m(f0(cte))))
    m = entraine(f0(ctr), ytr, f0(cca), yca); variantes.append(("V1 + les 14 autres championnats", m(f0(cte))))
    m = entraine(f2(ctr), ytr, f2(cca), yca); variantes.append(("V2 V1 + le championnat", m(f2(cte))))
    m = entraine(f3(ctr), ytr, f3(cca), yca); variantes.append(("V3 V2 + cotes des bookmakers", m(f3(cte))))
    m = entraine(f3(ctr), ytr, f3(cca), yca, gbm=True); variantes.append(("V4 V3 + modèle plus puissant (arbres)", m(f3(cte))))
    if ancien:
        Xa = np.vstack([f0(can), f0(ctr)])
        ya = np.concatenate([yan, ytr])
        m = entraine(Xa, ya, f0(cca), yca); variantes.append(("V5 V1 + deux périodes plus anciennes", m(f0(cte))))
    L += ["", "1) Qualité sur les matchs jamais vus (perte et erreur : plus bas = meilleur ; AUC : plus haut = meilleur) :",
          "   variante                                      | tous les matchs        | grands championnats    | autres championnats"]
    base = None
    for nom, q in variantes:
        cel = []
        for idx in (idx_all, idx_gr, idx_ex):
            yy, qq = yte[idx], np.clip(q[idx], 1e-4, 1 - 1e-4)
            cel.append(f"perte {log_loss(yy, qq):.4f} AUC {roc_auc_score(yy, qq):.3f}")
        if base is None:
            base = log_loss(yte, np.clip(q, 1e-4, 1 - 1e-4))
        gain = base - log_loss(yte, np.clip(q, 1e-4, 1 - 1e-4))
        L.append(f"   {nom:<46}| {cel[0]} | {cel[1]} | {cel[2]}   (gain sur V0 : {gain:+.4f})")
    L += ["", "2) Un seul pronostic par match, probabilité du modèle de 58 à 71 % (cote juste 1,4 à 1,7) : nombre de matchs / annoncé / RÉEL :"]
    for nom, q in variantes:
        a, g, e = principal(te, q, yte, idx_all), principal(te, q, yte, idx_gr), principal(te, q, yte, idx_ex)
        L.append(f"   {nom:<46}| tous {a[0]} : {100 * a[1]:.0f} % / {100 * a[2]:.1f} % | grands {g[0]} : {100 * g[2]:.1f} % | autres {e[0]} : {100 * e[2]:.1f} %")
    L += ["", "Lecture : une variante est meilleure si sa perte baisse (gain positif sur V0) ET si son RÉEL du point 2 ne baisse pas. Un gain inférieur à 0,001 est du bruit."]
    open("rapport13.txt", "w", encoding="utf-8").write("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    run()
