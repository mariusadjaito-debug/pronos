"""Correctif v13 (peut être lancé plusieurs fois) : la surveillance des matchs terminés ne dépend plus du planificateur de GitHub, qui saute des lancements.
La boucle de niper_verif.py dure maintenant près de 6 heures (au lieu de 13 minutes), se remet à jour toutes les 10 minutes avec le dépôt,
et verif.yml la relance elle-même à la fin : la surveillance est continue."""
import os

if not os.path.exists("niper_verif.py"):
    raise SystemExit("niper_verif.py introuvable")
s = open("niper_verif.py", encoding="utf-8").read()
if "def actualiser(" in s:
    print("niper_verif.py : déjà en place")
    raise SystemExit(0)
i0, i1 = s.index("def boucle(minutes):"), s.index('if __name__ == "__main__":')
NEW = '''def actualiser():
    """Récupère les dernières versions du dépôt (nouveaux matchs de predictions.json) sans perdre les résultats en cours."""
    import subprocess
    subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "main"], check=False)


def boucle(minutes):
    """Surveille ESPN toutes les minutes pendant plusieurs heures, et publie dès qu'un résultat arrive."""
    import time
    fin, tour = time.time() + minutes * 60, 0
    while True:
        try:
            if tour and tour % 10 == 0:
                actualiser()
            if run(lent=(tour % 10 == 0), toujours=(tour == 0)):
                publier()
        except Exception as e:
            print("erreur de vérification :", e)
        tour += 1
        if time.time() + 60 > fin:
            break
        time.sleep(60)
    publier()


'''
open("niper_verif.py", "w", encoding="utf-8").write(s[:i0] + NEW + s[i1:])
print("niper_verif.py : surveillance continue appliquée")
