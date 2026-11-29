"""NIPER PRO v2 : le choix des pronostics par un modèle appris sur le passé (régression logistique + correction de calibration).
Ce fichier sert à l'entraînement (niper_train.py) ET au calcul quotidien (predict5.py) : les deux utilisent exactement le même code.
Il fabrique tous les pronostics possibles d'un match (buts, tirs, tirs cadrés, fautes, corners), calcule une quarantaine d'informations
pour chacun (probabilité du calcul, accord des deux équipes sur leurs 10 et 30 derniers matchs, confrontations directes, domicile/extérieur,
style du match...), puis le modèle donne la probabilité réelle de réussite de chaque pronostic."""
import math

STATS = ("s", "c", "f", "r")
RNG = {"c": (6.5, 11.5), "s": (20.5, 30.5), "f": (20.5, 30.5), "r": (7.5, 12.5)}
PHI = {"s": 1.45, "c": 1.3, "f": 1.2, "r": 1.3}
NOM_FR = {"s": "Tirs totaux", "c": "Tirs cadrés", "f": "Fautes", "r": "Corn."}
FAMS = ["r", "d", "h", "g", "b", "t", "ss", "sc", "sf", "sr"]
NOMS = ["p", "logit p", "cote", "e10 A", "e10 B", "e30 A", "e30 B", "min e10", "accord moyen - p", "min accord - p", "confrontations", "a des confrontations",
        "domicile/extérieur", "a dom/ext", "contredit ouvert/fermé", "moyennes ok", "sens (plus/moins)", "ligne relative", "buts attendus", "écart de force",
        "match ouvert", "match fermé", "force du signal ouvert/fermé"] + ["famille " + f for f in FAMS]
CELLS = [(a, b) for a in range(10) for b in range(10)]


def mean(x):
    return sum(x) / len(x)


def sd(x):
    m = mean(x)
    return math.sqrt(mean([(v - m) ** 2 for v in x]))


def shr(k, n, p, s=4):
    return (k + s * p) / (n + s)


def pm(i, l):
    return math.exp(-l) * l ** i / math.factorial(i)


def nbcdf(mu, phi, k):
    r = mu / (phi - 1)
    pr = r / (r + mu)
    p0 = pr ** r
    c = p0
    for i in range(k):
        p0 *= (i + r) / (i + 1) * (1 - pr)
        c += p0
    return min(1.0, c)


def markets(x, y):
    """Marchés de buts : (famille, nom interne, fonction du score, probabilité du calcul)."""
    grid = {(a, b): pm(a, x) * pm(b, y) for a, b in CELLS}
    s = sum(grid.values())
    L = [("r", "V1", lambda a, b: a > b), ("r", "X", lambda a, b: a == b), ("r", "V2", lambda a, b: a < b),
         ("d", "1X", lambda a, b: a >= b), ("d", "X2", lambda a, b: b >= a), ("d", "12", lambda a, b: a != b),
         ("b", "BTTS oui", lambda a, b: a > 0 and b > 0), ("b", "BTTS non", lambda a, b: not (a > 0 and b > 0))]
    for k in (.5, 1.5):
        L += [("h", f"H -{k}", lambda a, b, k=k: a - b - k > 0), ("h", f"H +{k}", lambda a, b, k=k: a - b + k > 0),
              ("h", f"A -{k}", lambda a, b, k=k: b - a - k > 0), ("h", f"A +{k}", lambda a, b, k=k: b - a + k > 0)]
    for l in (1.5, 2.5, 3.5, 4.5):
        L += [("g", f"Plus {l}", lambda a, b, l=l: a + b > l), ("g", f"Moins {l}", lambda a, b, l=l: a + b < l)]
    for l in (1.5, 2.5):
        L += [("t", f"H plus {l}", lambda a, b, l=l: a > l), ("t", f"H moins {l}", lambda a, b, l=l: a < l),
              ("t", f"A plus {l}", lambda a, b, l=l: b > l), ("t", f"A moins {l}", lambda a, b, l=l: b < l)]
    return [(fam, nom, f, sum(p for (a, b), p in grid.items() if f(a, b)) / s) for fam, nom, f in L]


