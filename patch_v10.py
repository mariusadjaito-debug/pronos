"""Correctif v10 (peut être lancé plusieurs fois) :
 1) les analyses enregistrées sont conservées 48 heures au lieu de 30 jours (compte à rebours en heures) ;
 2) l'onglet M.A n'affiche plus les blocs « moteur d'analyse » et « coupon » : il montre l'évolution et l'entraînement de NIPER PRO
    (modèle actuel, prochain entraînement, historique des entraînements adoptés ou rejetés, résultats réels semaine par semaine)."""
import os
import re

fait = []
for f in ("index.html", "m-adj.js", "moteur.js", "plus.js", "live.js"):
    if not os.path.exists(f):
        continue
    t = open(f, encoding="utf-8").read()
    o = t
    t = t.replace("LIFE=30*864e5", "LIFE=48*36e5")
    t = re.sub(r"(Math\.ceil\(\(LIFE-\(Date\.now\(\)-[a-z]\.t\)\)/)864e5(\))", r"\g<1>36e5\2", t)
    t = t.replace("expire dans ${left} j", "expire dans ${left} h")
    t = t.replace("' · expire dans '+Math.max(1,Math.ceil((LIFE-(Date.now()-c.t))/36e5))+' j'", "' · expire dans '+Math.max(1,Math.ceil((LIFE-(Date.now()-c.t))/36e5))+' h'")
    t = t.replace("30 jours", "48 h")
    if t != o:
        open(f, "w", encoding="utf-8").write(t)
        fait.append(f)
print("48 h appliqué dans : " + (", ".join(fait) if fait else "déjà en place"))

if not os.path.exists("smartpick.js"):
    raise SystemExit("smartpick.js introuvable")
s = open("smartpick.js", encoding="utf-8").read()
if "function maHTML(" in s:
    print("smartpick.js : onglet M.A déjà en place")
    raise SystemExit(0)


def rep(o, n):
    global s
    if s.count(o) != 1:
        raise SystemExit("ligne attendue introuvable (" + str(s.count(o)) + ") : " + o[:70])
    s = s.replace(o, n)


