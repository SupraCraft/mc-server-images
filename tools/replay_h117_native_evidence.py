"""Independently replay H115/H116 original public GHA artifacts, no server boot."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

from PIL import Image, ImageChops

PINS = {
    15832432209: '7ea7a0588fea599c06abc273f58def0a2cc814f563cf012057c07df87eadc2a9',
    15855391482: '1f30d5f0ee67f1f5f04c5da3d6a307ee8f611bd643de9eba03c72d1a0b4811e4',
    15854242229: '80f9fd44164ee350422f65b7f189fd7512a3002969caac3b1f70f9b4528d29af',
    15855523348: '43ca99af2d3e8331172dc3bc9f26d50851a66e27aa9c515904a23221a6cb1344',
}
INFO = re.compile(r'^\[\d{2}:\d{2}:\d{2}\] \[Server thread/INFO\]: (.*)$')
POS = re.compile(r'^(?:System chat: )?[^:\[\]\r\n]+ has the following entity data: \[([^\]]+)\]$')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def opened(directory, artifact):
    path = directory / f'github-actions-artifact-{artifact}.zip'
    data = path.read_bytes()
    require(sha(data) == PINS[artifact], f'archive digest mismatch {artifact}')
    z = zipfile.ZipFile(io.BytesIO(data))
    require(len(z.namelist()) == len(set(z.namelist())) and z.testzip() is None, 'duplicate/bad archive entry')
    return z


def messages(data):
    return [m[1] for l in data.decode().splitlines() if (m := INFO.fullmatch(l))]


def packet_rows(z, cell):
    return [json.loads(line) for line in z.read(cell+'/packets.ndjson').splitlines()]


def run(directory):
    result = {'schema':'h117-native-evidence-independent-replay/v1', 'zip_pins':PINS,
              'images':[], 'workbay':[], 'animals':[], 'human_accepted':False,
              'audio_waveform_captured':False, 'native_aabb_measured':False}
    with opened(directory,15832432209) as z:
        r=json.loads(z.read('qa/comparison.json'))
        require(sha(z.read('qa/workbay-review-preview.jpg'))==r['review_preview_sha256'],'preview digest')
        require(sha(z.read('qa/workbay-v2-v3-contact.jpg'))==r['contact_sha256'],'contact digest')
        require(len(r['frames'])==4 and r['visual_accepted'] is False,'visual scope')
        for f in r['frames']:
            a,b=(z.read(f'{side}/{f["name"]}.jpg') for side in ('baseline','candidate'))
            require(sha(a)==f['v2_sha256'] and sha(b)==f['v3_sha256'] and f['matched_pose'] is True,'frame identity')
            x,y=(Image.open(io.BytesIO(raw)).convert('RGB') for raw in (a,b))
            require(x.size==y.size==(640,360),'unexpected image size')
            diff=ImageChops.difference(x,y)
            delta=round(sum(max(v)>12 for v in diff.getdata())/(640*360),5)
            require(delta==f['fraction_rgb_delta_gt12'],'pixel delta mismatch')
            result['images'].append({'name':f['name'],'size':list(x.size),'v2_sha256':sha(a),'v3_sha256':sha(b),'fraction_rgb_delta_gt12':delta})
        for side in ('baseline','candidate'):
            log=messages(z.read(side+'/server.log'))
            require(log.count('[Not Secure] [Server] SUPRACRAFT_REDROOF_THRESHOLD_OK')==1,'missing or duplicate threshold witness')
        result['preview_sha256']=r['review_preview_sha256']; result['contact_sha256']=r['contact_sha256']
    with opened(directory,15855391482) as z:
        for cell in ('000','111'):
            r=json.loads(z.read(cell+'/receipt.json')); c=json.loads(z.read(cell+'/client.json')); p=packet_rows(z,cell)
            log=z.read(cell+'/server.log'); m=messages(log)
            require(sha(log)==r['transcript_sha256'],'workbay transcript digest')
            require(m.count('[Not Secure] [Server] H115_USE_INITIAL')==1 and m.count('[Not Secure] [Server] H115_USE_OFFICIAL_TRANSFER')==1,'workbay witnesses')
            require(m.index('[Not Secure] [Server] H115_USE_INITIAL')<m.index('[Not Secure] [Server] H115_USE_OFFICIAL_TRANSFER'),'workbay witness order')
            require(c['container_before']==1 and c['container_after']==0 and c['window_player_after']==1 and c['inventory_while_window_open']==0 and c['inventory_after']==1 and c['official_witness_seen'] is True,'client counts')
            acts=[x for x in p if x['direction']=='client_send' and x['name'] in ('block_place','use_item_on','window_click','container_click','close_window')]
            require([x['name'] for x in acts]==['block_place','window_click','window_click','close_window'],'activation/click/close sequence')
            require(acts[0]['data']['location']=={'x':-6,'y':70,'z':-1} and [x['data']['slot'] for x in acts[1:3]]==[0,27],'transfer target/slots')
            require(acts[1]['data']['cursorItem']['itemCount']==1 and acts[2]['data']['changedSlots'][0]['item']['itemCount']==1 and acts[2]['data']['cursorItem']['itemCount']==0,'one-item transfer trace')
            require(not any(x['direction']=='client_send' and x['name'] in ('chat','chat_command') for x in p),'unexpected client command')
            sounds=[x for x in p if x['direction']=='server_to_client' and x['name']=='sound_effect']
            require(len(sounds)==2 and [s['data']['sound']['soundId'] for s in sounds]==[141,140],'sound event identity')
            require(acts[0]['at']<=sounds[0]['at']<=acts[1]['at']<=acts[2]['at']<=acts[3]['at']<=sounds[1]['at'],'sound chronology')
            result['workbay'].append({'cell':cell,'transcript_sha256':sha(log),'client_transfer':True,'server_witness':True,'sound_events':[{**s['data'],'delay_from_action_ms':s['at']-act['at']} for s,act in zip(sounds,(acts[0],acts[-1]))]})
    for artifact in (15854242229,15855523348):
        with opened(directory,artifact) as z:
            for file in sorted(n for n in z.namelist() if n.endswith('/receipt.json')):
                r=json.loads(z.read(file)); cell=r['cell']; log=z.read(file.replace('receipt.json','server.log')); m=messages(log)
                require(sha(log)==r['log_sha256'],'animal transcript digest')
                require(r['registry_dimensions']['width']==.9 and r['required_center_z']==7.5,'width assumption drift')
                require(len(r['samples'])==20,'sample count')
                observed=[]
                for i,row in enumerate(r['samples']):
                    marker=f'[Not Secure] [Server] H116_ANIMAL_{cell.replace("-","_")}_{i:02}'
                    marks=[marker+'_'+k for k in ('BEGIN','HEALTH','END')]
                    require(all(m.count(k)==1 for k in marks),'sample marker uniqueness')
                    begin,health,end=(m.index(k) for k in marks)
                    require(begin<health<end,'sample envelope order')
                    pos=[p for l in m[health+1:end] if (p:=POS.fullmatch(l))]
                    require(len(pos)==1,'one native coordinate per sample')
                    point=[float(v.strip().rstrip('dD')) for v in pos[0][1].split(',')]
                    require(point==row['position'],'raw coordinate vs receipt mismatch')
                    observed.append(point)
                require(not any(p['name'] in ('chat','chat_command','block_place','use_item_on') for p in packet_rows(z,cell)),'unexpected lure action')
                max_z=max(p[2] for p in observed); proxy=sum(p[2]>=7.5 and -14<=p[0]<=-13 and 69.8<=p[1]<=70.2 for p in observed)
                require(max_z==r['max_z'] and bool(proxy)==r['clearance_proxy_observed'],'animal summary mismatch')
                result['animals'].append({'block':r['block'],'cell':cell,'samples':len(observed),'max_z':max_z,'clearance_proxy_samples':proxy,'transcript_sha256':sha(log)})
    require(len(result['animals'])==8,'incomplete blocked experiment')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path);a=p.parse_args()
    print(json.dumps(run(a.directory),indent=2,sort_keys=True))


if __name__=='__main__':
    main()