def style(x, y, GH, GA, HM, la):
    """Fiche « match ouvert / fermé » : renvoie (nature, force, total des votes)."""
    def team(P_):
        L = P_[-10:]
        gf, ga = [g[0] for g in L], [g[1] for g in L]
        return {"att": mean(gf) / la - 1, "def": la / max(.2, mean(ga)) - 1, "tot": [g[0] + g[1] for g in L], "bt": [1 if g[0] > 0 and g[1] > 0 else 0 for g in L]}
    A, Bt = team(GH), team(GA)
    tH = [g[0] + g[1] for g in HM[-10:]]
    N = 9
    mod = [0.0] * (N + 1)
    for a in range(N + 1):
        for b in range(N + 1):
            mod[min(N, a + b)] += pm(a, x) * pm(b, y)
    emp, tw = [0.0] * (N + 1), 0.0
    for arr, w in ((A["tot"], 1), (Bt["tot"], 1), (tH, 1.5)):
        for v in arr:
            emp[min(N, int(v))] += w
            tw += w
    D = [.5 * mod[i] + .5 * emp[i] / (tw or 1) for i in range(N + 1)]
    E = sum(i * p for i, p in enumerate(D))
    gt = lambda k: sum(D[int(k) + 1:])
    sc = 2 * (1 if E >= 2.9 else -1 if E <= 2.3 else 0) + 2 * (1 if gt(2.5) >= .5 else -1 if gt(2.5) <= .33 else 0)
    m10 = mean(A["tot"] + Bt["tot"])
    sc += 1 if m10 >= 3 else -1 if m10 <= 2.2 else 0
    bt = mean(A["bt"] + Bt["bt"])
    sc += 1 if bt >= .6 else -1 if bt <= .35 else 0
    sc += 1 if (A["att"] >= .1 and Bt["att"] >= .1 and A["def"] <= 0 and Bt["def"] <= 0) else -1 if (A["att"] <= -.1 and Bt["att"] <= -.1 and A["def"] >= .1 and Bt["def"] >= .1) else 0
    low = mean([1 if v <= 1 else 0 for v in A["tot"] + Bt["tot"]])
    sc += -1 if low >= .5 else 1 if low <= .2 else 0
    if len(tH) >= 4:
        hm = mean(tH)
        sc += 1 if hm >= 3 else -1 if hm <= 2.2 else 0
    return ("open" if sc >= 4 else "closed" if sc <= -4 else "bal"), min(1, abs(sc) / 7), sc


def feat(c):
    p, e = c["p"], c["e"]
    f = [p, math.log(p / (1 - p)), 1 / p, e[0], e[1], e[2], e[3], min(e[0], e[1]), mean(e) - p, min(e) - p,
         c["h2"] if c["h2"] is not None else p, 1 if c["h2"] is not None else 0, c["vs"] if c["vs"] is not None else p, 1 if c["vs"] is not None else 0,
         1 if c["conf"] else 0, 1 if c["ok"] else 0, c["dir"], c["line_rel"], c["xt"], abs(c["xd"]),
         1 if c["sc"] >= 4 else 0, 1 if c["sc"] <= -4 else 0, c["sc"] / 7]
    return f + [1 if c["fam"] == F else 0 for F in FAMS]