rep("const ob=new MutationObserver(()=>enh());", r"""/* onglet M.A : évolution et entraînement de NIPER PRO */
let NS=null,NSt=0;
const pcN=v=>v==null?'-':Math.round(v*100)+' %',vg=v=>String(v).replace('.',','),dmN=s=>{try{return new Date(s+'T12:00:00Z').toLocaleDateString('fr-FR',{day:'numeric',month:'short',timeZone:'UTC'})}catch(e){return s||'-'}};
function maHTML(S){const M=S.modele||{},T=S.total||{},W=S.weeks||[],H=S.train||[];
 const DEC={'adopté':['✔ adopté','ma-up'],'rejeté':['✘ rejeté','ma-dn'],'premier':['✔ premier','ma-up'],'reporté':['⏳ reporté','ma-mu']};
 const bl=a=>a&&a[0]?`<b>${pcN(a[1]/a[0])}</b><small>${a[1]}/${a[0]} · annoncé ${pcN(a[2])}</small>`:'<small>-</small>';
 const etoile=a=>a&&a[0]?`<b>${pcN(a[1]/a[0])}</b><small>${a[1]}/${a[0]}</small>`:'<small>-</small>';
 let h='<h1 class="pgt">M.A</h1>';
 h+=`<div class="card gl ma-c"><div class="ma-t">NIPER PRO · ÉVOLUTION</div><div class="ma-g"><div><small>Modèle actuel</small><b>${M.date?dmN(M.date):'-'}</b></div><div><small>Prochain entraînement</small><b>${S.suivant?dmN(S.suivant):'-'}</b></div><div><small>Qualité (AUC)</small><b>${M.auc!=null?vg(M.auc):'-'}</b></div></div><div class="ma-n">Un nouvel entraînement n'est adopté que s'il fait mieux que l'actuel sur des matchs récents jamais vus. Sinon il est rejeté et l'actuel est conservé.</div></div>`;
 h+='<div class="card gl ma-c"><div class="ma-t">ENTRAÎNEMENTS</div>';
 if(H.length)h+='<table class="ma-tb"><tr><th>Date</th><th>Décision</th><th>Perte (ancien → nouveau)</th><th>Matchs</th></tr>'+H.map(e=>{const d=DEC[e.decision]||[e.decision,''],a=e.ancien&&e.ancien.perte!=null?vg(e.ancien.perte):null,n=e.nouveau&&e.nouveau.perte!=null?vg(e.nouveau.perte):null;return `<tr><td>${dmN(e.date)}</td><td class="${d[1]}">${d[0]}</td><td>${a&&n?a+' → '+n:n||'-'}</td><td>${e.n||'-'}</td></tr>`}).join('')+'</table><div class="ma-n">Perte : plus elle est basse, mieux le modèle prévoit.</div>';
 else h+='<div class="ma-n">Aucun entraînement enregistré pour le moment.</div>';
 h+='</div><div class="card gl ma-c"><div class="ma-t">RÉSULTATS RÉELS PAR SEMAINE</div>';
 if(W.length){h+='<table class="ma-tb"><tr><th>Semaine</th><th>Principal</th><th>Audacieux</th><th>⭐</th><th></th></tr>'+W.map((w,i)=>{const r=w.p&&w.p[0]?w.p[1]/w.p[0]:null,pr=W[i+1]&&W[i+1].p&&W[i+1].p[0]?W[i+1].p[1]/W[i+1].p[0]:null,ev=r==null||pr==null?'':r>pr+.005?'<span class="ma-up">↑</span>':r<pr-.005?'<span class="ma-dn">↓</span>':'=';return `<tr><td>${dmN(w.sem)}</td><td>${bl(w.p)}</td><td>${bl(w.u)}</td><td>${etoile(w.s)}</td><td>${ev}</td></tr>`}).join('')+`<tr><td><b>Total</b></td><td>${bl(T.p)}</td><td>${bl(T.u)}</td><td>${etoile(T.s)}</td><td></td></tr></table>`;
  h+=`<div class="ma-n">Les résultats arrivent un à deux jours après les matchs. ${S.attente?S.attente+' pronostics en attente de résultat. ':''}Une semaine seule varie beaucoup : seul le total sur plusieurs semaines compte.</div>`}
 else h+='<div class="ma-n">En attente des premiers résultats : ils apparaissent après la fin des matchs suivis par NIPER PRO.</div>';
 return h+'</div>'}
const maR=function(){const el=$('v-g');if(!el)return;const dessine=()=>{el.innerHTML=maHTML(NS)};
 if(NS&&Date.now()-NSt<3e5){dessine();return}
 if(!NS)el.innerHTML='<h1 class="pgt">M.A</h1><div class="empty"><div>▣</div>Chargement de NIPER PRO…</div>';
 fetch('niper_stats.json?'+Date.now(),{cache:'no-store'}).then(r=>r.ok?r.json():Promise.reject()).then(j=>{NS=j;NSt=Date.now();dessine()}).catch(()=>{if(!NS)el.innerHTML='<h1 class="pgt">M.A</h1><div class="empty"><div>▣</div>Les données de NIPER PRO arriveront après la prochaine mise à jour.</div>'})};
renderMA=maR;setInterval(()=>{if(renderMA!==maR)renderMA=maR},800);
const ob=new MutationObserver(()=>enh());""")
rep("#v-u{padding-bottom:150px}", "#v-u{padding-bottom:150px}.ma-c{margin:12px 0}.ma-t{font-weight:800;letter-spacing:.06em;color:#c4b5fd;margin-bottom:10px;font-size:.8rem}.ma-g{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.ma-g small{display:block;opacity:.7;font-size:.7rem}.ma-g b{font-size:.95rem}.ma-n{font-size:.74rem;opacity:.75;margin-top:8px;line-height:1.4}.ma-tb{width:100%;border-collapse:collapse;font-size:.78rem}.ma-tb th{opacity:.65;text-align:left;font-weight:600;padding:4px 3px}.ma-tb td{padding:7px 3px;border-top:1px solid rgba(255,255,255,.1);vertical-align:top}.ma-tb small{display:block;opacity:.65;font-size:.68rem}.ma-up{color:#4ade80;font-weight:700}.ma-dn{color:#ff6b6b;font-weight:700}.ma-mu{color:#fbbf24;font-weight:700}")
open("smartpick.js", "w", encoding="utf-8").write(s)
print("smartpick.js : onglet M.A NIPER PRO appliqué")
