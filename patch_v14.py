"""Correctif v14 (peut être lancé plusieurs fois) : NIPER PRO apprend aussi sur les 14 autres championnats (Ligue 2, Serie B, 2. Bundesliga, Liga 2,
Belgique, Turquie, League One et Two...) et plus seulement sur les 8 grands, comme les pronostics qu'il donne. Le rapport n°13 montre un petit gain
sur des matchs jamais vus. Le prochain entraînement garde la règle du champion : le nouveau modèle n'est adopté que s'il fait mieux que l'actuel."""
import os

if not os.path.exists("niper_train.py"):
    raise SystemExit("niper_train.py introuvable")
s = open("niper_train.py", encoding="utf-8").read()
if "ligues.update(" in s:
    print("niper_train.py : déjà en place")
    raise SystemExit(0)
ancien = '''    for league, (div, code) in P.LEAGUES.items():
        try:
            h = P.load_history(div)'''
nouveau = '''    ligues = dict(P.LEAGUES)
    if len(ligues) >= 8:  # entraînement normal : les 8 grands championnats ET les autres, comme les pronostics qui en sont donnés
        ligues.update({n: (d, "") for n, d in P.EXTRA.items()})
    for league, (div, code) in ligues.items():
        try:
            h = P.load_history(div)'''
if s.count(ancien) != 1:
    raise SystemExit("ligne attendue introuvable (" + str(s.count(ancien)) + ")")
open("niper_train.py", "w", encoding="utf-8").write(s.replace(ancien, nouveau))
print("niper_train.py : entraînement sur tous les championnats appliqué")
