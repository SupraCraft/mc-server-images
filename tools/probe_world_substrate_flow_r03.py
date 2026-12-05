#!/usr/bin/env python3
"""R03 ordinary survival supply-depot intervention, official Java 26.3."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from probe_physical_presence_chain_26_3 import PORT, send, wait_server
from smoke_vanilla_runtime import download_verified_server

BOT="SupraCraftSupply"
PHASES=("INITIAL","ACQUIRED","WRONG_DEPOSIT","WRONG_DELIVERED","RELOCKED","CORRECT_DEPOSIT","CORRECT_DELIVERED")
# Iron-specific objective: generic native transport does NOT filter a wrong item.
STATES=(
    (True,("copper","iron"),(),(),(),()),
    (True,(),("copper","iron"),(),(),()),
    (True,(),("iron",),("copper",),(),()),
    (False,(),("iron",),(),(),("copper",)),
    (True,(),("iron",),(),(),("copper",)),
    (True,(),(),("iron",),(),("copper",)),
    (False,(),(),(),(),("copper","iron")),
)
NAMES=("copper","iron")
SOURCE="2 70 2";INPUT="8 71 2";HOPPER="8 70 2";DEST="9 70 2";LEVER="8 70 3"

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def inventory(target,nbt,wanted):
    terms=[]
    for n in NAMES:
        token='[{id:"minecraft:'+n+'_ingot"'+(',count:1' if n in wanted else '')+'}]'
        terms.append(("if" if n in wanted else "unless")+" data "+target+" "+nbt+token)
    terms.append("unless data "+target+" "+nbt+"["+str(len(wanted))+"]")
    return " ".join(terms)

def expected(index):
    lock,source,actor,inp,hop,dest=STATES[index]
    x,z=(2,8) if index==0 else (2,4) if index==1 else (8,4)
    return " ".join([
        f"if entity @a[name={BOT},gamemode=survival,x={x-1},y=69,z={z-1},dx=2,dy=2,dz=2]",
        f"if block {SOURCE} minecraft:barrel",
        f"if block {INPUT} minecraft:barrel",
        f"if block {DEST} minecraft:barrel",
        f"if block {HOPPER} minecraft:hopper[facing=east,enabled={str(not lock).lower()}]",
        f"if block {LEVER} minecraft:lever[powered={str(lock).lower()}]",
        inventory("block "+SOURCE,"Items",source),inventory("entity "+BOT,"Inventory",actor),
        inventory("block "+INPUT,"Items",inp),inventory("block "+HOPPER,"Items",hop),inventory("block "+DEST,"Items",dest)
    ])

def wait_file(p,proc,timeout=40):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        if p.is_file():return
        if proc.poll() is not None:raise RuntimeError("client exit before "+p.name)
        time.sleep(.1)
    raise RuntimeError("timeout "+p.name)

def packet_replay(client,packets):
    assert not client.get("error") and client["protocol"]==777 and client["stock_client"] is False
    assert len(client["path"])==2 and [p["axis"] for p in client["path"]]==["z","x"]
    assert abs(client["path"][0]["actual"][2]-4.5)<.85 and abs(client["path"][1]["actual"][0]-8.5)<.85
    assert [e["name"] for e in client["events"] if e["kind"]=="phase"]==list(PHASES[1:])
    actions=[e for e in client["events"] if e["kind"]!="phase"]
    assert [(e["kind"],e["point"]) for e in actions]==[
        ("withdraw",[2,70,2]),("deposit",[8,71,2]),("toggle",[8,70,3]),("toggle",[8,70,3]),
        ("deposit",[8,71,2]),("toggle",[8,70,3])]
    assert [e["items"] for e in actions if e["kind"] in ("withdraw","deposit")]==[
        ["copper_ingot","iron_ingot"],["copper_ingot"],["iron_ingot"]]
    for e in actions:
        if e["kind"] in ("withdraw","deposit"):
            assert e["closed"] is True and e["player"]==e["playerAfter"]
    outbound=[p for p in packets if p["direction"]=="client_send"]
    assert not any("chat" in p["name"] or "command" in p["name"] for p in outbound)
    activations=[]
    for p in outbound:
        if p["name"] in ("block_place","use_item_on"):
            loc=p["data"].get("location")
            if loc:activations.append((loc["x"],loc["y"],loc["z"]))
    wanted=[(2,70,2),(8,71,2),(8,70,3),(8,70,3),(8,71,2),(8,70,3)]
    assert activations==wanted,(activations,wanted)
    assert sum(p["name"]=="close_window" for p in outbound)==3
    assert sum(p["name"] in ("window_click","container_click") for p in outbound)>=4
    return dict(activations=len(activations),window_clicks=sum(p["name"] in ("window_click","container_click") for p in outbound),
                closes=3,client_commands=0)

def run(evidence,out):
    out.mkdir(parents=True,exist_ok=True)
    receipt={"schema":"world-substrate.resource-flow.r03","result":"RED","witnesses":[],"commands":[],"limits":[
        "controller seeds two items and initially positions actor; subsequent gameplay uses ordinary survival actions",
        "one synthetic flat world, experimental Mineflayer not stock client",
        "wrong item is transported natively but does not satisfy iron-specific predicate",
        "no production economy, broad world or human experience claim"]}
    start=time.monotonic()
    log=out/"server.log"
    try:
        ev=json.loads(evidence.read_text())
        info=ev["artifact_version_json"]
        assert (info["id"],info["protocol_version"],info["world_version"])==("26.3",777,5023)
        receipt["release"]=info
        with tempfile.TemporaryDirectory(prefix="substrate-r03-") as td:
            root=Path(td)
            jar=root/"server.jar"
            download_verified_server(ev,jar)
            receipt["server_sha256"]=sha(jar)
            assert receipt["server_sha256"]==ev["server_artifact"]["sha256"]
            (root/"eula.txt").write_text("eula=true\n")
            (root/"server.properties").write_text("\n".join([
                "online-mode=false","white-list=false","enforce-whitelist=false","server-ip=127.0.0.1",f"server-port={PORT}","level-type=minecraft:flat","level-seed=4242424242",
                'generator-settings={"biome":"minecraft:plains","features":false,"lakes":false,"layers":[{"block":"minecraft:bedrock","height":1},{"block":"minecraft:dirt","height":2},{"block":"minecraft:grass_block","height":1}],"structure_overrides":[]}',
                "view-distance=3","simulation-distance=3","generate-structures=false","pause-when-empty-seconds=-1",
                "enable-rcon=false","enable-query=false","sync-chunk-writes=true","max-players=1","spawn-protection=0",""]))
            with log.open("w",encoding="utf-8") as stream,(out/"bot.log").open("w") as botlog:
                server=subprocess.Popen(["java","-Xms512M","-Xmx1536M","-jar",str(jar),"nogui"],cwd=root,stdin=subprocess.PIPE,stdout=stream,stderr=subprocess.STDOUT,text=True)
                bot=None
                def command(s):
                    receipt["commands"].append(s);send(server,s)
                def witness(label,pred):
                    for attempt in range(1,21):
                        marker=f"FLOW_R03_{label}_{attempt}"
                        command(f"execute {pred} run say {marker}")
                        until=time.monotonic()+.6
                        while time.monotonic()<until:
                            lines=log.read_text(errors="replace").splitlines()
                            n=sum(bool(re.search(r"\[Server\] "+re.escape(marker)+r"$",line)) for line in lines)
                            if n==1:
                                receipt["witnesses"].append(dict(label=label,predicate=pred,marker=marker,ordinal=len(receipt["commands"])))
                                return
                            if n>1 or server.poll() is not None:raise RuntimeError("duplicate marker or server exited")
                            time.sleep(.1)
                    raise RuntimeError("missing native predicate "+label+" "+pred)
                try:
                    receipt["status"]=wait_server(server,777)
                    command("forceload add 0 0 15 15")
                    witness("READY","if loaded 8 70 2")
                    for s in ["fill 0 69 0 15 69 15 minecraft:stone","fill 0 70 0 15 73 15 minecraft:air",
                              f"setblock {SOURCE} minecraft:barrel",f"setblock {INPUT} minecraft:barrel",
                              f"setblock {DEST} minecraft:barrel",f"setblock {HOPPER} minecraft:hopper[facing=east]",
                              f"setblock {LEVER} minecraft:lever[face=floor,facing=north,powered=true]",
                              f"item replace block {SOURCE} container.0 with minecraft:copper_ingot 1",
                              f"item replace block {SOURCE} container.1 with minecraft:iron_ingot 1"]:command(s)
                    env=dict(os.environ,MC_PORT=str(PORT),R03_CONTROL=str(root),R03_RESULT=str((out/"client.json").resolve()),R03_PACKETS=str((out/"packets.ndjson").resolve()))
                    bot=subprocess.Popen(["node",str(Path(__file__).with_name("probe_world_substrate_flow_r03_client.js"))],env=env,stdout=botlog,stderr=subprocess.STDOUT)
                    wait_file(root/"ready",bot,45)
                    command(f"gamemode survival {BOT}")
                    command(f"tp {BOT} 2.5 70 8.5 180 0")
                    witness("INITIAL",expected(0))
                    receipt["intervention_start_ordinal"]=len(receipt["commands"])
                    (root/"go").write_text("go\n")
                    for i,p in enumerate(PHASES[1:],1):
                        wait_file(root/p,bot)
                        witness(p,expected(i))
                        (root/(p+".ack")).write_text("ack\n")
                    if bot.wait(timeout=15)!=0:raise RuntimeError("client failed")
                    receipt["packet_replay"]=packet_replay(json.loads((out/"client.json").read_text()),
                        [json.loads(l) for l in (out/"packets.ndjson").read_text().splitlines()])
                    assert all(s.startswith("execute if ") and " run say FLOW_R03_" in s for s in receipt["commands"][receipt["intervention_start_ordinal"]:])
                    command("save-all flush");command("stop")
                    if server.wait(timeout=45)!=0:raise RuntimeError("server nonzero exit")
                finally:
                    if bot is not None and bot.poll() is None:bot.kill();bot.wait(timeout=10)
                    if server.poll() is None:
                        try:send(server,"stop");server.wait(timeout=20)
                        except Exception:server.kill();server.wait(timeout=10)
        lines=log.read_text(errors="replace").splitlines()
        assert len(receipt["witnesses"])==8 and all(sum(l.endswith("[Server] "+v["marker"]) for l in lines)==1 for v in receipt["witnesses"])
        assert not any("/ERROR]" in l for l in lines)
        assert any("Saved the game" in l for l in lines) and any("Stopping server" in l for l in lines)
        receipt["result"]="PASS_BOUNDED"
    except Exception as e:
        receipt["error"]=repr(e)
        if (out/"client.json").is_file():
            receipt["client_error"]=json.loads((out/"client.json").read_text()).get("error")
        raise
    finally:
        receipt["elapsed_seconds"]=round(time.monotonic()-start,3)
        receipt["files"]={p.name:sha(p) for p in out.iterdir() if p.is_file() and p.name!="receipt.json"}
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print(json.dumps({k:v for k,v in receipt.items() if k not in ("commands","witnesses")},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--evidence",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.evidence,a.out)
