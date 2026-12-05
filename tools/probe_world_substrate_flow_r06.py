#!/usr/bin/env python3
"""R06 bounded native comparator gating and actual smelting, Java 26.3."""
import argparse
import itertools
import json
import random
import re
import subprocess
import tempfile
import time
from pathlib import Path
from probe_physical_presence_chain_26_3 import PORT, send, wait_server
from smoke_vanilla_runtime import download_verified_server
from probe_world_substrate_flow_r04 import hash_file, hopper, inv
from probe_world_substrate_flow_r05 import dest_pred

SEED=120506
SENSOR_PHASES=("BASE","TREAT","RELEASE","RECOVERY")
FURNACE_PHASES=("BASE","TREAT","RECOVERY")

def design():
    rng=random.Random(SEED)
    sensors=[]
    for block,offset in enumerate((0,16)):
        factors=list(itertools.product((62,63,64),(False,True)))
        rng.shuffle(factors)
        for (x,z),(fill,threshold) in zip(itertools.product((offset+1,offset+9),(3,8,13)),factors):
            sensors.append(dict(id=f"S{block}X{x}Z{z}",block=block,fill=fill,threshold=threshold,
                measured=f"{x} 70 {z}",comparator=f"{x+1} 70 {z}",reference=f"{x+1} 70 {z+1}",
                wire=f"{x+2} 70 {z}",repeater=f"{x+3} 70 {z}",solid=f"{x+4} 70 {z}",
                gate=f"{x+5} 70 {z}",dest=f"{x+5} 69 {z}"))
    furnaces=[]
    for block,x in enumerate((3,19)):
        factors=list(itertools.product((False,True),(False,True)))
        rng.shuffle(factors)
        for z,(raw,fuel) in zip((19,23,27,31),factors):
            furnaces.append(dict(id=f"F{block}Z{z}",block=block,raw=raw,fuel=fuel,
                source=f"{x} 71 {z}",furnace=f"{x} 70 {z}",extract=f"{x} 69 {z}",dest=f"{x} 68 {z}"))
    positions=[c[k] for c in sensors for k in ("measured","comparator","reference","wire","repeater","solid","gate","dest")]
    positions += [c[k] for c in furnaces for k in ("source","furnace","extract","dest")]
    assert len(positions)==len(set(positions))==128
    return sensors,furnaces

def sense(c,p):
    fill=c["fill"] if p in ("BASE","TREAT") else 62
    threshold=c["threshold"] or p=="RECOVERY"
    signal=15 if fill==64 else (0 if threshold else 14)
    locked=signal>0
    source=int(p!="BASE" and locked)
    delivered=int(p!="BASE" and not locked)
    return fill,threshold,signal,locked,source,delivered

def sensor_pred(c,p):
    fill,threshold,signal,locked,source,delivered=sense(c,p)
    powered=str(locked).lower()
    return " ".join([
        dest_pred(c["measured"],fill),
        f"if block {c['comparator']} minecraft:comparator[facing=west,mode=compare,powered={powered}]",
        f"if block {c['reference']} minecraft:{'redstone_block' if threshold else 'air'}",
        'if data block %s {OutputSignal:%d}'%(c["comparator"],signal),
        f"if block {c['wire']} minecraft:redstone_wire[power={signal}]",
        f"if block {c['repeater']} minecraft:repeater[facing=west,powered={powered},locked=false]",
        f"if block {c['solid']} minecraft:stone",
        hopper(c["gate"],"down",not locked),
        f"if block {c['dest']} minecraft:barrel",
        inv(c["gate"],source),inv(c["dest"],delivered)])

def sensor_setup(c):
    # Install the circuit first, then create real inventory change events.
    cmds=[f"setblock {c['measured']} minecraft:barrel",
          f"setblock {c['dest']} minecraft:barrel",
          f"setblock {c['gate']} minecraft:hopper[facing=down]",
          f"setblock {c['solid']} minecraft:stone",
          f"setblock {c['repeater']} minecraft:repeater[facing=west]",
          f"setblock {c['wire']} minecraft:redstone_wire",
          f"setblock {c['comparator']} minecraft:comparator[facing=west,mode=compare]"]
    if c["threshold"]:cmds.append(f"setblock {c['reference']} minecraft:redstone_block")
    cmds += [f"item replace block {c['measured']} container.{i} with minecraft:cobblestone 64" for i in range(1,27)]
    cmds.append(f"item replace block {c['measured']} container.0 with minecraft:iron_ingot {c['fill']}")
    return cmds

