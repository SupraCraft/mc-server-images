#!/usr/bin/env python3
"""H118 official Minecraft 26.3 barrel OGG -> decoded PCM *metrics*, $0 CPU.

This measures genuine developer-delivered sound asset bytes and a pinned
decoder, NOT sound actually emitted by the stock client in the H116 world.
Never distributes Mojang OGG/PCM or makes human hearing/stock-HIL claims.
"""
import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

SCHEMA="supracraft.h118-mojang-barrel-waveform-asset/v1"
EXPECTED_VERSION="26.3"
EXPECTED_SERVER_SHA256="d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64"
EXPECTED_METADATA_SHA256="061edddc346be236acf38f51b63c2361b084ae7b0d7ca15367242f99b1596839"
EVENTS={
    "block.barrel.open":("minecraft/sounds/block/barrel/open1.ogg",
                         "minecraft/sounds/block/barrel/open2.ogg"),
    "block.barrel.close":("minecraft/sounds/block/barrel/close.ogg",),
}
# Prior H117 independently examined packet stream and inherited protocol table.
# These are NOT native-jar registry extraction; wire holder n-1 mapping.
WIRE_HOLDER_EXPECTED={"block.barrel.open":141,"block.barrel.close":140}
ALLOWED_ASSET_HOSTS={"resources.download.minecraft.net"}
ALLOWED_META_HOSTS={"piston-meta.mojang.com","launchermeta.mojang.com"}
MAX_INDEX_BYTES=12_000_000
MAX_ASSET_BYTES=1_000_000
MAX_PCM_BYTES=2_000_000


def digest(b,algorithm="sha256"):
    return hashlib.new(algorithm,b).hexdigest()


def get_url(url,hosts,limit):
    parsed=urllib.parse.urlparse(url)
    if parsed.scheme!="https" or parsed.username or parsed.password or parsed.port or parsed.hostname not in hosts:
        raise ValueError("UNAUTHORIZED_URL_ORIGIN")
    req=urllib.request.Request(url,headers={"User-Agent":"SupraCraft-H118-public-source-qualification/1"})
    with urllib.request.urlopen(req,timeout=45) as response:
        final=urllib.parse.urlparse(response.geturl())
        if final.scheme!="https" or final.hostname not in hosts:
            raise ValueError("UNAUTHORIZED_REDIRECT")
        raw=response.read(limit+1)
    if not raw or len(raw)>limit:
        raise ValueError("REMOTE_SOURCE_UNBOUNDED")
    return raw


def check_index(index):
    if not isinstance(index,dict) or not isinstance(index.get("objects"),dict):
        raise ValueError("OFFICIAL_INDEX_SCHEMA_INVALID")
    found={}
    for path in ["minecraft/sounds.json",*(p for v in EVENTS.values() for p in v)]:
        obj=index["objects"].get(path)
        if not isinstance(obj,dict):
            raise ValueError("EXPECTED_SOUND_ASSET_NOT_INDEXED:"+path)
        sh=obj.get("hash")
        sz=obj.get("size")
        if not isinstance(sh,str) or not re.fullmatch(r"[a-f0-9]{40}",sh) or type(sz)is not int or not 1<=sz<=MAX_ASSET_BYTES:
            raise ValueError("SOUND_ASSET_HASH_OR_SIZE_INVALID:"+path)
        found[path]={"sha1":sh,"size":sz}
    return found


def get_asset(path,spec):
    sha=spec["sha1"]
    url="https://resources.download.minecraft.net/"+sha[:2]+"/"+sha
    raw=get_url(url,ALLOWED_ASSET_HOSTS,MAX_ASSET_BYTES)
    if len(raw)!=spec["size"] or digest(raw,"sha1")!=sha:
        raise ValueError("MOJANG_SOUND_OBJECT_DIGEST_MISMATCH:"+path)
    return raw


