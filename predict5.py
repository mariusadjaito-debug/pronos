"""Calcul complet : clubs (predict4) + matchs de sélections nationales (intl) + choix des pronostics NIPER PRO v2 (niper_core). Lancé par update.yml."""
import json
import os
from datetime import datetime, timezone

import predict as P
import predict4  # noqa: F401  (règle le calcul des clubs)
import intl
import niper_core

_prev = P.add_crests


def _avec_selections(out):
    try:
        diag = intl.add(out, datetime.now(timezone.utc))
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
    print(diag)
    out.sort(key=lambda m: m["d"])
    crests = _prev(out)
    crests["__intl"] = diag
    return crests


P.add_crests = _avec_selections

if __name__ == "__main__":
    P.main()
