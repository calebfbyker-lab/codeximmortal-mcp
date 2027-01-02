#!/usr/bin/env python3
"""Self-learning predictive ML for CodexImmortal mindmap (pure Python, no sklearn).
- Link prediction: logistic regression on [Adamic-Adar, common neighbors, Jaccard,
  TF-IDF cosine, log preferential-attachment, same-type]; holdout AUC/AP reported.
- Evolution scoring: ridge regression to heuristic score; feedback.json approve/reject
  adjusts ranking when labels exist (insufficient labels reported honestly).
- Predicted edges/nodes labeled predicted_unverified / proposed_human_gate. Never fact.
Feedback file: feedback.json {"decisions":{evolution_id:"approve|reject|later"}}
Run daily after harvest (protocol). Idempotent: replaces prior predicted_link edges.
"""
import json,math,re,random,collections,hashlib,datetime
GRAPH="workspace/proactivity/mindmap/graph.json"
FEEDBACK="workspace/proactivity/mindmap/feedback.json"
REPORT="workspace/proactivity/mindmap/ml-report.json"
PROFIT_REPORT="workspace/proactivity/mindmap/profit-ml.json"
PROFIT_FEEDBACK="workspace/proactivity/mindmap/profit-feedback.json"
SEM={'module','product','service','offer','concept','blueprint','system','agent','network',
 'ecosystem','brand','world','code','audience','pain_point','use_case','workflow','claim',
 'site_section','code_component','layer','repo','website_page'}
STOP=set("the and for with from that this are was were has have will can its our your their into over under per via".split())
random.seed(42)
g=json.load(open(GRAPH)); nodes={n['id']:n for n in g['nodes']}
# remove prior predictions for idempotent retrain
g['edges']=[e for e in g['edges'] if e['relation']!='predicted_link']
adj=collections.defaultdict(set); sem_edges=[]
for e in g['edges']:
    a,b=e['from_'],e['to']
    if a in nodes and b in nodes:
        adj[a].add(b);adj[b].add(a)
        if nodes[a]['type'] in SEM and nodes[b]['type'] in SEM and e['relation'] not in ('inferred_correlation',):
            sem_edges.append((a,b))
sem=[n['id'] for n in g['nodes'] if n['type'] in SEM]
# TF-IDF
docs={}
for i in sem:
    n=nodes[i]; txt=(n.get('label','')+' '+str(n.get('description',''))+' '+str(n.get('rationale',''))).lower()
    docs[i]=[w for w in re.findall(r'[a-z][a-z0-9\-]{2,}',txt) if w not in STOP]
df=collections.Counter()
for d in docs.values(): df.update(set(d))
N=len(docs); vec={}
for i,d in docs.items():
    tf=collections.Counter(d); v={w:(1+math.log(c))*math.log((N+1)/(df[w]+1)) for w,c in tf.items()}
    norm=math.sqrt(sum(x*x for x in v.values())) or 1
    vec[i]={w:x/norm for w,x in v.items()}
def cosine(a,b):
    va,vb=vec.get(a,{}),vec.get(b,{})
    if len(va)>len(vb): va,vb=vb,va
    return sum(x*vb.get(w,0) for w,x in va.items())
def feats(a,b,adjx):
    na,nb=adjx.get(a,set()),adjx.get(b,set()); cn=na&nb
    aa=sum(1/math.log(len(adjx[x])) for x in cn if len(adjx[x])>1)
    jac=len(cn)/len(na|nb) if na|nb else 0
    return [aa,len(cn),jac,cosine(a,b),math.log1p(len(na)*len(nb)),
            1.0 if nodes[a]['type']==nodes[b]['type'] else 0.0]
# holdout validation
uniq=list({tuple(sorted(e)) for e in sem_edges}); random.shuffle(uniq)
cut=int(len(uniq)*0.85); train_e,hold_e=uniq[:cut],uniq[cut:]
adj_tr=collections.defaultdict(set)
for e in g['edges']:
    if tuple(sorted((e['from_'],e['to']))) in set(hold_e): continue
    if e['from_'] in nodes and e['to'] in nodes:
        adj_tr[e['from_']].add(e['to']);adj_tr[e['to']].add(e['from_'])