def slot(pos,slot_id,item):
    return 'if data block %s Items[{Slot:%db,id:"minecraft:%s",count:1}]'%(pos,slot_id,item)

def furnace_pred(c,p):
    raw=c["raw"]
    supplied=p!="BASE"
    fueled=c["fuel"] or (raw and p=="RECOVERY")
    processed=raw and fueled and supplied
    ingredient=("raw_iron" if raw else "dirt") if supplied and not processed else None
    fuel=c["fuel"] and not processed
    if p=="BASE":fuel=c["fuel"]
    n=int(ingredient is not None)+int(fuel)
    terms=[hopper(c["source"],"down"),hopper(c["extract"],"down"),
           f"if block {c['furnace']} minecraft:furnace",
           f"if block {c['dest']} minecraft:barrel",
           inv(c["source"],0),inv(c["extract"],0),inv(c["dest"],int(processed)),
           f"unless data block {c['furnace']} Items[{n}]"]
    if ingredient:terms.append(slot(c["furnace"],0,ingredient))
    if fuel:terms.append(slot(c["furnace"],1,"coal"))
    return " ".join(terms)

def furnace_setup(c):
    cmds=[f"setblock {c['dest']} minecraft:barrel",
          f"setblock {c['extract']} minecraft:hopper[facing=down]",
          f"setblock {c['furnace']} minecraft:furnace",
          f"setblock {c['source']} minecraft:hopper[facing=down]"]
    if c["fuel"]:cmds.append(f"item replace block {c['furnace']} container.1 with minecraft:coal 1")
    return cmds

