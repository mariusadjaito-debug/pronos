"""Correctif v12 (peut être lancé plusieurs fois) : la vérification ignore les statistiques ESPN invraisemblables (données incomplètes),
au lieu de s'en servir pour dire « réussi » ou « perdu » : moins de 8 tirs au total, moins de 10 fautes ou moins de 2 corners."""
import os

if not os.path.exists("niper_verif.py"):
    raise SystemExit("niper_verif.py introuvable")
s = open("niper_verif.py", encoding="utf-8").read()
if "mini in" in s:
    print("niper_verif.py : déjà en place")
    raise SystemExit(0)
ancien = '''    st = dict(st)
    if st.get("s") == 0:
        return {k: None for k in STATS}
    for k in ("f", "r"):
        if st.get(k) == 0:
            st[k] = None
    return st
'''
nouveau = '''    st = dict(st)
    if st.get("s") is not None and st["s"] < 8:
        return {k: None for k in STATS}
    for k, mini in (("f", 10), ("r", 2)):
        if st.get(k) is not None and st[k] < mini:
            st[k] = None
    return st
'''
if s.count(ancien) != 1:
    raise SystemExit("ligne attendue introuvable (" + str(s.count(ancien)) + ")")
open("niper_verif.py", "w", encoding="utf-8").write(s.replace(ancien, nouveau))
print("niper_verif.py : statistiques invraisemblables ignorées")
