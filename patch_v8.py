"""Correctif v8 (peut être lancé plusieurs fois) : NIPER PRO v2 dans l'application.
Les pronostics NIPER PRO sont maintenant calculés sur le serveur (champ « nip » de predictions.json) : un pronostic principal (cote juste 1,4 à 1,7),
un pronostic audacieux (1,7 à 2,0) et les ⭐ du jour. Sans « nip » pour un match, l'application garde son calcul actuel."""
import os

if not os.path.exists("smartpick.js"):
    raise SystemExit("smartpick.js introuvable")
s = open("smartpick.js", encoding="utf-8").read()
if "function fromServer(" in s:
    print("smartpick.js : déjà en place")
    raise SystemExit(0)


def rep(o, n):
    global s
    if s.count(o) != 1:
        raise SystemExit("ligne attendue introuvable (" + str(s.count(o)) + ") : " + o[:70])
    s = s.replace(o, n)


rep("function nipHTML(N){", r"""function fromServer(m){const n=m.nip;if(!n||n.v!==2||!n.p)return null;const mk=(a,l)=>({t:a[0],pb:a[1],lbl:l||''}),sel=[mk(n.p)];if(n.a)sel.push(mk(n.a,'audacieux'));return{sel,best:sel[0],star:n.s?sel[0]:null,q:n.k||.9}}
function nipHTML(N){""")
rep("""return `<div class="nip-r" data-t="${c.t.replace(/"/g,'&quot;')}"><strong>${N.star===c?'⭐ ':''}${c.t}</strong><b class="n-${L[0]}">${Math.round(c.pb*100)} %</b></div>`""",
    """return `<div class="nip-r" data-t="${c.t.replace(/"/g,'&quot;')}"><strong>${N.star===c?'⭐ ':''}${c.t}${c.lbl?'<span class="nip-l">'+c.lbl+'</span>':''}</strong><span class="nip-w"><b class="n-${L[0]}">${Math.round(c.pb*100)} %</b><small class="nip-co">cote ${(1/c.pb).toFixed(2).replace('.',',')}</small></span></div>`""")
rep("const F=formStats(m),N=niper(m,F);if(N&&dayStar(m,N))N.star=N.best;",
    "const F=formStats(m),SV=fromServer(m),N=SV||niper(m,F);if(N&&!SV&&dayStar(m,N))N.star=N.best;")
rep("const VER=6;", "const VER=7;")
rep("#v-u{padding-bottom:150px}`;", "#v-u{padding-bottom:150px}.nip-w{display:flex;flex-direction:column;align-items:flex-end}.nip-co{font-size:.72rem;opacity:.7}.nip-l{font-size:.72rem;color:#fbbf24;margin-left:8px}`;")
open("smartpick.js", "w", encoding="utf-8").write(s)
print("smartpick.js : NIPER PRO v2 (serveur) appliqué")