def make_candidates(ctx):
    """ctx : x, y, A30, B30 (30 derniers matchs [buts pour, buts contre] de chaque équipe), GH, GA (10 derniers à domicile / à l'extérieur),
    HM (confrontations directes), tots {stat: (totaux équipe 1, totaux équipe 2)}, mus {stat: total attendu}, la (buts par équipe du championnat).
    Option (entraînement) : hg, ag, reals {stat: total réel} pour connaître le résultat. Renvoie la liste des pronostics possibles (probabilité 50 à 82 %)."""
    x, y, A30, B30, GH, GA, HM, la = ctx["x"], ctx["y"], ctx["A30"], ctx["B30"], ctx["GH"], ctx["GA"], ctx["HM"], ctx["la"]
    GHx, GAx = (GH if len(GH) >= 5 else A30[-10:]), (GA if len(GA) >= 5 else B30[-10:])
    kind, conf, vot = style(x, y, GHx, GAx, HM, la)
    closed, opened = kind == "closed" and conf >= .5, kind == "open" and conf >= .5
    tA10, tB10, tall = [g[0] + g[1] for g in A30[-10:]], [g[0] + g[1] for g in B30[-10:]], [g[0] + g[1] for g in A30 + B30]
    cnt = lambda a: sum(1 for v in a if v)
    train = "hg" in ctx
    out = []
    for fam, nom, f, p in markets(x, y):
        if not (.50 <= p <= .82):
            continue
        hA, hB = [f(g[0], g[1]) for g in A30], [f(g[1], g[0]) for g in B30]
        e = (shr(cnt(hA[-10:]), len(hA[-10:]), p), shr(cnt(hB[-10:]), len(hB[-10:]), p), shr(cnt(hA), len(hA), p), shr(cnt(hB), len(hB), p))
        h2s = cnt([f(g[0], g[1]) for g in HM]) / len(HM) if len(HM) >= 4 else None
        vs = (cnt([f(g[0], g[1]) for g in GH]) + cnt([f(g[1], g[0]) for g in GA])) / (len(GH) + len(GA)) if len(GH) >= 6 and len(GA) >= 6 else None
        over = nom.startswith("Plus") or nom == "BTTS oui" or " plus " in nom
        under = nom.startswith("Moins") or nom == "BTTS non" or " moins " in nom
        ok, lrel = True, 0.0
        if fam == "g":
            l = float(nom.split()[1])
            ov = nom.startswith("Plus")
            mA, mB, sdv = mean(tA10), mean(tB10), (sd(tall) or 1)
            ok = ((mA > l and mB > l) if ov else (mA < l and mB < l)) and abs(mean(tA10 + tB10) - mean(tall)) <= 1.2 * sdv
            lrel = l - (x + y)
        elif fam == "t":
            lrel = float(nom.split()[-1]) - (x if nom.startswith("H") else y)
        c = {"fam": fam, "nom": nom, "p": p, "e": e, "h2": h2s, "vs": vs, "conf": (closed and over and fam != "t") or (opened and under and fam != "t"), "ok": ok,
             "dir": 1 if over else -1 if under else 0, "line_rel": lrel, "xt": x + y, "xd": x - y, "sc": vot}
        if train:
            c["out"] = bool(f(ctx["hg"], ctx["ag"]))
        out.append(c)
    for k in STATS:
        A_, B_ = ctx["tots"][k]
        mu = ctx["mus"][k]
        for l in range(max(0, int(mu) - 5), int(mu) + 6):
            line = l + .5
            if not RNG[k][0] <= line <= RNG[k][1]:
                continue
            u = nbcdf(mu, PHI[k], int(line))
            for side, p in (("Plus", 1 - u), ("Moins", u)):
                if not .50 <= p <= .82:
                    continue
                fq = (lambda v, line=line: v > line) if side == "Plus" else (lambda v, line=line: v < line)
                cn = lambda a: sum(1 for v in a if fq(v))
                e = (shr(cn(A_[-10:]), 10, p), shr(cn(B_[-10:]), 10, p), shr(cn(A_), len(A_), p), shr(cn(B_), len(B_), p))
                mA, mB, allv = mean(A_[-10:]), mean(B_[-10:]), A_ + B_
                sdv = sd(allv) or 1
                dd = (min(mA, mB) - line) if side == "Plus" else (line - max(mA, mB))
                c = {"fam": "s" + k, "nom": f"{k} {side} {line}", "k": k, "side": side, "line": line, "p": p, "e": e, "h2": None, "vs": None, "conf": False,
                     "ok": dd > 0 and abs(mean(A_[-10:] + B_[-10:]) - mean(allv)) <= 1.2 * sdv, "dir": 1 if side == "Plus" else -1,
                     "line_rel": (line - mu) / sdv, "xt": x + y, "xd": x - y, "sc": vot}
                if train:
                    real = ctx["reals"][k]
                    c["out"] = bool((real > line) if side == "Plus" else (real < line))
                out.append(c)
    return out


def fmt(v):
    return ("%g" % v).replace(".", ",")


def label(c, h, a):
    """Texte du pronostic, au même format que l'application."""
    fam, nom = c["fam"], c["nom"]
    if fam == "r":
        return {"V1": f"Victoire {h} (V1)", "X": "Match nul (X)", "V2": f"Victoire {a} (V2)"}[nom]
    if fam == "d":
        return {"1X": f"Double chance : {h} ou nul", "X2": f"Double chance : nul ou {a}", "12": f"Double chance : {h} ou {a}"}[nom]
    if fam == "b":
        return "Les deux marquent : oui" if nom == "BTTS oui" else "Les deux marquent : non"
    if fam == "h":
        side, rest = nom.split(" ")
        return f"Handicap {h if side == 'H' else a} {rest[0]}{fmt(float(rest[1:]))}"
    if fam == "g":
        sens, l = nom.split()
        return f"{sens} de {fmt(float(l))} buts"
    if fam == "t":
        side, sens, l = nom.split()
        return f"{h if side == 'H' else a} : {sens} de {fmt(float(l))} buts"
    return f"{NOM_FR[c['k']]} : {c['side'].lower()} de {fmt(c['line'])}"


