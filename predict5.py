"""Calcul complet : clubs (predict4) + sélections nationales (intl) + NIPER PRO v2 (niper_core) + suivi réel de NIPER PRO (niper_suivi). Lancé par update.yml."""
import json
import os
from datetime import datetime, timezone

import predict as P
import predict4  # noqa: F401  (règle le calcul des clubs)
import intl
import niper_core
import niper_suivi

HIST = []
_build = P.build


def _build_et_garde(league, hist, fx, out, now):
    HIST.append(hist)
    return _build(league, hist, fx, out, now)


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
    print(diag)
    out.sort(key=lambda m: m["d"])
    crests = _prev(out)
    crests["__intl"] = diag
    return crests


P.add_crests = _avec_selections

if __name__ == "__main__":
    P.main()