def check_sound_definitions(definitions):
    if not isinstance(definitions,dict):
        raise ValueError("SOUNDS_JSON_NOT_MAP")
    mapping={}
    for key,paths in EVENTS.items():
        event=definitions.get(key)
        if not isinstance(event,dict) or not isinstance(event.get("sounds"),list):
            raise ValueError("SOUND_EVENT_MISSING:"+key)
        actual=[]
        for entry in event["sounds"]:
            name=entry if isinstance(entry,str) else entry.get("name") if isinstance(entry,dict) else None
            if not isinstance(name,str):
                raise ValueError("EVENT_ENTRY_NAME_INVALID")
            if name.startswith("minecraft:"):
                name=name[10:]
            actual.append("minecraft/sounds/"+name+".ogg")
        if set(actual)!=set(paths) or len(actual)!=len(paths):
            raise ValueError("EVENT_TO_ASSET_MAPPING_MISMATCH:"+key)
        mapping[key]=actual
    return mapping


def validate_h116_original(receipt):
    if receipt.get("schema")!="h116-native-workbay-corrected-first-pass/v1" or receipt.get("run_id")!=47361857548:
        raise ValueError("H116_ORIGINAL_RUN_IDENTITY_MISMATCH")
    records=receipt.get("stdout")
    if not isinstance(records,list) or len(records)!=2:
        raise ValueError("H116_ORIGINAL_CELLS_MISSING")
    observed={}
    for text in records:
        raw=json.loads(text)
        cell=raw.get("cell")
        stats=raw.get("observed",{})
        if cell in observed or cell not in ("000","111") or raw.get("status")!="PASS_BOUNDED_ORDINARY_PLAYER_WORKBAY_TRANSFER":
            raise ValueError("H116_ORIGINAL_TREATMENT_MISMATCH")
        if stats.get("sound_packet_count")!=2 or stats.get("audio_waveform_captured") is not False:
            raise ValueError("H116_RAW_PACKET_OR_WAVEFORM_CLAIM_INCORRECT")
        if stats.get("actual_activation_packets")!=1 or stats.get("actual_close_packets")!=1:
            raise ValueError("H116_ACTUAL_PLAYER_ACTION_MISSING")
        observed[cell]={"sound_packets":2,"actual_activation":1,"actual_close":1}
    return observed


def pcm_metrics(raw):
    if len(raw)%2 or not 100<len(raw)<=MAX_PCM_BYTES:
        raise ValueError("DECODED_PCM_SIZE_INVALID")
    samples=array("h")
    samples.frombytes(raw)
    if sys.byteorder!="little":
        samples.byteswap()
    peak=max(abs(v) for v in samples)
    if peak<=32:
        raise ValueError("SILENT_OR_UNDECODED_OFFICIAL_SOUND")
    energy=sum(int(v)*int(v) for v in samples)
    rms=math.sqrt(energy/len(samples))/32768
    if not 0<rms<=1:
        raise ValueError("PCM_RMS_INVALID")
    return {
        "sample_rate_hz":48000,"channels":1,"pcm16_samples":len(samples),
        "duration_ms":round(len(samples)/48,3),
        "max_absolute_sample":peak,
        "rms_fraction":round(rms,7),
        "pcm16_sha256":digest(raw),
        "original_audio_embedded":False,
    }


def decode(raw,tool="ffmpeg"):
    with tempfile.TemporaryDirectory(prefix="supracraft-h118-licensed-audio-") as root:
        path=Path(root)/"sound.ogg"
        path.write_bytes(raw)
        proc=subprocess.run([tool,"-hide_banner","-nostdin","-loglevel","error",
                "-i",str(path),"-map","0:a:0","-ar","48000","-ac","1",
                "-f","s16le","-acodec","pcm_s16le","-"],
                capture_output=True,timeout=24)
        if proc.returncode!=0:
            raise ValueError("OFFICIAL_SOUND_DECODE_FAILED:"+proc.stderr.decode("utf-8","replace")[-350:])
        return pcm_metrics(proc.stdout)


