"""Disposable official 26.3 synthetic V0-C probe. Candidate, not native evidence."""
import argparse, hashlib, json, pathlib, re, shutil, socket, subprocess, tempfile, time
from smoke_vanilla_runtime import download_verified_server, status_query

PLAN_SHA = "50e64f0a91da5b05552acb318976d6755c08220aa63ce836bd4438a347a3ae65"
JAR_SHA = "d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64"
INFO = re.compile(r"\[\d{2}:\d{2}:\d{2}\] \[Server thread/INFO\]: (.*)")
MARKER = re.compile(r"\[Not Secure\] \[Server\] (V0C_[A-Z0-9_]+)")
BAD = re.compile(r"/ERROR\]|An unexpected error occurred while trying to execute that command|Unknown or incomplete command|Incorrect argument|Expected .* at position|That position is not loaded|Could not set the block|<--\[HERE\]", re.I)
GROUPS = {"preflight":"PRE","preflight_after_snapshot_boot":"PREBOOT","after":"POST",
          "reapply":"REAPPLY","after_reapply":"POSTREPEAT","restart":"RESTART","restore":"RESTORE"}

def sha(data): return hashlib.sha256(data).hexdigest()

def markers(text):
    if any(BAD.search(line) for line in text.splitlines()):
        raise ValueError("server error or command parse failure")
    result=[]
    for line in text.splitlines():
        m=INFO.fullmatch(line)
        if m:
            a=MARKER.fullmatch(m[1])
            if a: result.append(a[1])
    return result

def expected(phase):
    return ([] if phase=="REAPPLY" else [f"V0C_{phase}_{i:02d}" for i in range(20)])+[f"V0C_{phase}_END"]

def verify_window(text,phase):
    got=markers(text)
    if got!=expected(phase): raise ValueError(f"{phase}: marker sequence {got!r}")
    return got

def verify_save_window(text):
    """Require one exact observed save acknowledgement before one server barrier."""
    if markers(text)!=["V0C_SAVE_BARRIER"]: raise ValueError("save barrier mismatch")
    msgs=[m[1] for l in text.splitlines() if (m:=INFO.fullmatch(l))]
    ack="System chat: Saved the game"
    barrier="[Not Secure] [Server] V0C_SAVE_BARRIER"
    if msgs.count(ack)!=1 or msgs.count(barrier)!=1 or msgs.index(ack)>=msgs.index(barrier):
        raise ValueError("missing, duplicate or out-of-order save acknowledgement")

def bounded_status(query, check_alive, attempts, pause=time.sleep):
    """Retry only transient transport readiness errors; semantic identity fails closed."""
    for attempt in range(1,4):
        check_alive()
        try:
            stat=query()
        except (EOFError, ConnectionError, TimeoutError) as exc:
            attempts.append({"attempt":attempt,"status":"transport_error","error":type(exc).__name__,"detail":str(exc)})
            if attempt==3: raise
            pause(1)
            continue
        version=stat.get("version",{})
        if version.get("name")!="26.3" or version.get("protocol")!=777:
            attempts.append({"attempt":attempt,"status":"identity_mismatch","version":version})
            raise ValueError(f"wrong status identity {version}")
        attempts.append({"attempt":attempt,"status":"verified","version":version})
        return version
    raise RuntimeError("unreachable readiness exhaustion")

def tree_manifest(root):
    root=pathlib.Path(root)
    if not root.is_dir() or root.is_symlink(): raise ValueError("tree missing or symlink")
    out={}
    for p in sorted(root.rglob("*")):
        if p.is_symlink(): raise ValueError("symlink in world")
        if p.is_file(): out[p.relative_to(root).as_posix()]=sha(p.read_bytes())
        elif not p.is_dir(): raise ValueError("nonregular world member")
    if "level.dat" not in out or not any(x.endswith(".mca") for x in out):
        raise ValueError("world tree lacks level/region evidence")
    return out

def snapshot(src,dst):
    orig=tree_manifest(src)
    if dst.exists(): raise ValueError("destination exists")
    shutil.copytree(src,dst)
    if tree_manifest(dst)!=orig: raise ValueError("snapshot byte mismatch")
    return sha(json.dumps(orig,sort_keys=True,separators=(",",":")).encode()),orig