def score(model, c):
    """Probabilité réelle de réussite (modèle + correction de calibration)."""
    f = feat(c)
    z = sum(w * (v - m) / s for w, v, m, s in zip(model["coef"], f, model["mean"], model["scale"])) + model["intercept"]
    q = 1 / (1 + math.exp(-z))
    xs, ys = model["iso"]["x"], model["iso"]["y"]
    if q <= xs[0]:
        return ys[0]
    if q >= xs[-1]:
        return ys[-1]
    lo, hi = 0, len(xs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if xs[mid] <= q:
            lo = mid
        else:
            hi = mid
    t = (q - xs[lo]) / ((xs[hi] - xs[lo]) or 1)
    return ys[lo] + t * (ys[hi] - ys[lo])


def contexte(e):
    """Entrées du modèle à partir d'un match du fichier predictions.json (ou None si les données sont insuffisantes)."""
    z = e.get("z") or {}
    th, ta, ts, ee = z.get("th"), z.get("ta"), z.get("ts"), e.get("e") or {}
    if e.get("se") or not th or not ta or len(th) < 10 or len(ta) < 10 or not ts or not e.get("x") or not e.get("y"):
        return None
    tots, mus = {}, {}
    for k in STATS:
        if k not in ts or k not in ee or len(ts[k][0]) < 8 or len(ts[k][1]) < 8:
            return None
        tots[k] = (ts[k][0], ts[k][1])
        mus[k] = ee[k][0] + ee[k][1]
    la = ((z.get("sx") or {}).get("la") or {}).get("gf") or 1.35
    return {"x": e["x"], "y": e["y"], "A30": th, "B30": ta, "GH": (z.get("gh") or [])[-10:], "GA": (z.get("ga") or [])[-10:], "HM": z.get("hm") or [],
            "tots": tots, "mus": mus, "la": la}


def qualite(e, ctx):
    z = e.get("z") or {}
    f = e.get("f") or {}
    nm = min(1, (f["nm"][0] + f["nm"][1]) / 100) if f.get("nm") else .5
    sx = 1 if ((z.get("sx") or {}).get("h") or {}).get("xg") else 0
    return .30 * min(1, min(len(ctx["A30"]), len(ctx["B30"])) / 30) + .25 + .15 * min(1, len(ctx["HM"]) / 3) + .15 * sx + .15 * nm


def annotate(out, model, part_etoiles=.15):
    """Ajoute à chaque match à venir : nip = {v, p: [pronostic principal, probabilité], a: [pronostic audacieux, probabilité], k: qualité, s: 1 si ⭐}."""
    jours = {}
    n = 0
    for e in out:
        if e.get("st", "pre") != "pre":
            continue
        ctx = contexte(e)
        if ctx is None:
            e.pop("nip", None)
            continue
        main = aud = None
        for c in make_candidates(ctx):
            q = score(model, c)
            if .58 <= q <= .7143 and (main is None or q > main[1]):      # cote juste 1,40 à 1,72
                main = (c, q)
            elif .50 <= q < .58 and (aud is None or q > aud[1]):         # cote juste 1,72 à 2,00 : audacieux
                aud = (c, q)
        if main is None:
            e.pop("nip", None)
            continue
        e["nip"] = {"v": 2, "p": [label(main[0], e["h"], e["a"]), round(main[1], 3)], "k": round(qualite(e, ctx), 2)}
        if aud is not None:
            e["nip"]["a"] = [label(aud[0], e["h"], e["a"]), round(aud[1], 3)]
        jours.setdefault(str(e.get("d", ""))[:10], []).append(e)
        n += 1
    for lst in jours.values():
        lst.sort(key=lambda e: -e["nip"]["p"][1])
        for e in lst[:max(1, round(len(lst) * part_etoiles))]:
            if e["nip"]["p"][1] >= .66:
                e["nip"]["s"] = 1
    return n
