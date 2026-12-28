"""Insert the trial only in a clean disposable checkout on a public test runner."""
from pathlib import Path
import hashlib
import os

if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("WORKBAY_INTERACTION_TRIAL") != "1":
    raise SystemExit("trial runner only")
p=Path(__file__).with_name("probe_named_place_visual.js")
raw=p.read_bytes()
if hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest() != "3d57381f9a8ad3cc7af6b6eb6d6a9bfdffb23aee":
    raise SystemExit("viewer source changed")
needle="    fs.writeFileSync(resultFile, JSON.stringify(result, null, 2)"
source=raw.decode()
if source.count(needle)!=1:
    raise SystemExit("ambiguous viewer result")
p.write_text(source.replace(needle,"    result.workbayTrial = await require('./workbay_interactions.cjs')(bot, Vec3, sleep)\n"+needle))