class Server:
    def __init__(self,root,jar,port,logpath,world):
        self.logpath=logpath; self.port=port; self.readiness_attempts=[]
        (root/"eula.txt").write_text("eula=true\n")
        (root/"server.properties").write_text("\n".join([
            "server-ip=127.0.0.1",f"server-port={port}","online-mode=false",
            "enable-rcon=false","enable-query=false","max-players=1","view-distance=3",
            "simulation-distance=2","generate-structures=false","level-type=minecraft:flat",
            'generator-settings={"biome":"minecraft:plains","features":false,"lakes":false,"layers":[{"block":"minecraft:bedrock","height":1},{"block":"minecraft:dirt","height":2},{"block":"minecraft:grass_block","height":1}],"structure_overrides":[]}' ,
            "level-seed=42424242",f"level-name={world}","sync-chunk-writes=true",""]))
        self.log=logpath.open("w",encoding="utf-8")
        try:
            self.proc=subprocess.Popen(["java","-Xms256M","-Xmx1536M","-jar",str(jar),"nogui"],
                cwd=root,stdin=subprocess.PIPE,stdout=self.log,stderr=subprocess.STDOUT,text=True)
        except BaseException:
            self.log.close(); raise
    def read(self,offset=0):
        raw=self.logpath.read_bytes()[offset:]
        return raw[:raw.rfind(b"\n")+1].decode("utf-8","replace")
    def send(self,cmd):
        if self.proc.poll() is not None: raise RuntimeError(f"server exited {self.proc.returncode}")
        self.proc.stdin.write(cmd+"\n"); self.proc.stdin.flush()
    def wait(self,predicate,timeout,offset=0):
        until=time.monotonic()+timeout
        while time.monotonic()<until:
            if self.proc.poll() is not None: raise RuntimeError(f"server early exit {self.proc.returncode}")
            txt=self.read(offset)
            markers(txt)  # fail on fatal/parse errors
            if predicate(txt): return txt
            time.sleep(.2)
        raise TimeoutError("server barrier timeout")
    def ready(self):
        self.wait(lambda t: any(INFO.fullmatch(l) and "Done (" in INFO.fullmatch(l)[1] for l in t.splitlines()),150)
        def check_alive():
            if self.proc.poll() is not None: raise RuntimeError("server exited during readiness")
            markers(self.read())
        return bounded_status(lambda:status_query("127.0.0.1",self.port,777),check_alive,self.readiness_attempts)
    def batch(self,cmds,barrier,phase=None):
        offset=self.logpath.stat().st_size
        for c in cmds: self.send(c)
        txt=self.wait(lambda t: barrier in markers(t),30,offset)
        # Re-read complete phase after barrier; exact batch marker sequence, no echoes.
        if phase=="NEG":
            want=[f"V0C_NEG_{i:02d}" for i in range(1,20)]+["V0C_NEG_END"]
            if markers(txt)!=want: raise ValueError("wrong-state sentinel did not reject exactly one block")
            return want
        if phase: return verify_window(txt,phase)
        if markers(txt)!=[barrier]: raise ValueError("unexpected control markers")
        return [barrier]
    def control(self,cmds,tag):
        return self.batch([*cmds,f"say {tag}"],tag)
    def stop(self):
        offset=self.logpath.stat().st_size
        self.control(["save-all flush"],"V0C_SAVE_BARRIER")
        verify_save_window(self.read(offset))
        self.send("stop")
        if self.proc.wait(timeout=45)!=0: raise ValueError("unclean stop")
        self.log.close()
        if BAD.search(self.logpath.read_text(errors="replace")): raise ValueError("server log failure")
    def abort(self):
        if self.proc.poll() is None:
            try: self.send("stop"); self.proc.wait(timeout=15)
            except Exception:
                self.proc.kill();self.proc.wait(timeout=10)
        if not self.log.closed:self.log.close()

