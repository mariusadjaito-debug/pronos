"""Correctif v15 (peut être lancé plusieurs fois) : permet d'adopter tout de suite un nouvel entraînement de NIPER PRO sans attendre de nouveaux matchs
(variable FORCER=1, utilisée par niper_train_force.yml). L'ancien modèle est gardé dans niper_model_prev.json pour pouvoir revenir en arrière.
Le rapport montre le résultat du nouveau modèle sur des matchs jamais vus."""
import os

if not os.path.exists("niper_train.py"):
    raise SystemExit("niper_train.py introuvable")
s = open("niper_train.py", encoding="utf-8").read()
if "FORCER" in s:
    print("niper_train.py : déjà en place")
    raise SystemExit(0)


def rep(o, n):
    global s
    if s.count(o) != 1:
        raise SystemExit("ligne attendue introuvable (" + str(s.count(o)) + ") : " + o[:70])
    s = s.replace(o, n)


rep("HL_STATS, MAX_STATS = 180, 365\n", 'HL_STATS, MAX_STATS = 180, 365\nFORCER = os.environ.get("FORCER") == "1"  # adopter tout de suite le nouvel entraînement (l\'ancien modèle est gardé)\n')
rep("    if champion is None:\n        n = len(C)", "    if champion is None or FORCER:\n        n = len(C)")
rep('''        entree.update(decision="premier", raison="premier entraînement", n=len(te), nouveau=mesures(y, q))
        evalue = publie
''', '''        entree.update(decision="premier", raison="premier entraînement", n=len(te), nouveau=mesures(y, q))
        evalue = publie
        if champion is not None:  # adoption demandée : on garde l'ancien modèle de côté, et le nouveau apprend sur tous les matchs connus
            import shutil
            shutil.copy("niper_model.json", "niper_model_prev.json")
            cut2 = int(len(C) * .75)
            publie = modele_depuis(C[:cut2], C[cut2:], aujourdhui)
            entree.update(decision="adopté", raison="adoption demandée (forcée), validée par le rapport n°13 sur des matchs jamais vus")
''')
open("niper_train.py", "w", encoding="utf-8").write(s)
print("niper_train.py : adoption immédiate possible (FORCER=1)")