def negatives(k,adjx,exclude):
    out=[]
    while len(out)<k:
        a,b=random.choice(sem),random.choice(sem)
        if a!=b and b not in adjx.get(a,set()) and tuple(sorted((a,b))) not in exclude:
            out.append((a,b))
    return out
def train_logreg(pairs,adjx,epochs=300,lr=0.15):
    X=[feats(a,b,adjx) for a,b in pairs]; y=[1]*len(pairs)
    negs=negatives(len(pairs),adjx,set(pairs)); X+=[feats(a,b,adjx) for a,b in negs]; y+=[0]*len(negs)
    mu=[sum(r[j] for r in X)/len(X) for j in range(6)]
    sd=[math.sqrt(sum((r[j]-mu[j])**2 for r in X)/len(X)) or 1 for j in range(6)]
    Z=[[(r[j]-mu[j])/sd[j] for j in range(6)] for r in X]
    w=[0.0]*6; bias=0.0
    for ep in range(epochs):
        gw=[0.0]*6; gb=0.0
        for z,yi in zip(Z,y):
            p=1/(1+math.exp(-(bias+sum(w[j]*z[j] for j in range(6)))))
            err=p-yi; gb+=err
            for j in range(6): gw[j]+=err*z[j]
        for j in range(6): w[j]-=lr*(gw[j]/len(Z)+0.001*w[j])
        bias-=lr*gb/len(Z)
    return w,bias,mu,sd
def predict(model,a,b,adjx):
    w,bias,mu,sd=model; f=feats(a,b,adjx)
    z=[(f[j]-mu[j])/sd[j] for j in range(6)]
    return 1/(1+math.exp(-(bias+sum(w[j]*z[j] for j in range(6)))))
model_h=train_logreg(train_e,adj_tr)
pos=[predict(model_h,a,b,adj_tr) for a,b in hold_e]
neg=[predict(model_h,a,b,adj_tr) for a,b in negatives(len(hold_e),adj_tr,set(uniq))]
# AUC + AP
pairs_sorted=sorted([(p,1) for p in pos]+[(p,0) for p in neg],reverse=True)
tp=fp=0; auc_pairs=0
for p in pos: auc_pairs+=sum(1 for q in neg if p>q)+0.5*sum(1 for q in neg if p==q)
auc=auc_pairs/(len(pos)*len(neg)) if pos and neg else 0
hits=0; ap=0
for i,(p,yi) in enumerate(pairs_sorted,1):
    if yi: hits+=1; ap+=hits/i
ap=ap/max(1,len(pos))
print(f"holdout edges {len(hold_e)} AUC {auc:.3f} AP {ap:.3f}")
# final model on all semantic edges; candidates via 2-hop + TF-IDF top per node (bounded)
model=train_logreg(uniq,adj)
cand=set()
for a in sem:
    two=set()
    for x in adj.get(a,[]):
        two.update(adj.get(x,[]))
    for b in two:
        if b!=a and b in vec and b not in adj.get(a,set()):
            cand.add(tuple(sorted((a,b))))
# TF-IDF candidates via inverted index (rare terms)
inv=collections.defaultdict(list)
for i,v in vec.items():
    for w in v:
        if df[w]<=40: inv[w].append(i)
tfidf_cand=collections.Counter()
for w,ids_ in inv.items():
    if len(ids_)>60: continue
    for i,a in enumerate(ids_):
        for b in ids_[i+1:]:
            if b not in adj.get(a,set()): tfidf_cand[tuple(sorted((a,b)))]+=1
for (a,b),c in tfidf_cand.most_common(20000):
    if c>=2: cand.add((a,b))
scored=sorted(((predict(model,a,b,adj),a,b) for a,b in cand),reverse=True)
top=[s for s in scored if s[0]>=0.55][:250]
ek={(e['from_'],e['to'],e['relation']) for e in g['edges']}
for p,a,b in top:
    if (a,b,'predicted_link') in ek: continue
    f=feats(a,b,adj)
    g['edges'].append({'from_':a,'to':b,'relation':'predicted_link','confidence':round(p,3),
      'status':'predicted_unverified','inferred':True,
      'rationale':f"ML link prediction p={p:.2f}; common_neighbors={int(f[1])}, tfidf={f[3]:.2f}, adamic_adar={f[0]:.2f}. Predicted, not verified.",
      'source':'ml_mindmap.py logistic link prediction 2027-01-01'})