def run(plan,evidence,out):
    if evidence.get("artifact_version_json",{}).get("id")!="26.3" or evidence["artifact_version_json"].get("protocol_version")!=777 or evidence["server_artifact"]["sha256"]!=JAR_SHA:
        raise ValueError("wrong release evidence")
    java=subprocess.run(["java","-version"],capture_output=True,text=True,check=True)
    if not re.search(r'version "25(?:[."]|$)',java.stderr): raise ValueError("JDK25 required")
    result={"scope":"disposable server only","status":"RED_OR_INCOMPLETE","plan_sha256":PLAN_SHA,"server_sha256":JAR_SHA,"java":java.stderr.strip(),"phases":{},"readiness":{},"stock_client_verified":False}
    with tempfile.TemporaryDirectory(prefix="v0c-") as td:
        root=pathlib.Path(td); jar=root/"server.jar"
        download_verified_server(evidence,jar)
        if sha(jar.read_bytes())!=JAR_SHA: raise ValueError("server SHA256 mismatch")
        with socket.socket() as s:
            s.bind(("127.0.0.1",0)); port=s.getsockname()[1]
        for boot,world in (("initial","world"),("mutate","world"),("restart","world"),("restored","restored-world")):
            logpath=out/f"{boot}.log"; server=Server(root,jar,port,logpath,world)
            try:
                result["version"]=server.ready()
                def phase(group):
                    p=GROUPS[group]
                    result["phases"][p]=server.batch(plan[group],f"V0C_{p}_END",p)
                if boot=="initial":
                    server.control(plan["setup"][:1],"V0C_LOAD_END")
                    time.sleep(2)
                    server.control(plan["setup"][1:],"V0C_SETUP_END")
                    time.sleep(2)
                    server.control(["setblock 1 65 1 minecraft:oak_log[axis=x] strict"],"V0C_NEG_SETUP_END")
                    result["negative_wrong_axis"]=server.batch([c.replace("V0C_PRE_","V0C_NEG_") for c in plan["preflight"]],"V0C_NEG_END","NEG")
                    server.control(["setblock 1 65 1 minecraft:oak_log[axis=y] strict"],"V0C_NEG_RESTORE_END")
                    time.sleep(2);phase("preflight")
                elif boot=="mutate":
                    time.sleep(2);phase("preflight_after_snapshot_boot")
                    server.control(plan["apply"],"V0C_APPLY_END")
                    time.sleep(2);phase("after");phase("reapply")
                    server.control(plan["reapply_actual"],"V0C_REPEAT_END")
                    time.sleep(2);phase("after_reapply")
                elif boot=="restart":
                    time.sleep(2);phase("restart")
                else:
                    time.sleep(2);phase("restore")
                server.stop()
            finally:
                server.abort()
                result["readiness"][boot]=server.readiness_attempts
                result["logsha_"+boot]=sha(logpath.read_bytes())
                (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
            if boot=="initial":
                digest,manifest=snapshot(root/"world",root/"snapshot")
                result["stopped_snapshot_sha256"]=digest
                result["snapshot_members"]=len(manifest)
            elif boot=="restart":
                digest,restored=snapshot(root/"snapshot",root/"restored-world")
                if digest!=result["stopped_snapshot_sha256"] or restored!=manifest: raise ValueError("restore bytes mismatch")
                result["restored_preboot_sha256"]=digest
        if list(result["phases"])!=list(GROUPS.values()): raise ValueError("phase incompleteness")
        result["status"]="PASS_BOUNDED_NATIVE_SERVER"
    return result

def self_test():
    def raw(m):return f"[12:00:00] [Server thread/INFO]: [Not Secure] [Server] {m}"
    total=0
    for p in GROUPS.values():
        lines=list(map(raw,expected(p))); verify_window("\n".join(lines),p)
        for i in range(len(lines)):
            for bad in (lines[:i]+lines[i+1:], lines[:i]+[lines[i]]+lines[i:],
                        lines[:i]+[raw("V0C_REAPPLY_WOULD_CHANGE_00")]+lines[i:],
                        lines[:i]+["[13:02:34] [Server thread/INFO]: System chat: An unexpected error occurred while trying to execute that command"]+lines[i:],
                        lines[:i]+["[12:00:00] [Server thread/ERROR]: failed"]+lines[i:],
                        lines[:i]+["[12:00:00] [Server thread/INFO]: execute run say "+expected(p)[i]]+lines[i+1:]):
                try:verify_window("\n".join(bad),p)
                except ValueError:total+=1
                else:raise ValueError("oracle admitted negative")
    with tempfile.TemporaryDirectory() as td:
        p=pathlib.Path(td)/"world"; p.mkdir();(p/"level.dat").write_bytes(b"fixture");(p/"a.mca").write_bytes(b"region")
        dst=p.parent/"snapshot";d,m=snapshot(p,dst)
        (p/"a.mca").write_bytes(b"changed")
        if tree_manifest(dst)!=m or tree_manifest(p)==m:raise ValueError("snapshot alias")
        _,r=snapshot(dst,p.parent/"restored")
        if r!=m:raise ValueError("restore")
    print(f"STATIC_ONLY 7 phases; {total} marker negatives; synthetic snapshot roundtrip")
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--plan",type=pathlib.Path)
    parser.add_argument("--evidence",type=pathlib.Path)
    parser.add_argument("--out",type=pathlib.Path)
    a=parser.parse_args()
    if a.self_test:self_test();return
    if not all((a.plan,a.evidence,a.out)):parser.error("explicit plan/evidence/out required")
    raw=a.plan.read_bytes()
    if sha(raw)!=PLAN_SHA:raise ValueError("plan hash mismatch")
    a.out.mkdir(parents=True,exist_ok=False)
    try:
        result=run(json.loads(raw),json.loads(a.evidence.read_bytes()),a.out)
        (a.out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
        print(json.dumps(result,sort_keys=True))
    except BaseException as e:
        print("FIRST_NATIVE_RED_OR_SUBSTRATE_FAILURE",repr(e))
        for p in sorted(a.out.glob("*.log")):print(p.name,p.read_text(errors="replace")[-6000:])
        raise
if __name__=="__main__":main()
