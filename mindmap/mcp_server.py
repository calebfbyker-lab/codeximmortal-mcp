#!/usr/bin/env python3
"""Live MCP-style stdio server for mindmap (JSON-RPC 2.0, newline-delimited).
Tools: search, neighbors, path, research, candidates, predicted, evolutions,
conflicts, stats, temporal, simulate, provenance. Read-only except feedback.
Run: python3 mcp_server.py  (agents connect via stdio; no network port opened)
"""
import json,sys,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from mindmap_agent import Mindmap
mm=Mindmap()
TOOLS={
 "mindmap_search":lambda a:mm.search(a["query"],a.get("limit",20)),
 "mindmap_neighbors":lambda a:mm.neighbors(a["ref"],a.get("depth",1),a.get("limit",50)),
 "mindmap_path":lambda a:mm.path(a["a"],a["b"]),
 "mindmap_research":lambda a:mm.research(a["ref"],a.get("limit",30)),
 "mindmap_candidates":lambda a:mm.blueprint_candidates(a["ref"],a.get("limit",20)),
 "mindmap_predicted":lambda a:mm.predicted(a.get("limit",30)),
 "mindmap_evolutions":lambda a:mm.evolutions(),
 "mindmap_conflicts":lambda a:mm.conflicts_list(),
 "mindmap_stats":lambda a:mm.stats(),
 "mindmap_temporal":lambda a:mm.temporal(a["as_of"]),
 "mindmap_simulate":lambda a:mm.simulate(a.get("remove"),a.get("add_edge")),
 "mindmap_provenance":lambda a:mm.provenance(a["ref"]),
 "mindmap_feedback":lambda a:mm.feedback(a["ref"],a["decision"]),
}
def handle(req):
    method=req.get("method"); rid=req.get("id")
    if method=="initialize":
        return {"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":"2024-11-05",
          "serverInfo":{"name":"codeximmortal-mindmap","version":"1.0"},"capabilities":{"tools":{}}}}
    if method=="tools/list":
        return {"jsonrpc":"2.0","id":rid,"result":{"tools":[
          {"name":k,"description":"CodexImmortal mindmap "+k,"inputSchema":{"type":"object"}} for k in TOOLS]}}
    if method=="tools/call":
        p=req.get("params",{}); name=p.get("name"); args=p.get("arguments",{})
        if name not in TOOLS:
            return {"jsonrpc":"2.0","id":rid,"error":{"code":-32602,"message":"unknown tool "+str(name)}}
        try:
            out=TOOLS[name](args)
            return {"jsonrpc":"2.0","id":rid,"result":{"content":[{"type":"text","text":json.dumps(out)}]}}
        except Exception as e:
            return {"jsonrpc":"2.0","id":rid,"error":{"code":-32000,"message":str(e)}}
    if method and method.startswith("notifications/"): return None
    return {"jsonrpc":"2.0","id":rid,"error":{"code":-32601,"message":"unknown method"}}
if __name__=="__main__":
    for line in sys.stdin:
        line=line.strip()
        if not line: continue
        try: resp=handle(json.loads(line))
        except Exception as e: resp={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":str(e)}}
        if resp: print(json.dumps(resp),flush=True)
