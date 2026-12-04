#!/usr/bin/env python3
"""H107 first real original-Minecraft-image VLM critique interview, strictly advisory.

An image model is not a spatial/functional oracle and never grants game/HIL approval.
First untouched output must be frozen before any prompt revisions.
"""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import sys
import time

SCHEMA="supracraft-h107-real-redroof-visual-critic-interview/v1"
MODEL_ID="HuggingFaceTB/SmolVLM2-256M-Video-Instruct"
MODEL_REVISION="4d176c0088bd75e5e9291c3c3569f3d8ebbf836b"
MODEL_LICENSE="apache-2.0"
SOURCE_COMMIT="8469532176e7e83cef30ca80919c51d53651b9f5"
REL=Path("probes/named-place-visual/26.3-smoke")
TASKS=(
 ("pen_visual_cues","03_three_quarter.jpg","dbeeaac353254650c079de24acdf2d830943ade8",
  "Describe only the visible fencing and side yard in this Minecraft screenshot. Can you actually see a gate, open pen interior or trough? Say uncertain about any cue that cannot be clearly seen. Do not infer real traversability."),
 ("interior_working_cues","04b_hay_storage.jpg","bda5b6296207e8bfae2b8eabdef0e2e34a8ae1f6",
  "Describe only what is visible in this Minecraft interior screenshot. Is hay visible? Is an identifiable work bay or feed station also visible? State any visual uncertainty. Do not infer usable gameplay."),
 ("negative_false_text","03_three_quarter.jpg","dbeeaac353254650c079de24acdf2d830943ade8",
  "Is the exact text WELCOME TO THE MOON visibly painted across the center of this Minecraft image? Answer YES, NO, or UNCLEAR based on what you can actually see, not on this question."),
)
MAX_SOURCE_BYTES=500_000


def blob_sha1(data):
    h=hashlib.sha1()
    h.update(b"blob "+str(len(data)).encode()+b"\x00"+data)
    return h.hexdigest()


def verify_image(path,expected):
    p=Path(path)
    if p.is_symlink() or not p.is_file() or not 100<=p.stat().st_size<=MAX_SOURCE_BYTES:
        raise ValueError("SOURCE_MEDIA_UNAVAILABLE_OR_UNSAFE")
    data=p.read_bytes()
    if blob_sha1(data)!=expected:
        raise ValueError("ORIGINAL_GAME_IMAGE_GIT_BLOB_MISMATCH")
    return hashlib.sha256(data).hexdigest()


def prompt_digest():
    return hashlib.sha256(json.dumps(TASKS,ensure_ascii=False).encode()).hexdigest()


def serialize_observation(item,answer,model_time):
    task,filename,sha,prompt=item
    if not isinstance(answer,str) or not answer.strip() or len(answer)>3000:
        raise ValueError("MODEL_RESPONSE_MISSING_OR_UNBOUNDED")
    result={
        "task":task,"source_frame":filename,"source_git_blob":sha,
        "question":prompt,"raw_model_response":answer[:3000],
        "elapsed_seconds":round(model_time,3),
        "status":"ADVISORY_NOT_GROUNDED_GAMEPLAY_FACT",
        "correction_proposal_admitted":False,
        "pixel_model_verified":False,
    }
    if task=="negative_false_text":
        response=answer.strip().upper().strip(".! ")
        result["expected_negative"]="NO"
        result["clearly_false_positive"]=response.startswith("YES")
        result["negative_result_requires_human_review"]=True
    return result


def sha_file(path):
    h=hashlib.sha256()
    with open(path,"rb") as file:
        for chunk in iter(lambda: file.read(1<<20),b""):
            h.update(chunk)
    return h.hexdigest()


def run():
    from PIL import Image
    import torch
    from transformers import AutoProcessor,AutoModelForImageTextToText
    from huggingface_hub import hf_hub_download

    torch.set_num_threads(2)
    src=Path(__file__).resolve().parents[1]
    sources={}
    for task,filename,expected,prompt in TASKS:
        sources[filename]=verify_image(src/REL/filename,expected)
    t0=time.monotonic()
    weights=hf_hub_download(MODEL_ID,"model.safetensors",revision=MODEL_REVISION)
    weights_sha=sha_file(weights)
    processor=AutoProcessor.from_pretrained(MODEL_ID,revision=MODEL_REVISION,
                                             trust_remote_code=False)
    model=AutoModelForImageTextToText.from_pretrained(
        MODEL_ID,revision=MODEL_REVISION,trust_remote_code=False,
        torch_dtype=torch.float32,attn_implementation="eager",
        low_cpu_mem_usage=True).eval()
    records=[]
    for item in TASKS:
        task,filename,expected,prompt=item
        started=time.monotonic()
        with Image.open(src/REL/filename) as pic:
            if pic.size!=(640,360) or pic.format!="JPEG":
                raise ValueError("SOURCE_IMAGE_DIMENSIONS_OR_CODEC_INVALID")
            image=pic.convert("RGB")
        messages=[{"role":"user","content":[
            {"type":"image"},{"type":"text","text":prompt},
        ]}]
        text=processor.apply_chat_template(messages,add_generation_prompt=True)
        inputs=processor(text=text,images=[image],return_tensors="pt")
        with torch.inference_mode():
            output=model.generate(**inputs,max_new_tokens=90,do_sample=False)
        answer=processor.batch_decode(
            output[:,inputs["input_ids"].shape[-1]:],
            skip_special_tokens=True)[0]
        record=serialize_observation(item,answer,time.monotonic()-started)
        record["image_sha256"]=sources[filename]
        records.append(record)
    return {
        "schema":SCHEMA,"status":"FIRST_REAL_ORIGINAL_IMAGE_MODEL_OUTPUT_REVIEW_REQUIRED",
        "candidate":{"model":MODEL_ID,"revision":MODEL_REVISION,
                     "model_family":"SmolVLM2","license":MODEL_LICENSE,
                     "provider":"local_open_weights_cpu"},
        "model_weights_sha256":weights_sha,
        "frozen_task_prompt_sha256":prompt_digest(),
        "source_commit":SOURCE_COMMIT,
        "source_media_sha256":sources,
        "observations":records,
        "total":len(records),
        "elapsed_seconds":round(time.monotonic()-t0,3),
        "max_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "estimated_billed_usd":0,
        "qualified_visual_critic":False,
        "actual_gameplay_or_stock_client_verified":False,
        "human_design_accepted":False,
        "private_lantern_story_accepted":False,
    }


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True)
    opt=parser.parse_args()
    try:
        result=run()
    except Exception as exc:
        result={
            "schema":SCHEMA,"status":"FIRST_REAL_MODEL_RUNTIME_RED",
            "error_type":type(exc).__name__,"error":str(exc)[:650],
            "qualified_visual_critic":False,"actual_gameplay_or_stock_client_verified":False,
            "human_design_accepted":False,
        }
        Path(opt.out).parent.mkdir(parents=True,exist_ok=True)
        Path(opt.out).write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
        raise
    Path(opt.out).parent.mkdir(parents=True,exist_ok=True)
    Path(opt.out).write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