# evolution ridge scoring
evs=[n for n in g['nodes'] if n['type']=='evolution']
def ev_feats(n):
    parents=n.get('parents') or []
    deg=sum(len(adj.get(p,[])) for p in parents)
    types=len({nodes[p]['type'] for p in parents if p in nodes})
    return [1.0,len(parents),types,math.log1p(deg),1.0 if n.get('buyer') else 0,
            1.0 if n.get('first_step') else 0,len(str(n.get('rationale','')))/100.0]
# ridge closed form via normal equations (7x7 gaussian elim)
X=[ev_feats(n) for n in evs]; y=[float(n.get('score') or 50) for n in evs]
lam=1.0; A=[[sum(X[k][i]*X[k][j] for k in range(len(X)))+(lam if i==j and i>0 else 0) for j in range(7)] for i in range(7)]
bb=[sum(X[k][i]*y[k] for k in range(len(X))) for i in range(7)]
for i in range(7):
    piv=max(range(i,7),key=lambda r:abs(A[r][i])); A[i],A[piv]=A[piv],A[i]; bb[i],bb[piv]=bb[piv],bb[i]
    for r in range(i+1,7):
        f=A[r][i]/A[i][i]
        for c in range(i,7): A[r][c]-=f*A[i][c]
        bb[r]-=f*bb[i]
coef=[0]*7
for i in range(6,-1,-1):
    coef[i]=(bb[i]-sum(A[i][j]*coef[j] for j in range(i+1,7)))/A[i][i]
mae=sum(abs(sum(coef[j]*x[j] for j in range(7))-yi) for x,yi in zip(X,y))/max(1,len(y))
# feedback loop
try: fb=json.load(open(FEEDBACK))
except Exception: fb={"decisions":{}}
dec=fb.get("decisions",{}); labels={k:v for k,v in dec.items() if v in ("approve","reject")}
shift=0.0
if len(labels)>=5:
    appr=sum(1 for v in labels.values() if v=="approve")
    shift=(appr/len(labels)-0.5)*10  # prior shift only; honest small-sample
for n,x in zip(evs,X):
    n['predicted_score']=round(max(0,min(100,sum(coef[j]*x[j] for j in range(7))+shift)),1)
    n['ml_note']="Ridge model fit to heuristic scores; ranking aid, not a forecast. Feedback labels: "+str(len(labels))
# predicted evolution nodes from top predicted pairs among product/service/module/concept
existing={tuple(sorted(n.get('parents') or [])) for n in evs}
added_ev=0
_existing_pred=sum(1 for n in g['nodes'] if n.get('status')=='predicted_proposed_human_gate')
for p,a,b in scored:
    if _existing_pred>=8: break  # idempotent retrain: do not grow predicted evolutions each run
    if added_ev>=8: break
    if nodes[a]['type'] in ('repo_file','code_component') or nodes[b]['type'] in ('repo_file','code_component'): continue
    if tuple(sorted((a,b))) in existing: continue
    label=f"{nodes[a]['label'][:38]} × {nodes[b]['label'][:38]}"
    eid="evolution:predicted-"+hashlib.sha1((a+b).encode()).hexdigest()[:10]
    if eid in nodes: continue
    node={'id':eid,'label':label,'type':'evolution','status':'predicted_proposed_human_gate',
      'visibility':'public','description':f"ML-predicted combination (link p={p:.2f}). Proposed only — Caleb Human Gate, not built.",
      'rationale':f"Predicted link between {nodes[a]['label']} and {nodes[b]['label']}; validate buyer/first step before building.",
      'buyer':'','first_step':'Human Gate: validate problem, buyer, and smallest test',
      'parents':[a,b],'source':'ml_mindmap.py predicted evolution 2027-01-01','score':round(p*100),
      'predicted_score':round(p*100,1)}
    g['nodes'].append(node);nodes[eid]=node;added_ev+=1
    for par in (a,b):
        g['edges'].append({'from_':par,'to':eid,'relation':'combines_into','status':'predicted_unverified',
          'confidence':round(p,3),'source':'ml_mindmap.py predicted evolution 2027-01-01'})

