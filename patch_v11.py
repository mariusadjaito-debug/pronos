"""Correctif v11 (peut être lancé plusieurs fois) : vérification automatique des pronostics de NIPER PRO après les matchs.
 - sous chaque pronostic, « réussi » ou « perdu » : buts ET statistiques (tirs, tirs cadrés, fautes, corners), grâce à niper_resultats.json
   (lu sur ESPN toutes les 30 minutes par niper_verif.py) ;
 - dans l'onglet Analyses, le score final s'affiche automatiquement dans les matchs terminés.
Aucun calcul de NIPER PRO n'est modifié."""
import os

if not os.path.exists("smartpick.js"):
    raise SystemExit("smartpick.js introuvable")
s = open("smartpick.js", encoding="utf-8").read()
if "function anScores(" in s:
    print("smartpick.js : déjà en place")
    raise SystemExit(0)


def rep(o, n):
    global s
    if s.count(o) != 1:
        raise SystemExit("ligne attendue introuvable (" + str(s.count(o)) + ") : " + o[:70])
    s = s.replace(o, n)


i0, i1 = s.index("function verdict(){"), s.index("function clean(){")
if i0 > i1 or s.count("function verdict(){") != 1:
    raise SystemExit("fonction verdict introuvable")
NEW = r"""/* ---------- vérification automatique après les matchs (buts et statistiques) ---------- */
let RES={},RT='';
const kRes=m=>String(m.d).slice(0,10)+'|'+m.h+'|'+m.a,STK={'Tirs totaux':'s','Tirs cadrés':'c','Fautes':'f','Corn.':'r'};
function resOf(m){const R=RES[kRes(m)];let g=null;try{const cur=M.find(x=>idOf(x)===idOf(m)),o=cur&&stOf(cur);if(o&&o.s==='fin'&&!o.est&&o.g&&o.g[0]!=null&&o.g[1]!=null)g=[+o.g[0],+o.g[1]]}catch(e){}
 if(!g&&R&&R.g)g=[+R.g[0],+R.g[1]];return g?{g,s:R&&R.s,c:R&&R.c,f:R&&R.f,r:R&&R.r}:null}
function hitS(t,o){const r=t.match(/^(Tirs totaux|Tirs cadrés|Fautes|Corn\.) : (plus|moins) de ([\d,]+)$/);if(!r)return{};const v=o[STK[r[1]]];if(v==null)return{h:null};const l=fl(r[3]);return{h:r[2]==='plus'?v>l:v<l,v}}
function verdict(){document.querySelectorAll('.nip[data-cl=nip] .nip-r[data-t]:not([data-v])').forEach(r=>{if(r.querySelector('.nip-v'))return;const c=ctx(r);if(!c||!c.m)return;const o=resOf(c.m);if(!o)return;
 const t=r.dataset.t,x=hitS(t,o),b=r.querySelector('b');let h,det;
 if('h' in x){h=x.h;det=x.v!=null?' · '+x.v:''}else{h=hit(t,c.m,o.g[0],o.g[1]);det=' · '+o.g[0]+'-'+o.g[1]}
 if(h===null){b.insertAdjacentHTML('afterend','<span class="nip-v w" style="font-size:.7rem;opacity:.7">à vérifier</span>');return}
 r.dataset.v='1';b.insertAdjacentHTML('afterend','<span class="nip-v" style="font-weight:800;color:'+(h?'#4ade80':'#ff6b6b')+'">'+(h?'✔ réussi':'✘ perdu')+det+'</span>')})}
function anScores(){let L;try{L=rd()}catch(e){return}document.querySelectorAll('#an article.card').forEach(a=>{const bt=a.querySelector('button.go'),mm=bt&&/delAn\((\d+)\)/.exec(bt.getAttribute('onclick')||'');if(!mm)return;const e=L[+mm[1]];if(!e||!e.m)return;
 const o=resOf(e.m),p=a.querySelector('.ct .pill');if(!p||!o)return;const t=o.g[0]+' - '+o.g[1];if(p.dataset.fin===t)return;p.dataset.fin=t;p.textContent=t;p.classList.add('fin');
 if(!a.querySelector('.fin-l')){const d=document.createElement('div');d.className='fin-l';d.textContent='Match terminé';p.parentElement.appendChild(d)}})}
function loadRes(){fetch('niper_resultats.json?'+Date.now(),{cache:'no-store'}).then(r=>r.ok?r.json():null).then(d=>{if(d&&d.r&&d.t!==RT){RES=d.r;RT=d.t;document.querySelectorAll('.nip-v.w').forEach(x=>x.remove());enh()}}).catch(()=>{})}
setTimeout(loadRes,1500);setInterval(loadRes,12e4);
"""
s = s[:i0] + NEW + s[i1:]
rep("clean();verdict();", "clean();verdict();anScores();")
rep("#v-u{padding-bottom:150px}", "#v-u{padding-bottom:150px}.pill.fin{font-size:1.15rem;font-weight:800;letter-spacing:.04em}.fin-l{font-size:.65rem;opacity:.7;margin-top:4px;text-align:center}")
open("smartpick.js", "w", encoding="utf-8").write(s)
print("smartpick.js : vérification automatique et scores des analyses appliqués")