def run(edition,original):
    if edition.get("artifact_version_json",{}).get("id")!=EXPECTED_VERSION or edition["server_artifact"].get("sha256")!=EXPECTED_SERVER_SHA256:
        raise ValueError("PINNED_OFFICIAL_VERSION_OR_JAR_REQUIRED")
    historical=validate_h116_original(original)
    url=edition["launcher_entry"]["metadata_url"]
    metadata_raw=get_url(url,ALLOWED_META_HOSTS,2_000_000)
    if digest(metadata_raw)!=EXPECTED_METADATA_SHA256:
        raise ValueError("OFFICIAL_VERSION_METADATA_SHA256_CHANGED")
    metadata=json.loads(metadata_raw)
    if metadata.get("id")!=EXPECTED_VERSION:
        raise ValueError("MOJANG_METADATA_NOT_EXPECTED_RELEASE")
    asset_index=metadata.get("assetIndex",{})
    index_sha=asset_index.get("sha1")
    if not isinstance(index_sha,str) or not re.fullmatch(r"[a-f0-9]{40}",index_sha):
        raise ValueError("OFFICIAL_ASSET_INDEX_SHA1_MISSING")
    index_raw=get_url(asset_index["url"],ALLOWED_META_HOSTS,MAX_INDEX_BYTES)
    if digest(index_raw,"sha1")!=index_sha:
        raise ValueError("OFFICIAL_ASSET_INDEX_HASH_MISMATCH")
    catalog=check_index(json.loads(index_raw))
    definitions=json.loads(get_asset("minecraft/sounds.json",catalog["minecraft/sounds.json"]))
    mappings=check_sound_definitions(definitions)
    clips=[]
    for event,names in mappings.items():
        for name in names:
            raw=get_asset(name,catalog[name])
            if not raw.startswith(b"OggS"):
                raise ValueError("INDEXED_ASSET_NOT_OGG:"+name)
            waveform=decode(raw)
            clips.append({"event":event,"path":name,"asset_sha1":catalog[name]["sha1"],
                          "asset_bytes":catalog[name]["size"],"asset_sha256":digest(raw),
                          "waveform":waveform,"wire_sound_holder_id_from_H117":WIRE_HOLDER_EXPECTED[event]})
    return {
        "schema":SCHEMA,"status":"ACTUAL_OFFICIAL_AUDIO_ASSETS_DECODED_BOUNDED",
        "version":EXPECTED_VERSION,"official_version_metadata_sha256":EXPECTED_METADATA_SHA256,
        "asset_index_sha1":index_sha,"source_h116_run_id":47361857548,
        "source_h116_native_packet_counts":historical,"actual_asset_count":len(clips),
        "clips":clips,
        "audio_waveform_source":"mojang_official_indexed_ogg_decoded_with_ffmpeg",
        "client_spatial_mix_or_random_pitch_observed":False,
        "matched_exact_played_variant_to_packet":False,
        "real_stock_client_audio_capture":False,
        "private_lantern_accepted":False,"human_listening_accepted":False,
        "licensed_audio_bytes_published":False,
    }


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--version",required=True)
    p.add_argument("--h116",required=True)
    p.add_argument("--out",required=True)
    args=p.parse_args()
    try:
        report=run(json.loads(Path(args.version).read_text()),json.loads(Path(args.h116).read_text()))
    except (OSError,ValueError,TypeError,KeyError,subprocess.TimeoutExpired,urllib.error.URLError) as exc:
        report={"schema":SCHEMA,"status":"FIRST_OFFICIAL_ASSET_WAVEFORM_RED",
                "error_type":type(exc).__name__,"reason":str(exc)[:650],
                "real_stock_client_audio_capture":False,"private_lantern_accepted":False,
                "licensed_audio_bytes_published":False}
        Path(args.out).parent.mkdir(parents=True,exist_ok=True)
        Path(args.out).write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        raise
    Path(args.out).parent.mkdir(parents=True,exist_ok=True)
    Path(args.out).write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(json.dumps(report,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