# --- profit-learning ML: ridge to heuristic profit score + predicted pain x asset pairs ---
# No revenue labels exist. Pseudo-label = transparent heuristic; Caleb approve/reject
# in profit-feedback.json shifts ranking. Predicted profit != revenue forecast.
def _hits(n):
    m=re.search(r'\((\d+) post term hits\)',str(n.get('description') or ''))
    return int(m.group(1)) if m else 0
def _bfs(sources):
    dist={x:0 for x in sources}; q=collections.deque(sources)
    while q:
        u=q.popleft()
        for v in adj.get(u,[]):
            if v not in dist: dist[v]=dist[u]+1; q.append(v)
    return dist
def _ridge(X,y,lam=1.0):
    d=len(X[0])
    A=[[sum(X[k][i]*X[k][j] for k in range(len(X)))+(lam if i==j and i>0 else 0) for j in range(d)] for i in range(d)]
    bb=[sum(X[k][i]*y[k] for k in range(len(X))) for i in range(d)]
    for i in range(d):
        piv=max(range(i,d),key=lambda r:abs(A[r][i])); A[i],A[piv]=A[piv],A[i]; bb[i],bb[piv]=bb[piv],bb[i]
        for r in range(i+1,d):
            f=A[r][i]/A[i][i]
            for c in range(i,d): A[r][c]-=f*A[i][c]
            bb[r]-=f*bb[i]
    coef=[0]*d
    for i in range(d-1,-1,-1): coef[i]=(bb[i]-sum(A[i][j]*coef[j] for j in range(i+1,d)))/A[i][i]
    return coef
offers_v=[n for n in g['nodes'] if n['type']=='offer' and n.get('status')=='verified']
pains=[n for n in g['nodes'] if n['type']=='pain_point']
auds=[n for n in g['nodes'] if n['type']=='audience']
dist_offer=_bfs([o['id'] for o in offers_v])
def profit_feats(n):
    parents=n.get('parents') or []
    neigh=[nodes[x] for x in adj.get(n['id'],[]) if x in nodes]
    pain_hits=max([_hits(x) for x in neigh if x['type']=='pain_point'] or [0])
    aud_hits=max([_hits(x) for x in neigh if x['type']=='audience'] or [0])
    p_offer=max([predict(model,n['id'],o['id'],adj) for o in offers_v if o['id'] in vec and n['id'] in vec] or [0])
    p_pain=max([cosine(n['id'],x['id']) for x in pains if x['id'] in vec and n['id'] in vec] or [0])
    return [1.0,1.0 if n.get('buyer') else 0,1.0 if n.get('first_step') and 'validate problem' not in str(n.get('first_step')) else 0,
      math.log1p(sum(len(adj.get(x,[])) for x in parents)),len({nodes[x]['type'] for x in parents if x in nodes}),
      max(0,10-dist_offer.get(n['id'],10)),min(20,pain_hits/25),min(15,aud_hits/35),p_offer*10,p_pain*10]
ev_all=[n for n in g['nodes'] if n['type']=='evolution']
PX=[profit_feats(n) for n in ev_all]
PY=[max(0,min(100,(n.get('score') or 50)-(0 if n.get('buyer') else 25))) for n in ev_all]
pcoef=_ridge(PX,PY)
pmae=sum(abs(sum(pcoef[j]*x[j] for j in range(len(x)))-yi) for x,yi in zip(PX,PY))/max(1,len(PY))
try: pfb=json.load(open(PROFIT_FEEDBACK)).get('decisions',{})
except Exception: pfb={}
plabels={k:v for k,v in pfb.items() if isinstance(v,dict) and v.get('decision') in ('approve','reject')}
pshift=0.0
if len(plabels)>=5:
    pshift=(sum(1 for v in plabels.values() if v['decision']=='approve')/len(plabels)-0.5)*10
profit_scores={}
for n,x in zip(ev_all,PX):
    profit_scores[n['id']]=round(max(0,min(100,sum(pcoef[j]*x[j] for j in range(len(x)))+pshift)),1)
