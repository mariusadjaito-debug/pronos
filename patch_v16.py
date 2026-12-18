"""Correctif v16 (peut être lancé plusieurs fois) : l'entraînement de NIPER PRO ne dure qu'une minute et demie : il peut donc se faire chaque semaine
(le lundi) au lieu de chaque mois. M.A affiche « Prochain entraînement » = le prochain lundi. La règle du champion reste la même :
le nouveau modèle n'est adopté que s'il fait mieux que l'actuel sur des matchs récents jamais vus."""
import os

if not os.path.exists("niper_suivi.py"):
    raise SystemExit("niper_suivi.py introuvable")
s = open("niper_suivi.py", encoding="utf-8").read()
ancien = '    suivant = (now.replace(day=1) + timedelta(days=32)).replace(day=1).strftime("%Y-%m-%d")'
nouveau = '    suivant = (now + timedelta(days=(7 - now.weekday()) % 7 or 7)).strftime("%Y-%m-%d")  # chaque lundi'
if nouveau in s:
    print("niper_suivi.py : déjà en place")
    raise SystemExit(0)
if s.count(ancien) != 1:
    raise SystemExit("ligne attendue introuvable (" + str(s.count(ancien)) + ")")
open("niper_suivi.py", "w", encoding="utf-8").write(s.replace(ancien, nouveau))
print("niper_suivi.py : prochain entraînement = prochain lundi")
