"""Correctif v9 (peut être lancé plusieurs fois) : dans le rapport d'entraînement, les ⭐ étaient départagés (en cas d'égalité de probabilité) en
favorisant les pronostics gagnants, ce qui gonflait leur réussite. Les égalités sont maintenant tranchées au hasard, sans regarder le résultat."""
import os

if not os.path.exists("niper_train.py"):
    raise SystemExit("niper_train.py introuvable")
s = open("niper_train.py", encoding="utf-8").read()
if "random.Random(7).shuffle" in s:
    print("niper_train.py : déjà en place")
    raise SystemExit(0)
for ancien, nouveau in (("import bisect\nimport json\n", "import bisect\nimport json\nimport random\n"),
                        ("        lst.sort(reverse=True)\n", "        random.Random(7).shuffle(lst)\n        lst.sort(key=lambda t: -t[0])\n")):
    if s.count(ancien) != 1:
        raise SystemExit("ligne attendue introuvable (" + str(s.count(ancien)) + ") : " + ancien[:50])
    s = s.replace(ancien, nouveau)
open("niper_train.py", "w", encoding="utf-8").write(s)
print("niper_train.py : égalités tranchées au hasard")
