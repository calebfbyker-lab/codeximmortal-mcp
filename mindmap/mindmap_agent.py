#!/usr/bin/env python3
"""CodexImmortal mindmap agent API. CLI + importable Python.

Examples:
  python3 mindmap_agent.py stats
  python3 mindmap_agent.py search "evidence passport"
  python3 mindmap_agent.py neighbors CI-001 --depth 2
  python3 mindmap_agent.py path CI-001 "RevenueOS"
  python3 mindmap_agent.py evolutions
  python3 mindmap_agent.py conflicts
  python3 mindmap_agent.py communities
  python3 mindmap_agent.py orphans
  python3 mindmap_agent.py gaps
  python3 mindmap_agent.py tours
  python3 mindmap_agent.py score "Quote Recovery"
  python3 mindmap_agent.py propose "New Thing" --parents CI-001 "RevenueOS" --buyer Owners --first-step "Map it" [--write]
  python3 mindmap_agent.py tasks --limit 20
  python3 mindmap_agent.py profit-learn
  python3 mindmap_agent.py profit --limit 10
  python3 mindmap_agent.py profit-feedback profit:<id> approve|reject|later --reason "..."
All output JSON (agent-first). Node refs: exact id, label, or unique substring.
Rules: private repos are internal-only (no URLs/details in output beyond label/type);
inferred edges are labeled inferred_unverified; evolutions are proposed_human_gate,
never claimed built; conflicts go to Caleb's Human Gate, never auto-resolved.
"""
import json, os, sys, collections, argparse, hashlib, re
HERE = os.path.dirname(os.path.abspath(__file__))
GRAPH = os.path.join(HERE, "graph.json")

