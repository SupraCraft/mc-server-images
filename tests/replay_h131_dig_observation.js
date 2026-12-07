'use strict'
// Execute only the named source functions under controlled fake packet/filesystem inputs.
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const src = fs.readFileSync(path.join(__dirname, '../tools/probe_ordinary_harvest_craft_263.js'), 'utf8')
function between(a,b) {
  const start = src.indexOf(a), end = src.indexOf(b,start)
  assert(start >= 0 && end > start)
  return src.slice(start,end)
}
const handler = between("bot._client.on('packet'","function save()")
const save = between("function save()","function finish(code)")
const mark = between("function mark(n)","function count(n)")
const observe = between("async function observeDigOracle(){","bot.on('error',")
async function trial(disposition,timing){
  const result={wire_feedback:[],positions:[]}
  let event,clock=0
  const disk={}
  const bot={_client:{on:(n,cb)=>event=cb}}
  const io={writeFileSync:(p,v)=>disk[p]=v,renameSync:(a,b)=>{disk[b]=disk[a];delete disk[a]},readFileSync:()=>disposition+"\n"}
  const fakePath={join:(...xs)=>xs.join("/")}
  const ack=seq=>{clock+=10;event({sequenceId:seq},{name:"acknowledge_player_digging"})}
  const gate=async(name,timeout)=>{assert.equal(name,"dig.observed");assert.equal(timeout,70000);if(timing==="after")ack(2)}
  const api=Function("bot","result","Date","started","fs","path","root","gate","at","position",
    [handler,save,mark,observe,"return {mark,observeDigOracle}"].join("\n"))(bot,result,{now:()=>clock},0,io,fakePath,"tmp",gate,()=>"oak_log",label=>result.positions.push(label))
  ack(1)
  if(timing==="before")ack(2)
  api.mark("dig.ready")
  const before=JSON.parse(disk["tmp/bot.json"]).wire_feedback.map(x=>x.sequence)
  let allowed,err
  try{allowed=await api.observeDigOracle()}catch(e){err=e.message}
  const after=JSON.parse(disk["tmp/bot.json"])
  const expected=timing==="never"?[1]:[1,2]
  const valid=["AIR_CONFIRMED","LOG_RETAINED","UNKNOWN"].includes(disposition)
  const pass=valid ? allowed===(disposition==="AIR_CONFIRMED") && after.native_oracle_disposition===disposition &&
    JSON.stringify(after.wire_feedback.map(x=>x.sequence))===JSON.stringify(expected) &&
    after.client_after_native_oracle==="oak_log" && disk["tmp/dig.observed.ready"]==="ready\n"
    : err==="invalid native observation disposition" && !disk["tmp/dig.observed.ready"]
  return {disposition,timing,before,after:after.wire_feedback.map(x=>x.sequence),allowed,err,pass}
}
Promise.all(["AIR_CONFIRMED","LOG_RETAINED","UNKNOWN","bogus"].flatMap(d=>["before","after","never"].map(t=>trial(d,t))))
  .then(rows=>{
    console.log(JSON.stringify({scope:"actual source helper, simulated packets",passed:rows.filter(x=>x.pass).length,total:rows.length,rows},null,2))
    assert(rows.every(x=>x.pass))
  }).catch(e=>{console.error(e);process.exitCode=1})