def run(evidence,out):
    out.mkdir(parents=True,exist_ok=True);log=out/"server.log"
    sensors,furnaces=design()
    r=dict(schema="world-substrate.resource-flow.r06",result="RED",sensors=sensors,furnaces=furnaces,
           assignment_seed=SEED,world_seed=4242424242,commands=[],witnesses=[],limits=[
             "measured container and controlled receiver distinct; not closed-loop capacity routing",
             "one flat save, loaded chunks, two spatial blocks, controlled supply and reference interventions",
             "native recipe consumes supplied raw iron and coal; not ordinary player production, economic costs or full fuel efficiency",
             "no stock-client/human/production or unforced-chunk qualification"])
    start=time.monotonic()
    try:
        ev=json.loads(evidence.read_text());info=ev["artifact_version_json"]
        assert (info["id"],info["protocol_version"],info["world_version"])==("26.3",777,5023)
        r["release"]=info
        with tempfile.TemporaryDirectory(prefix="substrate-r06-") as td:
            root=Path(td);jar=root/"server.jar";download_verified_server(ev,jar)
            r["server_sha256"]=hash_file(jar)
            assert r["server_sha256"]==ev["server_artifact"]["sha256"]
            (root/"eula.txt").write_text("eula=true\n")
            (root/"server.properties").write_text("\n".join([
                "online-mode=false","white-list=false","enforce-whitelist=false","server-ip=127.0.0.1",
                f"server-port={PORT}","level-type=minecraft:flat","level-seed=4242424242",
                'generator-settings={"biome":"minecraft:plains","features":false,"lakes":false,"layers":[{"block":"minecraft:bedrock","height":1},{"block":"minecraft:dirt","height":2},{"block":"minecraft:grass_block","height":1}],"structure_overrides":[]}',
                "view-distance=3","simulation-distance=3","generate-structures=false","pause-when-empty-seconds=-1",
                "enable-rcon=false","enable-query=false","sync-chunk-writes=true","max-players=1","spawn-protection=0",""]))
            with log.open("w",encoding="utf-8") as stream:
                server=subprocess.Popen(["java","-Xms512M","-Xmx1536M","-jar",str(jar),"nogui"],cwd=root,stdin=subprocess.PIPE,stdout=stream,stderr=subprocess.STDOUT,text=True)
                def command(s):
                    r["commands"].append(s);send(server,s)
                def witness(label,pred):
                    for attempt in range(1,61):
                        marker=f"FLOW_R06_{label}_{attempt}"
                        command(f"execute {pred} run say {marker}")
                        until=time.monotonic()+.6
                        while time.monotonic()<until:
                            lines=log.read_text(errors="replace").splitlines()
                            n=sum(bool(re.search(r"\[Server\] "+re.escape(marker)+r"$",line)) for line in lines)
                            if n==1:
                                r["witnesses"].append(dict(label=label,predicate=pred,marker=marker,attempt=attempt,ordinal=len(r["commands"])))
                                return
                            if n>1 or server.poll() is not None:raise RuntimeError("duplicate or dead server "+marker)
                            time.sleep(.1)
                    raise RuntimeError("missing native predicate "+label+" "+pred)
                def phase(cells,p,pred):
                    for c in cells:
                        try:witness(c["id"]+"_"+p,pred(c,p))
                        except Exception:
                            for k in ("measured","comparator","gate","dest","source","furnace","extract"):
                                if k in c:command(f"data get block {c[k]}")
                            time.sleep(.5)
                            raise
                try:
                    r["status"]=wait_server(server,777)
                    assert r["status"]["version"]["name"]=="26.3"
                    command("forceload add 0 0 31 31")
                    witness("READY","if loaded 1 70 3 if loaded 30 70 13 if loaded 3 70 31 if loaded 19 70 31")
                    command("fill 0 69 0 31 69 31 minecraft:stone")
                    command("fill 0 70 0 31 73 31 minecraft:air")
                    r["group_results"]={}
                    r["calibration"]=[]
                    def run_group(name,fn):
                        try:
                            fn()
                            r["group_results"][name]={"status":"PASS_BOUNDED"}
                        except Exception as e:
                            r["group_results"][name]={"status":"RED","error":repr(e)}
                    def furnace_group():
                        # Distinct recipe fixture. No direct product insertion.
                        for c in furnaces:
                            for s in furnace_setup(c):command(s)
                        phase(furnaces,"BASE",furnace_pred)
                        for c in furnaces:
                            item="raw_iron" if c["raw"] else "dirt"
                            command(f"item replace block {c['source']} container.0 with minecraft:{item} 1")
                        # Observe both fueled positive controls BEFORE negative controls.
                        # Positive completion makes a premature no-output negative impossible.
                        ordered=sorted(furnaces,key=lambda c:not(c["raw"] and c["fuel"]))
                        phase(ordered,"TREAT",furnace_pred)
                        for c in furnaces:
                            if c["raw"] and not c["fuel"]:command(f"item replace block {c['furnace']} container.1 with minecraft:coal 1")
                        ordered=sorted(furnaces,key=lambda c:not(c["raw"] and not c["fuel"]))
                        phase(ordered,"RECOVERY",furnace_pred)
                    run_group("furnace",furnace_group)
                    def calibration_group():
                        cells=[]
                        for block,x in enumerate((9,25)):
                            for z,(facing,order) in zip((19,23,27,31),itertools.product(("west","east"),("before","after"))):
                                cells.append(dict(id=f"C{block}Z{z}",facing=facing,order=order,
                                                  barrel=f"{x} 70 {z}",comp=f"{x+1} 70 {z}",wire=f"{x+2} 70 {z}",observed=[]))
                        r["calibration"]=cells
                        def fill(c):
                            for k in range(1,27):
                                command(f"item replace block {c['barrel']} container.{k} with minecraft:cobblestone 64")
                            command(f"item replace block {c['barrel']} container.0 with minecraft:iron_ingot 64")
                        for c in cells:
                            command(f"setblock {c['barrel']} minecraft:barrel")
                            if c["order"]=="before":fill(c)
                            command(f"setblock {c['wire']} minecraft:redstone_wire")
                            command(f"setblock {c['comp']} minecraft:comparator[facing={c['facing']},mode=compare]")
                            if c["order"]=="after":fill(c)
                        def measure(c,name,n):
                            # Sample after updates have settled; query original native block-entity data.
                            time.sleep(.4)
                            old=len(log.read_text(errors="replace").splitlines())
                            command(f"data get block {c['comp']}")
                            key=", ".join(c["comp"].split())+" has the following block data:"
                            end=time.monotonic()+3
                            data=None
                            while time.monotonic()<end:
                                for line in log.read_text(errors="replace").splitlines()[old:]:
                                    if key in line:
                                        m=re.search(r"OutputSignal: (\d+)",line)
                                        if m:data=int(m.group(1));break
                                if data is not None:break
                                time.sleep(.05)
                            if data is None:raise RuntimeError("no calibration readback "+c["id"]+" "+name)
                            pred=" ".join([dest_pred(c["barrel"],n),
                                f"if block {c['comp']} minecraft:comparator[facing={c['facing']},mode=compare]",
                                'if data block %s {OutputSignal:%d}'%(c["comp"],data),
                                f"if block {c['wire']} minecraft:redstone_wire[power={data}]"])
                            witness(c["id"]+"_"+name,pred)
                            c["observed"].append(data)
                        for c in cells:measure(c,"INITIAL",64)
                        for c in cells:command(f"item replace block {c['barrel']} container.0 with minecraft:iron_ingot 62")
                        for c in cells:measure(c,"NEAR",62)
                        for c in cells:command(f"item replace block {c['barrel']} container.0 with minecraft:iron_ingot 64")
                        for c in cells:measure(c,"FULL",64)
                        # Preregistered causal hypothesis: before-placement inventory can miss the initial update;
                        # later native changes must restore a west-facing sensor; reversed direction must stay off.
                        for c in cells:
                            v=c["observed"]
                            if c["facing"]=="east":
                                assert v==[0,0,0],(c["id"],v)
                            elif c["order"]=="after":
                                assert v==[15,14,15],(c["id"],v)
                            else:
                                assert v[0] in (0,15) and v[1:]==[14,15],(c["id"],v)
                    run_group("calibration",calibration_group)
                    def sensor_group():
                        for c in sensors:
                            for s in sensor_setup(c):command(s)
                        phase(sensors,"BASE",sensor_pred)
                        for c in sensors:command(f"item replace block {c['gate']} container.0 with minecraft:iron_ingot 1")
                        phase(sensors,"TREAT",sensor_pred)
                        for c in sensors:
                            if c["fill"]!=62:command(f"item replace block {c['measured']} container.0 with minecraft:iron_ingot 62")
                        phase(sensors,"RELEASE",sensor_pred)
                        for c in sensors:
                            if not c["threshold"]:command(f"setblock {c['reference']} minecraft:redstone_block")
                        phase(sensors,"RECOVERY",sensor_pred)
                    if r["group_results"]["calibration"]["status"]=="PASS_BOUNDED":
                        run_group("sensor",sensor_group)
                    else:r["group_results"]["sensor"]={"status":"NOT_RUN","reason":"calibration RED"}
                    command("save-all flush");command("stop")
                    r["exit_code"]=server.wait(timeout=45)
                    assert r["exit_code"]==0
                finally:
                    if server.poll() is None:
                        try:send(server,"stop");server.wait(timeout=20)
                        except Exception:server.kill();server.wait(timeout=10)
        lines=log.read_text(errors="replace").splitlines()
        assert len(r["witnesses"])==97, r["group_results"]
        assert all(sum(l.endswith("[Server] "+v["marker"]) for l in lines)==1 for v in r["witnesses"])
        assert not any("/ERROR]" in l for l in lines)
        assert sum("Saved the game" in l for l in lines)==sum("Stopping server" in l for l in lines)==1
        assert all(g["status"]=="PASS_BOUNDED" for g in r["group_results"].values()),r["group_results"]
        r["result"]="PASS_BOUNDED"
    except Exception as e:
        r["error"]=repr(e);raise
    finally:
        r["elapsed_seconds"]=round(time.monotonic()-start,3)
        if log.exists():r["server_log_sha256"]=hash_file(log)
        (out/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
        print(json.dumps({k:v for k,v in r.items() if k not in ("commands","witnesses","sensors","furnaces")},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--evidence",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.evidence,a.out)