class Mindmap:
    def __init__(self, path=GRAPH):
        g = json.load(open(path))
        self.nodes = g["nodes"]; self.edges = g["edges"]
        self.conflicts = g.get("conflicts", [])
        self.by_id = {n["id"]: n for n in self.nodes}
        self.adj = collections.defaultdict(list)
        for e in self.edges:
            self.adj[e["from_"]].append((e["to"], e))
            self.adj[e["to"]].append((e["from_"], e))
    def _pub(self, n):
        out = {k: n.get(k) for k in ("id","label","type","status","description","date","platform","layer","maturity","aliases","first_seen","last_seen","rationale","buyer","first_step","parents","score","scores","mention_count") if n.get(k) is not None}
        out["degree"] = len(self.adj[n["id"]])
        if n.get("visibility") == "public" and n.get("url"): out["url"] = n["url"]
        if n.get("visibility") != "public": out["visibility"] = "internal"
        return out
    def resolve(self, ref):
        if ref in self.by_id: return ref
        low = ref.lower()
        exact = [n["id"] for n in self.nodes if n["label"].lower() == low]
        if len(exact) == 1: return exact[0]
        hits = [n for n in self.nodes if low in n["label"].lower() or low in n["id"].lower()
                or any(low in a.lower() for a in (n.get("aliases") or []))]
        if not hits: raise KeyError(f"no node matches {ref!r}")
        hits.sort(key=lambda n: -len(self.adj[n["id"]]))
        return hits[0]["id"]
    def search(self, q, limit=20):
        low = q.lower()
        hits = [n for n in self.nodes if low in n["label"].lower() or low in n["id"].lower()
                or low in (n.get("description") or "").lower()
                or any(low in a.lower() for a in (n.get("aliases") or []))]
        hits.sort(key=lambda n: -len(self.adj[n["id"]]))
        return {"query": q, "count": len(hits), "results": [self._pub(n) for n in hits[:limit]]}
    def neighbors(self, ref, depth=1, limit=100):
        start = self.resolve(ref); seen = {start: 0}; frontier = [start]; rels = []
        for d in range(1, depth + 1):
            nxt = []
            for u in frontier:
                for v, e in self.adj[u]:
                    rels.append({"from": u, "to": v, "relation": e["relation"],
                                 "status": e.get("status"), "confidence": e.get("confidence")})
                    if v not in seen: seen[v] = d; nxt.append(v)
            frontier = nxt
        nodes = [dict(self._pub(self.by_id[i]), hop=h) for i, h in sorted(seen.items(), key=lambda kv: kv[1])]
        return {"root": self._pub(self.by_id[start]), "depth": depth,
                "node_count": len(nodes), "nodes": nodes[:limit], "edges": rels[:limit * 3]}
    def path(self, a, b):
        start, goal = self.resolve(a), self.resolve(b)
        prev = {start: None}; q = collections.deque([start])
        while q:
            u = q.popleft()
            if u == goal: break
            for v, e in self.adj[u]:
                if v not in prev: prev[v] = (u, e["relation"]); q.append(v)
        if goal not in prev:
            return {"from": a, "to": b, "found": False,
                    "note": "no recorded path — structural gap, candidate evolution/bridge for Human Gate"}
        steps = []; cur = goal
        while cur is not None:
            steps.append(cur); cur = prev[cur][0] if prev[cur] else None
        steps.reverse()
        return {"found": True, "hops": len(steps) - 1,
                "path": [self._pub(self.by_id[i]) for i in steps],
                "relations": [prev[steps[i + 1]][1] for i in range(len(steps) - 1)]}
    def evolutions(self):
        ev = [n for n in self.nodes if n["type"] == "evolution"]
        return {"count": len(ev), "status": "proposed_human_gate — none claimed built",
                "evolutions": [dict(self._pub(n),
                    parents=[self.by_id[p]["label"] for p in (n.get("parents") or []) if p in self.by_id])
                    for n in ev]}
    def conflicts_list(self):
        return {"count": len(self.conflicts), "rule": "Human Gate — never auto-resolve",
                "conflicts": self.conflicts}
    def communities(self):
        # Louvain, same as galaxy builder
        idx = {n["id"]: i for i, n in enumerate(self.nodes)}
        deg = [len(self.adj[n["id"]]) for n in self.nodes]
        adjw = [collections.Counter() for _ in self.nodes]
        for e in self.edges:
            a, b = idx[e["from_"]], idx[e["to"]]
            if a != b: adjw[a][b] += 1; adjw[b][a] += 1
        m2 = sum(deg) or 1; comm = list(range(len(self.nodes))); tot = deg[:]
        for _ in range(25):
            moved = 0
            for i in sorted(range(len(self.nodes)), key=lambda x: -deg[x]):
                if not deg[i]: continue
                ci = comm[i]; w = collections.Counter()
                for j, wt in adjw[i].items(): w[comm[j]] += wt
                tot[ci] -= deg[i]; best, bg = ci, w.get(ci, 0) - tot[ci] * deg[i] / m2
                for c, wt in w.items():
                    if c != ci and wt - tot[c] * deg[i] / m2 > bg + 1e-9:
                        bg, best = wt - tot[c] * deg[i] / m2, c
                comm[i] = best; tot[best] += deg[i]; moved += best != ci
            if not moved: break
        groups = collections.defaultdict(list)
        for i, c in enumerate(comm):
            if deg[i]: groups[c].append(i)
        out = []
        for members in sorted(groups.values(), key=len, reverse=True):
            if len(members) < 5: continue
            hub = max(members, key=lambda i: deg[i])
            types = collections.Counter(self.nodes[i]["type"] for i in members)
            out.append({"name": self.nodes[hub]["label"], "size": len(members),
                        "hub": self.nodes[hub]["id"], "top_types": dict(types.most_common(5))})
        return {"count": len(out), "communities": out}
    def orphans(self):
        o = [n for n in self.nodes if not self.adj[n["id"]]]
        return {"count": len(o), "note": "no recorded edge yet — harvest targets",
                "by_type": dict(collections.Counter(n["type"] for n in o)),
                "orphans": [self._pub(n) for n in o[:200]]}

    def score_evolution(self, ref):
        nid=self.resolve(ref); n=self.by_id[nid]
        if n["type"]!="evolution": return {"error":"not an evolution node","node":self._pub(n)}
        return {"node":self._pub(n),"score":n.get("score"),"scores":n.get("scores"),
                "rule":"heuristic Human Gate ranking, not a forecast; proposed, never claimed built"}
    def propose_evolution(self,label,parents,buyer="",first_step="",rationale="",write=False):
        parent_ids=[self.resolve(x) for x in parents]
        slug="".join(c if c.isalnum() else "-" for c in label.lower()).strip("-")
        while "--" in slug: slug=slug.replace("--","-")
        node={"id":f"evolution:{slug}","label":label,"type":"evolution","status":"proposed_human_gate",
              "visibility":"public","description":rationale or f"Proposed combination of {', '.join(parents)}.",
              "rationale":rationale,"buyer":buyer,"first_step":first_step,"parents":parent_ids,
              "source":{"harvest":"mindmap_agent propose_evolution"}}
        # heuristic score mirroring expand_mindmap_v5
        evidence=min(30,sum(len(self.adj[x]) for x in parent_ids)/8)
        node["score"]=max(0,min(100,round(evidence+(25 if buyer else 12)+(20 if first_step else 8)+(15 if rationale else 6))))
        node["scores"]={"evidence":round(evidence),"note":"heuristic, not a forecast"}
        if write:
            g=json.load(open(GRAPH))
            if any(n["id"]==node["id"] for n in g["nodes"]): return {"written":False,"reason":"already exists","node":node}
            g["nodes"].append(node)
            for pid in parent_ids: g["edges"].append({"from_":pid,"to":node["id"],"relation":"combines_into","source":"mindmap_agent propose_evolution"})
            json.dump(g,open(GRAPH,"w"),indent=1,ensure_ascii=False)
        return {"written":write,"status":"proposed_human_gate — Caleb approves before anything is built","node":node}
    def gaps(self,limit=40):
        low=[n for n in self.nodes if len(self.adj[n["id"]])<=1 and n["type"] not in ("image","document","video")]
        return {"low_connection_count":len(low),"conflicts":len(self.conflicts),
                "evolutions":sum(1 for n in self.nodes if n["type"]=="evolution"),
                "note":"gaps are harvest/evolution targets, not failures",
                "gaps":[self._pub(n) for n in low[:limit]]}
    def tours(self):
        return {"tours":[
          {"name":"Owner tour: leak to profit","stops":["Slow follow-up loses quotes","Quote Recovery System","Diagnostic $495","Pilot $2,500"]},
          {"name":"Defense tour: proof to gate","stops":["Actions you cannot prove","Receipt for every move","U.S. defense contractors","Evidence Passport Verification API"]},
          {"name":"Builder tour: code to product","stops":["codeximmortal-mcp","MCP Listing Trust Score","Code-to-Product Map"]},
          {"name":"Memory tour: turnover to system","stops":["Memory lives in one employee","Turnover-Proof Memory Service","Managed Operations $500/mo"]}]}
    def tasks(self,limit=20):
        ev=sorted([n for n in self.nodes if n["type"]=="evolution"],key=lambda n:-(n.get("score") or 0))
        out=[{"task":f"Human Gate review: {n['label']} (score {n.get('score')})","first_step":n.get("first_step"),
              "buyer":n.get("buyer"),"status":"proposed_human_gate"} for n in ev[:limit]]
        out += [{"task":f"Resolve conflict: {c.get('topic') or c.get('label') or str(c)[:80]}","status":"human_gate"}
                for c in self.conflicts[:5]]
        return {"count":len(out),"rule":"agents propose, Caleb approves; no task claims built status","tasks":out}

    # --- research workflow (posts -> blueprint/code candidates -> Human Gate) ---
    def research(self, ref, limit=30):
        nid=self.resolve(ref); n=self.by_id[nid]
        posts=[]; related=[]
        for v,e in self.adj[nid]:
            vn=self.by_id[v]
            if vn["type"]=="social_post": posts.append(dict(self._pub(vn),relation=e["relation"]))
            else: related.append(dict(self._pub(vn),relation=e["relation"],confidence=e.get("confidence")))
        # text search posts mentioning label terms
        terms=[w for w in re.findall(r'[a-z]{4,}',n["label"].lower())][:4]
        seen={x["id"] for x in posts}
        for m in self.nodes:
            if m["type"]=="social_post" and m["id"] not in seen:
                hay=(m["label"]+" "+str(m.get("description",""))).lower()
                if terms and all(t in hay for t in terms[:2]):
                    posts.append(dict(self._pub(m),relation="text_mention_unverified")); seen.add(m["id"])
        posts.sort(key=lambda x:str(x.get("date") or x.get("first_seen") or ""))
        return {"entity":self._pub(n),"post_count":len(posts),"posts":posts[:limit],
          "related":sorted(related,key=lambda x:-x["degree"])[:limit],
          "workflow":"research -> blueprint_candidates -> propose_addition (dry-run) -> Caleb Human Gate -> write to curated/graph"}
    def blueprint_candidates(self, ref, limit=20):
        r=self.research(ref,limit=100); out=[]
        for x in r["related"]:
            if x["type"] in ("blueprint","concept","system","code","code_component","module","product","service"):
                out.append(dict(x,candidate_for=["blueprint","code","module","repo_issue"],
                  provenance="graph edge "+str(x.get("relation"))))
        for post in r["posts"][:20]:
            out.append({"from_post":post["id"],"label":post["label"],"date":post.get("date"),
              "candidate_for":["extract concept/blueprint/service wording"],
              "provenance":"social post node; verify exact text at permalink before reuse"})
        return {"entity":r["entity"]["label"],"candidates":out[:limit],
          "rule":"candidates only — status designed/mentioned unless verified in code/site; Human Gate before adding to ecosystem"}
    def propose_addition(self,label,kind,parents,provenance,description="",write=False):
        parent_ids=[self.resolve(x) for x in parents]
        slug=re.sub(r'[^a-z0-9]+','-',label.lower()).strip('-')
        node={"id":f"{kind}:{slug}","label":label,"type":kind,"status":"proposed_human_gate",
          "visibility":"public","description":description,"parents":parent_ids,
          "source":"research workflow proposal; provenance: "+provenance}
        if write:
            return {"written":False,"reason":"write requires Caleb approval recorded in feedback.json; use curated.json inbox",
                    "node":node,"status":"proposed_human_gate"}
        return {"written":False,"status":"proposed_human_gate — dry-run","node":node,
                "next":"Caleb approve -> add via curated.json -> rebuild -> receipt"}
    def predicted(self,limit=30):
        pe=[e for e in self.edges if e["relation"]=="predicted_link"]
        pe.sort(key=lambda e:-(e.get("confidence") or 0))
        return {"count":len(pe),"status":"predicted_unverified — ML, not fact",
          "edges":[{"from":self.by_id[e["from_"]]["label"],"to":self.by_id[e["to"]]["label"],
                    "confidence":e.get("confidence"),"rationale":e.get("rationale")} for e in pe[:limit]]}
    def temporal(self,as_of):
        dated=[n for n in self.nodes if str(n.get("date") or n.get("first_seen") or "")[:10] and str(n.get("date") or n.get("first_seen"))[:10]<=as_of]
        return {"as_of":as_of,"dated_nodes_by_then":len(dated),
          "by_type":dict(collections.Counter(n["type"] for n in dated).most_common(15)),
          "note":"temporal view uses date/first_seen where present; undated nodes excluded, not assumed absent"}
    def simulate(self,remove=None,add_edge=None):
        removed=self.resolve(remove) if remove else None
        deg=collections.Counter()
        for e in self.edges:
            if removed and removed in (e["from_"],e["to"]): continue
            deg[e["from_"]]+=1;deg[e["to"]]+=1
        orphans=sum(1 for n in self.nodes if n["id"]!=removed and deg[n["id"]]==0)
        out={"remove":self.by_id[removed]["label"] if removed else None,
             "orphans_after":orphans,"note":"what-if only; graph unchanged"}
        if add_edge:
            a,b=[self.resolve(x) for x in add_edge]
            out["add_edge"]=[self.by_id[a]["label"],self.by_id[b]["label"]]
            out["path_before"]=self.path(a,b).get("hops")
            out["path_after"]=1
        return out
    def provenance(self,ref):
        nid=self.resolve(ref);n=self.by_id[nid]
        payload=json.dumps({k:n.get(k) for k in ("id","label","type","status","source")},sort_keys=True,default=str)
        return {"node":self._pub(n),"source":n.get("source"),
          "receipt_sha256":hashlib.sha256(payload.encode()).hexdigest(),
          "note":"hash of id/label/type/status/source — receipt for provenance, not a signature or certification"}
    def feedback(self,ref,decision):
        if decision not in ("approve","reject","later"): return {"error":"decision must be approve|reject|later"}
        nid=self.resolve(ref); path=os.path.join(HERE,"feedback.json")
        try: fb=json.load(open(path))
        except Exception: fb={"decisions":{}}
        fb["decisions"][nid]=decision; json.dump(fb,open(path,"w"),indent=1)
        return {"recorded":nid,"decision":decision,"labels":len(fb["decisions"]),
                "next":"ml_mindmap.py retrain uses labels (prior shift at >=5 approve/reject)"}
    # --- profit-learning protocol (propose only; Human Gate; see PROFIT-LEARNING-PROTOCOL.md) ---
    def _hits(self,n):
        m=re.search(r'\((\d+) post term hits\)',str(n.get("description") or ""))
        return int(m.group(1)) if m else 0
    def _distances(self,sources):
        dist={s:0 for s in sources}; q=collections.deque(sources)
        while q:
            u=q.popleft()
            for v,e in self.adj[u]:
                if v not in dist: dist[v]=dist[u]+1; q.append(v)
        return dist
    def _pricing_conflicts(self):
        keys=("price","pricing","$","ladder","managed","revenueos","diagnostic","pilot","starter","blueprint","offer","retainer")
        return [c for c in self.conflicts if any(k in str(c).lower() for k in keys)]
    def _profit_feedback_data(self):
        path=os.path.join(HERE,"profit-feedback.json")
        try: return json.load(open(path))
        except Exception: return {"decisions":{}}
    def profit_learn(self):
        offers=[n for n in self.nodes if n["type"]=="offer"]
        pains=sorted([n for n in self.nodes if n["type"]=="pain_point"],key=lambda n:-self._hits(n))
        auds=sorted([n for n in self.nodes if n["type"]=="audience"],key=lambda n:-self._hits(n))
        evs=sorted([n for n in self.nodes if n["type"]=="evolution"],key=lambda n:-(n.get("score") or 0))
        fb=self._profit_feedback_data()["decisions"]
        return {"protocol":"PROFIT-LEARNING-PROTOCOL.md","mode":"learn -> propose -> Caleb Human Gate -> feedback -> re-rank",
          "hard_rules":["propose only: no auto-post, auto-sell, auto-DM, auto-price, auto-build",
            "no invented customers, revenue, conversion, or forecasts; revenue is unknown until Caleb records it",
            "prices only as graph labels; pricing conflicts flagged, never resolved by agent",
            "verified != designed != mentioned; Provisional/Planned = blueprint language",
            "private/internal nodes never in public proposals"],
          "offers":[{"label":n["label"],"status":n.get("status")} for n in offers],
          "pricing_conflicts_flagged":self._pricing_conflicts(),
          "pains_ranked_by_post_evidence":[{"label":n["label"],"post_term_hits":self._hits(n),"status":n.get("status")} for n in pains],
          "audiences_ranked_by_post_evidence":[{"label":n["label"],"post_term_hits":self._hits(n),"status":n.get("status")} for n in auds],
          "top_evolutions":[{"label":n["label"],"score":n.get("score"),"buyer":n.get("buyer")} for n in evs[:15]],
          "feedback_labels":len(fb),"feedback_active":len(fb)>=5,
          "note":"post_term_hits = how much Caleb's own posts mention it, NOT market demand or revenue"}
    def _profit_ml(self):
        try: return json.load(open(os.path.join(HERE,"profit-ml.json")))
        except Exception: return {}
    def profit(self,limit=10):
        verified_offers=[n for n in self.nodes if n["type"]=="offer" and n.get("status")=="verified"]
        dist_money=self._distances([n["id"] for n in verified_offers])
        pains=[n for n in self.nodes if n["type"]=="pain_point"]
        auds=[n for n in self.nodes if n["type"]=="audience"]
        fb=self._profit_feedback_data()["decisions"]
        def nearest(nid,cands,ev=None):
            d=self._distances([nid])
            text=((ev.get("buyer") or "")+" "+(ev.get("description") or "")+" "+ev["label"]).lower() if ev else ""
            def rank(x):
                words=[w for w in re.findall(r'[a-z]{4,}',x["label"].lower())]
                overlap=sum(1 for w in words if w in text)
                return (overlap*10 - d.get(x["id"],99) + min(2,self._hits(x)/250))
            c=max(cands,key=rank); return c,d.get(c["id"],999)
        def fb_adjust(features):
            adj=0; why=[]
            for pid,rec in fb.items():
                if not isinstance(rec,dict): continue
                overlap=len(set(features)&set(rec.get("features") or []))
                if overlap and rec.get("decision")=="approve": adj+=min(8,2*overlap); why.append(f"+approved-pattern:{pid}")
                if overlap and rec.get("decision")=="reject": adj-=min(12,3*overlap); why.append(f"-rejected-pattern:{pid}")
            return adj,why
        out=[]
        for ev in [n for n in self.nodes if n["type"]=="evolution"]:
            pain,pd=nearest(ev["id"],pains,ev); aud,ad=nearest(ev["id"],auds,ev)
            path=self.path(ev["id"],min(verified_offers,key=lambda o:self._distances([ev["id"]]).get(o["id"],999))["id"])
            features=[ev["id"],pain["id"],aud["id"]]+[x["id"] for x in path.get("path",[])]
            adj,why=fb_adjust(features)
            trivial=0
            if not ev.get("buyer"): trivial-=25
            if "validate problem" in str(ev.get("first_step") or ""): trivial-=25
            score=round(max(0,min(100,(ev.get("score") or 50)*0.45
                +min(20,self._hits(pain)/25)+min(15,self._hits(aud)/35)
                +max(0,15-2*dist_money.get(ev["id"],9))+trivial+adj)))
            slug=re.sub(r'[^a-z0-9]+','-',ev["label"].lower()).strip('-')
            out.append({"id":f"profit:{slug}","status":"proposed_human_gate","score":score,
              "score_note":"heuristic ranking only, not a revenue forecast",
              "action":f"Draft (do not publish/sell) a one-page offer test: {ev['label']} for {aud['label']} suffering '{pain['label']}', routed via path-to-money below.",
              "evolution":ev["label"],"buyer_hypothesis":ev.get("buyer") or aud["label"],
              "audience":aud["label"],"audience_post_hits":self._hits(aud),
              "pain":pain["label"],"pain_post_hits":self._hits(pain),
              "path_to_money":[x["label"] for x in path.get("path",[])],
              "first_step_human_gated":ev.get("first_step") or "Caleb validates problem, buyer, smallest test",
              "proof_needed_before_any_claim":["Caleb approval","real buyer conversation recorded by Caleb","delivery status verified in code/site, not posts alone"],
              "pricing_flag":"use only graph offer labels; pricing conflicts unresolved — Caleb picks ladder",
              "revenue":"unknown — none recorded in graph; do not estimate",
              "feedback_adjustment":adj,"feedback_reasons":why,"features":features,
              "ml_profit_score":self._profit_ml().get("evolution_ml_profit_scores",{}).get(ev["id"]),
              "ml_note":"ridge ML re-ranking aid (profit-ml.json); not a revenue forecast"})
        out.sort(key=lambda x:-x["score"])
        return {"count":len(out),"showing":min(limit,len(out)),"status":"proposed_human_gate — nothing posted, sold, or built",
          "pricing_conflicts_flagged":len(self._pricing_conflicts()),
          "feedback_labels":len(fb),"proposals":out[:limit]}
    def profit_feedback(self,ref,decision,reason=""):
        if decision not in ("approve","reject","later"): return {"error":"decision must be approve|reject|later"}
        match=[p for p in self.profit(limit=100)["proposals"] if p["id"]==ref] or [{"features":c["features"],"evolution":c["combo"]["asset"]} for c in self.profit_combos(limit=50)["combos"] if c["id"]==ref]
        path=os.path.join(HERE,"profit-feedback.json"); fb=self._profit_feedback_data()
        fb["decisions"][ref]={"decision":decision,"reason":reason,
          "features":match[0]["features"] if match else [],
          "label":match[0]["evolution"] if match else ref}
        json.dump(fb,open(path,"w"),indent=1)
        return {"recorded":ref,"decision":decision,"labels":len(fb["decisions"]),
          "learning":"future profit rankings boost approved patterns, penalize rejected ones; active from first label, stronger at >=5",
          "next":"approved still requires Caleb go-ahead before any post/sell/build"}

    def _community_map(self):
        idx={n["id"]:i for i,n in enumerate(self.nodes)}
        deg=[len(self.adj[n["id"]]) for n in self.nodes]
        adjw=[collections.Counter() for _ in self.nodes]
        for e in self.edges:
            a,b=idx[e["from_"]],idx[e["to"]]
            if a!=b: adjw[a][b]+=1; adjw[b][a]+=1
        m2=sum(deg) or 1; comm=list(range(len(self.nodes))); tot=deg[:]
        for _ in range(25):
            moved=0
            for i in sorted(range(len(self.nodes)),key=lambda x:-deg[x]):
                if not deg[i]: continue
                ci=comm[i]; w=collections.Counter()
                for j,wt in adjw[i].items(): w[comm[j]]+=wt
                tot[ci]-=deg[i]; best,bg=ci,w.get(ci,0)-tot[ci]*deg[i]/m2
                for c,wt in w.items():
                    if c!=ci and wt-tot[c]*deg[i]/m2>bg+1e-9: bg,best=wt-tot[c]*deg[i]/m2,c
                comm[i]=best; tot[best]+=deg[i]; moved+=best!=ci
            if not moved: break
        hubs={}
        for i,c in enumerate(comm):
            if c not in hubs or deg[i]>deg[hubs[c]]: hubs[c]=i
        return {self.nodes[i]["id"]:(comm[i],
            self.nodes[hubs[comm[i]]]["label"] if self.nodes[hubs[comm[i]]].get("visibility")=="public" else "internal district")
            for i in range(len(self.nodes))}
    def profit_combos(self,limit=10):
        """Non-obvious pain+bridge+module/product+audience+offer combos across communities."""
        comm=self._community_map()
        pains=[n for n in self.nodes if n["type"]=="pain_point"]
        auds=[n for n in self.nodes if n["type"]=="audience"]
        offers=[n for n in self.nodes if n["type"]=="offer" and n.get("status")=="verified"]
        dist_offer=self._distances([o["id"] for o in offers])
        assets=[n for n in self.nodes if n["type"] in ("module","product","service","system","blueprint","concept")
                and n.get("visibility")=="public"
                and n.get("status") in ("active","verified","designed")]
        fb=self._profit_feedback_data()["decisions"]
        out=[]
        for pain in pains:
            dist=self._distances([pain["id"]])
            for a in assets:
                d=dist.get(a["id"],99)
                if d<2 or d>5: continue  # non-obvious: not directly linked, still reachable
                if comm[pain["id"]][0]==comm[a["id"]][0]: continue  # cross-community only
                path=self.path(pain["id"],a["id"])["path"]
                bridges=[x for x in path[1:-1] if x["type"] not in ("social_post","document","image","video","org","website","platform","channel") and x["degree"]<=200]
                if not bridges: continue
                bridge=min(bridges,key=lambda x:x["degree"])  # specific bridge, not mega-hub
                if self.by_id[bridge["id"]].get("visibility")!="public": continue
                # audience: keyword overlap with asset+pain, else nearest
                text=(a["label"]+" "+str(a.get("description") or "")+" "+pain["label"]).lower()
                aud=max(auds,key=lambda x:sum(1 for w in re.findall(r'[a-z]{4,}',x["label"].lower()) if w in text)*10+min(2,self._hits(x)/250))
                offer=min(offers,key=lambda o:self._distances([a["id"]]).get(o["id"],99)) if False else None
                # nearest verified offer by precomputed reverse distance from asset via BFS once per kept combo is costly; use dist_offer on asset
                offer_path=self.path(a["id"],min(offers,key=lambda o:abs(dist_offer.get(a["id"],99)))["id"]) if dist_offer.get(a["id"],99)<9 else {"path":[]}
                # simpler: path to closest offer by BFS from asset only for top candidates later; approximate with dist_offer
                PAIN_TERMS={"actions-you-cannot-prove":["proof","prove","attest","audit","receipt","verif","trust","evidence"],
                 "pilot-purgatory":["pilot","deploy","evaluat","readiness","workflow"],
                 "memory-lives-in-one-employee":["memory","knowledge","graph","recall","continuity"],
                 "agent-cost-bleed":["cost","margin","profit","spend","budget","ceiling"],
                 "blind-competitor-pricing":["pricing","price","competitor","market","margin"],
                 "slow-follow-up-loses-quotes":["quote","follow","revenue","lead","sales"],
                 "audit-and-compliance-burden":["audit","compliance","evidence","receipt","govern"],
                 "harvest-now-decrypt-later-exposure":["quantum","pqc","encrypt","ml-kem","ml-dsa","shard"],
                 "missed-rfps-and-contract-signals":["rfp","contract","signal","bid","procurement"],
                 "ungoverned-agent-failure":["govern","approval","gate","policy","control"]}
                terms=PAIN_TERMS.get(pain["id"].split(":")[-1],[])
                asset_text=(a["label"]+" "+str(a.get("description") or "")+" "+str(a.get("layer") or "")).lower()
                sem_words={t for t in terms if t in asset_text}
                if not sem_words: continue  # require real semantic fit, not just graph proximity
                semantic=min(15,5*len(sem_words))
                novelty=min(25,d*6+ (10 if comm[bridge["id"]][0] not in (comm[pain["id"]][0],comm[a["id"]][0]) else 4))
                evidence=min(20,self._hits(pain)/25)+min(10,self._hits(aud)/50)
                status_pts=15 if a.get("status") in ("active","verified") else 7
                money=max(0,20-3*dist_offer.get(a["id"],9))
                bridge_pts=min(10,bridge["degree"]/30)
                features=[pain["id"],a["id"],aud["id"],bridge["id"]]
                adj=0
                for rec in fb.values():
                    if isinstance(rec,dict):
                        ov=len(set(features)&set(rec.get("features") or []))
                        if rec.get("decision")=="approve": adj+=min(8,2*ov)
                        if rec.get("decision")=="reject": adj-=min(12,3*ov)
                score=round(max(0,min(100,novelty+evidence+status_pts+money+bridge_pts+semantic+adj)))
                slug=re.sub(r'[^a-z0-9]+','-',(pain["label"]+"-"+a["label"]).lower()).strip('-')[:70]
                out.append({"id":f"profit-combo:{slug}","status":"proposed_human_gate","score":score,
                  "score_note":"heuristic novelty+evidence+path ranking, not a revenue forecast",
                  "combo":{"pain":pain["label"],"bridge":bridge["label"],"asset":a["label"],
                    "asset_type":a["type"],"asset_status":a.get("status"),"audience_hypothesis":aud["label"]},
                  "communities":{"pain":comm[pain["id"]][1],"asset":comm[a["id"]][1],"bridge":comm[bridge["id"]][1]},
                  "graph_path_pain_to_asset":[x["label"] for x in path],
                  "hops_pain_to_asset":d,"semantic_overlap_words":sorted(sem_words),"hops_asset_to_verified_offer":dist_offer.get(a["id"]),
                  "why_nonobvious":f"No direct pain-asset link ({d} hops, different communities); connection runs through '{bridge['label']}', which a human scanning either district alone would likely miss.",
                  "why_it_might_make_money_hypothesis":f"If {aud['label']} feel '{pain['label']}', '{a['label']}' ({a.get('status')}) packaged into the nearest verified offer is a testable route — hypothesis only, no customer/revenue recorded.",
                  "first_test_human_gated":"Draft one-page pain->asset->offer test + 3 buyer questions for Caleb; no post/sell/outreach without go-ahead.",
                  "proof_needed":["Caleb approval","asset delivery status verified in code/site","real buyer conversation recorded by Caleb"],
                  "pricing_flag":"verified-offer labels only; pricing conflicts unresolved — Caleb picks ladder",
                  "revenue":"unknown — do not estimate","feedback_adjustment":adj,"features":features,
                  "ml_pair":next((x for x in self._profit_ml().get("top_predicted_pain_asset_pairs",[]) if x["pain"]==pain["label"] and x["asset"]==a["label"]),None)})
        out.sort(key=lambda x:-x["score"])
        # dedupe same asset+pain, cap per pain for diversity
        seen=set(); per=collections.Counter(); per_asset=collections.Counter(); per_bridge=collections.Counter(); final=[]
        for c in out:
            k=(c["combo"]["pain"],c["combo"]["asset"])
            if k in seen or per[c["combo"]["pain"]]>=2 or per_asset[c["combo"]["asset"]]>=2 or per_bridge[c["combo"]["bridge"]]>=3: continue
            seen.add(k); per[c["combo"]["pain"]]+=1; per_asset[c["combo"]["asset"]]+=1; per_bridge[c["combo"]["bridge"]]+=1; final.append(c)
            if len(final)>=limit: break
        return {"count_candidates":len(out),"showing":len(final),
          "status":"proposed_human_gate — cross-community combos, nothing posted/sold/built",
          "method":"pain -(2-5 hops, different Louvain community)-> bridge -> module/product/service/system/blueprint -> verified offer; audience by keyword overlap",
          "combos":final}

    def stats(self):
        deg = {n["id"]: len(self.adj[n["id"]]) for n in self.nodes}
        seen, comps = set(), []
        for n in self.nodes:
            if n["id"] in seen: continue
            stack, comp = [n["id"]], []
            while stack:
                x = stack.pop()
                if x in seen: continue
                seen.add(x); comp.append(x); stack.extend(v for v, _ in self.adj[x] if v not in seen)
            comps.append(comp)
        comps.sort(key=len, reverse=True)
        return {"nodes": len(self.nodes), "edges": len(self.edges),
                "types": dict(collections.Counter(n["type"] for n in self.nodes).most_common()),
                "relations": dict(collections.Counter(e["relation"] for e in self.edges).most_common()),
                "orphans": sum(1 for d in deg.values() if d == 0),
                "components": len(comps), "largest_component": len(comps[0]) if comps else 0,
                "top_hubs": [{"label": self.by_id[i]["label"], "degree": d}
                             for i, d in sorted(deg.items(), key=lambda kv: -kv[1])[:15]],
                "conflicts": len(self.conflicts)}

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, args in [("stats", []), ("evolutions", []), ("conflicts", []),
                       ("communities", []), ("orphans", []),
                       ("search", ["query"]), ("neighbors", ["ref"]), ("path", ["a", "b"]),
                       ("gaps", []), ("tours", []), ("tasks", []), ("score", ["ref"]), ("propose", ["label"]), ("research",["ref"]), ("candidates",["ref"]), ("predicted",[]), ("temporal",["as_of"]), ("simulate",[]), ("provenance",["ref"]), ("feedback",["ref","decision"]), ("propose-addition",["label"]), ("profit-learn",[]), ("profit",[]), ("profit-feedback",["ref","decision"]), ("profit-combos",[])]:
        p = sub.add_parser(name)
        for a in args: p.add_argument(a)
        if name == "neighbors": p.add_argument("--depth", type=int, default=1)
        if name in ("gaps","tasks","profit","profit-combos"): p.add_argument("--limit", type=int, default=20)
        if name == "profit-feedback": p.add_argument("--reason", default="")
        if name == "propose":
            p.add_argument("--parents", nargs="+", required=True); p.add_argument("--buyer", default="")
            p.add_argument("--first-step", default=""); p.add_argument("--rationale", default=""); p.add_argument("--write", action="store_true")
        if name in ("search", "neighbors","research","candidates","predicted"): p.add_argument("--limit", type=int, default=30)
        if name == "simulate":
            p.add_argument("--remove", default=None); p.add_argument("--add-edge", nargs=2, default=None)
        if name == "propose-addition":
            p.add_argument("--kind", default="blueprint"); p.add_argument("--parents", nargs="+", required=True)
            p.add_argument("--provenance", required=True); p.add_argument("--description", default="")
    a = ap.parse_args(argv); mm = Mindmap()
    try:
        if a.cmd == "search": out = mm.search(a.query, a.limit)
        elif a.cmd == "neighbors": out = mm.neighbors(a.ref, a.depth, a.limit)
        elif a.cmd == "path": out = mm.path(a.a, a.b)
        elif a.cmd == "conflicts": out = mm.conflicts_list()
        elif a.cmd == "score": out = mm.score_evolution(a.ref)
        elif a.cmd == "propose": out = mm.propose_evolution(a.label,a.parents,a.buyer,a.first_step,a.rationale,a.write)
        elif a.cmd in ("gaps","tasks"): out = getattr(mm,a.cmd)(a.limit)
        elif a.cmd == "research": out = mm.research(a.ref,a.limit)
        elif a.cmd == "candidates": out = mm.blueprint_candidates(a.ref,a.limit)
        elif a.cmd == "predicted": out = mm.predicted(a.limit)
        elif a.cmd == "temporal": out = mm.temporal(a.as_of)
        elif a.cmd == "simulate": out = mm.simulate(a.remove,a.add_edge)
        elif a.cmd == "provenance": out = mm.provenance(a.ref)
        elif a.cmd == "feedback": out = mm.feedback(a.ref,a.decision)
        elif a.cmd == "propose-addition": out = mm.propose_addition(a.label,a.kind,a.parents,a.provenance,a.description)
        elif a.cmd == "profit-learn": out = mm.profit_learn()
        elif a.cmd == "profit": out = mm.profit(a.limit)
        elif a.cmd == "profit-feedback": out = mm.profit_feedback(a.ref,a.decision,a.reason)
        elif a.cmd == "profit-combos": out = mm.profit_combos(a.limit)
        else: out = getattr(mm, a.cmd)()
    except KeyError as e:
        print(json.dumps({"error": str(e)})); return 1
    print(json.dumps(out, indent=1, ensure_ascii=False)); return 0

if __name__ == "__main__":
    sys.exit(main())
