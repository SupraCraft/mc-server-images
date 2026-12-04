#!/usr/bin/env python3
"""Actual ordinary-player traversal and barrel withdrawal, public fixture only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from h115_redroof_flush_workbay import treatment, checks, observe, SERVER_SHA256
from h108_redroof_v2_candidate import commands
from probe_named_place_visual_26_3 import build_barn_fixture,write_server_config,wait_server,send,PORT
from smoke_vanilla_runtime import download_verified_server

BOT="SupraCraftBay"
CELLS=("000","111")


def wait_file(path,proc,timeout=70):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if path.is_file():return
        if proc.poll() is not None:raise RuntimeError("client exited before "+path.name)
        time.sleep(.15)
    raise RuntimeError("timeout "+path.name)


def verify(result,trace,official):
    if result.get("schema")!="h115-workbay-client/v1" or result.get("protocol")!=777 or result.get("version")!="26.3" or result.get("player")!=BOT or result.get("error"):
        raise ValueError("client identity or status")
    if result.get("stock_client") is not False or official is not True or result.get("official_witness_seen") is not True:
        raise ValueError("authority or server witness")
    if result.get("window_closed") is not True:
        raise ValueError("window not closed")
    for field,want in (("inventory_before",0),("container_before",1),("window_player_before",0),
                       ("window_player_after",1),("inventory_after",1),("container_after",0)):
        if type(result.get(field)) is not int or result[field]!=want:raise ValueError("transfer mismatch "+field)
    for field in ("start","aisle","station"):
        p=result.get(field)
        if not isinstance(p,list) or len(p)!=3 or not all(type(v) in (int,float) and -1000<v<1000 for v in p):
            raise ValueError("invalid path")
    start,aisle,station=(result[k] for k in ("start","aisle","station"))
    if not (abs(start[0]-.5)<.6 and 8.5<start[2]<10.5 and abs(aisle[0]-.5)<.8 and -2<aisle[2]<0 and -4.7<station[0]<-2.9 and -2.2<station[2]<.3):
        raise ValueError("wrong route")
    outbound=[p for p in trace if p.get("direction")=="client_send"]
    if any(p.get("name") in ("chat","chat_command") for p in outbound):
        raise ValueError("client command")
    activation=[i for i,p in enumerate(outbound) if p.get("name") in ("block_place","use_item_on") and p.get("data",{}).get("location")=={"x":-6,"y":70,"z":-1}]
    clicks=[i for i,p in enumerate(outbound) if p.get("name") in ("window_click","container_click")]
    closes=[i for i,p in enumerate(outbound) if p.get("name")=="close_window"]
    if not activation or not clicks or not closes or not min(activation)<min(clicks)<=max(clicks)<max(closes):
        raise ValueError("missing or out-of-order ordinary activation, click and close")
    sounds=[p for p in trace if p.get("direction")=="server_to_client" and "sound" in p.get("name","")]
    return {"start":start,"aisle":aisle,"station":station,
            "actual_activation_packets":len(activation),"actual_window_clicks":len(clicks),
            "actual_close_packets":len(closes),"window_player_after":result["window_player_after"],
            "inventory_while_window_open":result.get("inventory_while_window_open"),
            "inventory_after_close":result["inventory_after"],
            "sound_packet_count":len(sounds),"sound_packet_names":sorted({p["name"] for p in sounds}),
            "audio_waveform_captured":False,"human_accepted":False}


def run(cell,evidence,out):
    out.mkdir(parents=True,exist_ok=True)
    receipt={"schema":"h115-workbay-native-use/v1","cell":cell,"status":"FIRST_RED",
             "private_lantern_accepted":False,"stock_client_accepted":False,"human_accepted":False}
    log=out/"server.log"
    try:
        version=evidence["artifact_version_json"]
        if version["id"]!="26.3" or version["protocol_version"]!=777:raise ValueError("version drift")
        with tempfile.TemporaryDirectory(prefix="h115-use-"+cell+"-") as tmp:
            root=Path(tmp);jar=root/"server.jar"
            download_verified_server(evidence,jar)
            if hashlib.sha256(jar.read_bytes()).hexdigest()!=SERVER_SHA256:raise ValueError("jar drift")
            receipt["jar_sha256"]=SERVER_SHA256
            write_server_config(root)
            props=root/"server.properties";props.write_text(props.read_text().replace("max-players=4","max-players=1")+"server-ip=127.0.0.1\n")
            stream=log.open("x",encoding="utf-8")
            server=subprocess.Popen(["java","-Xms512M","-Xmx1536M","-jar",str(jar),"nogui"],cwd=root,stdin=subprocess.PIPE,stdout=stream,stderr=subprocess.STDOUT,text=True)
            bot=None;botlog=(out/"bot.log").open("x",encoding="utf-8")
            env=dict(os.environ,MC_PORT=str(PORT),H115_READY=str(root/"ready"),H115_SETUP=str(root/"setup"),
                     H115_TRANSFER=str(root/"transfer"),H115_VERIFIED=str(root/"verified"),
                     H115_RESULT=str(out.resolve()/"client.json"),H115_TRACE=str(out.resolve()/"packets.ndjson"))
            try:
                wait_server(server,777)
                build_barn_fixture(server)
                for command in commands()+treatment(cell):send(server,command)
                for group,pred in checks(cell).items():observe(server,log,"H115_USE_GEOMETRY_"+group.upper(),pred)
                send(server,"item replace block -6 70 -1 container.0 with minecraft:wheat 1")
                bot=subprocess.Popen(["node",str(Path(__file__).with_name("h115_workbay_client.js"))],env=env,stdout=botlog,stderr=subprocess.STDOUT)
                wait_file(root/"ready",bot,45)
                send(server,f"gamemode survival {BOT}")
                send(server,f"tp {BOT} 0.5 70 9.5 180 0")
                observe(server,log,"H115_USE_INITIAL",[f"if entity @a[name={BOT},gamemode=survival,x=0,y=69,z=8,dx=1,dy=3,dz=3]",
                    "if items block -6 70 -1 container.0 minecraft:wheat",
                    f"unless items entity {BOT} inventory.* minecraft:wheat",
                    f"unless items entity {BOT} hotbar.* minecraft:wheat"])
                (root/"setup").write_text("ready\n")
                wait_file(root/"transfer",bot)
                # MaxCount=0 is the official read-only item count; removes nothing.
                send(server,"scoreboard objectives add h115_use dummy")
                send(server,f"execute store result score #wheat h115_use run clear {BOT} minecraft:wheat 0")
                observe(server,log,"H115_USE_OFFICIAL_TRANSFER",[f"if entity @a[name={BOT},gamemode=survival,x=-5,y=69,z=-2,dx=2,dy=3,dz=3]",
                    "unless items block -6 70 -1 container.* minecraft:wheat","if score #wheat h115_use matches 1"])
                receipt["server_transfer_observed"]=True
                (root/"verified").write_text("verified\n")
                if bot.wait(timeout=15)!=0:raise RuntimeError("client nonzero exit")
                result=json.loads((out/"client.json").read_text())
                packets=[json.loads(line) for line in (out/"packets.ndjson").read_text().splitlines()]
                receipt["observed"]=verify(result,packets,True)
                send(server,"save-all flush");send(server,"stop")
                if server.wait(timeout=45)!=0:raise RuntimeError("server nonzero exit")
            finally:
                if bot is not None and bot.poll() is None:bot.kill();bot.wait(timeout=10)
                if server.poll() is None:server.kill();server.wait(timeout=10)
                stream.close();botlog.close()
        if b"/ERROR]:" in log.read_bytes():raise ValueError("server error")
        receipt["status"]="PASS_BOUNDED_ORDINARY_PLAYER_WORKBAY_TRANSFER"
    except Exception as exc:
        receipt.update(status="FIRST_RED",error=f"{type(exc).__name__}: {exc}")
        if (out/"bot.log").is_file():
            receipt["bot_log_tail"]=(out/"bot.log").read_text(encoding="utf-8",errors="replace")[-3000:]
        if (out/"client.json").is_file():
            receipt["client_result_tail"]=(out/"client.json").read_text(encoding="utf-8",errors="replace")[-3000:]
        raise
    finally:
        if log.exists():receipt["transcript_sha256"]=hashlib.sha256(log.read_bytes()).hexdigest()
        (out/"receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
        print(json.dumps(receipt,sort_keys=True))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cell",choices=CELLS,required=True)
    p.add_argument("--evidence",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.cell,json.loads(a.evidence.read_text()),a.out)


if __name__=="__main__":main()