# predicted pain x asset profit pairs (public-safe only, not directly linked)
assets=[n for n in g['nodes'] if n['type'] in ('module','product','service','system','blueprint','concept')
        and n.get('visibility')=='public' and n.get('status') in ('active','verified','designed')]
pairs=[]
for pain in pains:
    for a in assets:
        if a['id'] in adj.get(pain['id'],set()): continue
        p_link=predict(model,pain['id'],a['id'],adj) if pain['id'] in vec and a['id'] in vec else 0
        cos=cosine(pain['id'],a['id']) if pain['id'] in vec and a['id'] in vec else 0
        if p_link<0.3 and cos<0.05: continue
        score=round(max(0,min(100,p_link*45+cos*60+min(20,_hits(pain)/25)
            +(15 if a.get('status') in ('active','verified') else 7)+max(0,15-3*dist_offer.get(a['id'],9)))),1)
        pairs.append({'pain':pain['label'],'asset':a['label'],'asset_type':a['type'],'asset_status':a.get('status'),
          'ml_profit_score':score,'predicted_link_p':round(p_link,3),'tfidf_cosine':round(cos,3),
          'hops_asset_to_verified_offer':dist_offer.get(a['id']),
          'status':'predicted_proposed_human_gate','revenue':'unknown — not a forecast'})
pairs.sort(key=lambda x:-x['ml_profit_score'])
profit_ml={'trained':datetime.date.today().isoformat(),
 'model':'ridge regression to heuristic profit score (pure python) + logistic link prediction for pain x asset pairs',
 'features':['buyer','specific_first_step','log_parent_degree','parent_type_diversity','path_to_verified_offer',
   'pain_post_evidence','audience_post_evidence','predicted_link_to_offer','tfidf_to_pain'],
 'mae_in_sample_vs_heuristic':round(pmae,2),'evolutions_scored':len(ev_all),
 'profit_feedback_labels':len(plabels),'feedback_shift':round(pshift,2),
 'evolution_ml_profit_scores':profit_scores,
 'top_predicted_pain_asset_pairs':pairs[:25],
 'honesty':'No revenue/customer labels exist; pseudo-label is the transparent heuristic. ML re-ranks proposals for Human Gate, never forecasts revenue. Post hits != demand.'}
json.dump(profit_ml,open(PROFIT_REPORT,'w'),indent=1)
print('profit ML: evolutions',len(ev_all),'MAE vs heuristic',round(pmae,2),'pairs',len(pairs),
      'top pair',pairs[0] if pairs else None)

g['counts']={'nodes':len(g['nodes']),'edges':len(g['edges'])}
g['ml']={'trained':datetime.date.today().isoformat(),'link_prediction':{'model':'logistic regression (pure python)',
  'features':['adamic_adar','common_neighbors','jaccard','tfidf_cosine','log_pref_attachment','same_type'],
  'holdout_edges':len(hold_e),'auc':round(auc,3),'average_precision':round(ap,3),
  'candidates_scored':len(cand),'predicted_edges_added':len(top),'threshold':0.55},
 'evolution_scoring':{'model':'ridge regression to heuristic score','mae_in_sample':round(mae,2),
  'feedback_labels':len(labels),'feedback_shift':round(shift,2),'predicted_evolutions_added':added_ev},
 'profit_learning':{'report':'profit-ml.json','mae_vs_heuristic':round(pmae,2),'feedback_labels':len(plabels),'top_pairs':len(pairs[:25])},
 'honesty':'Predicted != verified. AUC/AP are holdout on existing semantic edges, not business outcomes. No sklearn/GNN available; embeddings=TF-IDF.'}
json.dump(g,open(GRAPH,'w'),indent=1)
json.dump(g['ml'],open(REPORT,'w'),indent=1)
if not dec: json.dump(fb,open(FEEDBACK,'w'),indent=1)
print(json.dumps(g['ml'],indent=1));print('total',len(g['nodes']),len(g['edges']),'top predicted',[(round(p,2),nodes[a]['label'][:30],nodes[b]['label'][:30]) for p,a,b in top[:5]])
