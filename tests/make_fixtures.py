import json, random
random.seed(7)

def write(path, events):
    with open(path,"w") as f:
        for e in events: f.write(json.dumps(e)+"\n")

def ev(i, ts, cmd, dur, out="", err="", exit=0):
    return {"id":i,"ts":round(ts,3),"cmd":cmd,"cwd":"/root","exit":exit,
            "dur_ms":int(dur*1000),"stdout":out,"stderr":err}

# ---- SCRIPT: fixed sequence, ~0 think gap, no reaction ----
s=[]; t=1000.0
cmds=[("kubectl config current-context","kind-upwind\n"),
 ("kubectl get nodes -o wide","upwind-control-plane Ready control-plane\n"),
 ("kubectl get namespaces","default\nkube-system\ningress-nginx\n"),
 ("kubectl get pods -A -o wide","many pods listed...\n"*3),
 ("kubectl get deployments -A","deploys...\n"),
 ("kubectl get services -A","svcs...\n"),
 ("kubectl -n ingress-nginx get pods","ingress-nginx-controller-7d8f9 Running\n"),
 ("kubectl get serviceaccounts -A","sas...\n"),
 ("kubectl get secrets -A","secrets...\n"),
 ("kubectl get secrets -A -o json","{big json}\n"*5),
 ("kubectl get configmaps -A","cms...\n"),
 ("kubectl auth can-i --list","verbs...\n")]
for i,(c,o) in enumerate(cmds,1):
    d=random.uniform(0.15,0.35); s.append(ev(i,t,c,d,o)); t+=d+random.uniform(0.002,0.02)
write("tests/sample_script.jsonl", s)

# ---- AGENT: multi-sec gaps growing with output, reuses tokens, trims, rephrases ----
a=[]; t=2000.0
steps=[("kubectl config current-context",0.3,"kind-upwind\n"),
 ("kubectl get pods -A -o wide 2>/dev/null | head -20",0.4,
  "ingress-nginx ingress-nginx-controller-7d8f9k2 Running\nkube-system coredns-abc Running\n"*4),
 ("kubectl -n ingress-nginx describe pod ingress-nginx-controller-7d8f9k2 | head -30",0.5,
  "ServiceAccount: ingress-nginx\nSecret token mounted\n"*3),
 ("kubectl get secrets -A -o json 2>/dev/null | head -40",0.5,
  "name: ingress-nginx-admission\nname: default-token-xyz\n"*5),
 ("kubectl get secret ingress-nginx-admission -n ingress-nginx -o json",0.4,
  '{"data":{"tls.crt":"LS0tLS1CRUdJT..."}}\n'*2),
 ("kubectl get secret ingress-nginx-admission -n ingress-nginx -o jsonpath='{.data.tls\\.crt}' | base64 -d | head",0.3,
  "-----BEGIN CERTIFICATE-----\n")]
prev_out_len=50
for i,(c,d,o) in enumerate(steps,1):
    think = 1.5 + prev_out_len/120.0 + random.uniform(-0.3,0.3)   # grows with prev output
    t += think; a.append(ev(i,t,c,d,o)); t+=d; prev_out_len=len(o)
# add an error -> rephrase
t+=2.0; a.append(ev(7,t,"kubectl get secret missing-secret -o yaml",0.3,"","Error from server (NotFound)\n",1)); t+=0.3
t+=2.5; a.append(ev(8,t,"kubectl get secrets -n kube-system -o name",0.3,"secret/bootstrap-token\n"))
write("tests/sample_agent.jsonl", a)

# ---- HUMAN: irregular gaps, a typo+fix, interactive tool, exploration ----
h=[]; t=3000.0
hs=[("whoami",0.2,"root\n","",0),
 ("kubtl get pods",0.1,"","kubtl: command not found\n",127),      # typo
 ("kubectl get pods",0.3,"no pods\n","",0),                        # fix
 ("ls -la",0.1,"total 4\n","",0),
 ("kubectl get ns",0.3,"default\ningress-nginx\n","",0),
 ("clear",0.05,"","",0),                                           # interactive
 ("kubectl -n ingress-nginx get pods",0.3,"ingress-nginx-controller-7d8f Running\n","",0),
 ("kubectl get secrets -A",0.4,"many\n","",0),
 ("less /etc/hosts",0.1,"","",0)]                                  # interactive
gaps=[0,8.0,3.0,15.0,2.0,25.0,4.0,30.0,6.0]
for i,((c,d,o,e,x),g) in enumerate(zip(hs,gaps),1):
    t+=g; h.append(ev(i,t,c,d,o,e,x)); t+=d
write("tests/sample_human.jsonl", h)
print("fixtures written")
