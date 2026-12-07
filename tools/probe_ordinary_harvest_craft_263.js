const fs=require('fs')
const path=require('path')
const mineflayer=require('mineflayer')
const {Vec3}=require('vec3')
const root=process.env.RDTE_HANDSHAKE
const arm=process.env.RDTE_ARM
const digFace=process.env.RDTE_DIG_FACE||'auto'
if(!root||!['present','absent'].includes(arm))throw new Error('fixture arguments')
const bot=mineflayer.createBot({host:'127.0.0.1',port:Number(process.env.MC_PORT),username:'SupraCraftProbe',auth:'offline',version:'26.3'})
const result={arm,dig_face:digFace,wire_dig:[],wire_feedback:[],stage:'connect',requested_version:'26.3',positions:[],actions:[],mineflayer_version:require('mineflayer/package.json').version}
let done=false
const started=Date.now()
const rawWrite=bot._client.write
bot._client.write=function(name,data){
  if(name==='block_dig'&&result.wire_dig.length<20)result.wire_dig.push({elapsed_ms:Date.now()-started,status:data.status,face:data.face,sequence:data.sequence,location:data.location})
  return rawWrite.call(this,name,data)
}
bot._client.on('packet',(data,meta)=>{
  if(result.wire_feedback.length>=40)return
  if(meta.name==='acknowledge_player_digging')result.wire_feedback.push({elapsed_ms:Date.now()-started,name:meta.name,sequence:data.sequenceId})
  else if(meta.name==='block_change'&&data.location&&data.location.x===0&&data.location.y===70&&data.location.z===4)result.wire_feedback.push({elapsed_ms:Date.now()-started,name:meta.name,location:data.location,type:data.type})
})
function save(){const p=path.join(root,'bot.json');fs.writeFileSync(p+'.tmp',JSON.stringify(result));fs.renameSync(p+'.tmp',p)}
function finish(code){if(done)return;done=true;bot.clearControlStates();save();try{bot.quit('fixture complete')}catch{};setTimeout(()=>process.exit(code),250)}
function mark(n){save();fs.writeFileSync(path.join(root,n),'ready\n')}
function count(n){return bot.inventory.items().filter(i=>i.name===n).reduce((a,i)=>a+i.count,0)}
function at(x,y,z){const b=bot.blockAt(new Vec3(x,y,z));return b?b.name:null}
function position(label){result.positions.push({label,xyz:bot.entity.position.toArray()})}
async function until(test,label,timeout=30000){const end=Date.now()+timeout;while(Date.now()<end){if(test())return;await new Promise(r=>setTimeout(r,100))}throw new Error(label)}
async function walk(x,z){
  const end=Date.now()+30000
  try{
    while(Date.now()<end){
      const p=bot.entity.position
      if(Math.hypot(p.x-x,p.z-z)<0.65)return
      await bot.lookAt(new Vec3(x,p.y+1.62,z),true)
      bot.setControlState('forward',true)
      await bot.waitForTicks(2)
    }
    position('walk_timeout');throw new Error('walking timeout')
  }finally{bot.clearControlStates()}
}
async function gate(name,timeout=30000){await until(()=>fs.existsSync(path.join(root,name)),name+' timeout',timeout)}
async function observeDigOracle(){
  // The Python oracle owns native effects; this is only an observation window.
  await gate('dig.observed',70000)
  const observed=fs.readFileSync(path.join(root,'dig.observed'),'utf8').trim()
  if(!['AIR_CONFIRMED','LOG_RETAINED','UNKNOWN'].includes(observed))throw new Error('invalid native observation disposition')
  result.native_oracle_disposition=observed
  result.client_after_native_oracle=at(0,70,4)
  position('dig_post_oracle')
  mark('dig.observed.ready')
  return observed==='AIR_CONFIRMED'
}
bot.on('error',e=>{result.error=String(e.message||e);finish(1)})
bot.on('kicked',()=>{result.error='kicked';finish(1)})
bot.on('end',()=>{if(!done){result.error='unexpected disconnect';finish(1)}})
bot.once('spawn',async()=>{
try{
  result.negotiated_version=bot.version;result.protocol_version=bot.protocolVersion
  position('spawn');result.initial_inventory=bot.inventory.items().map(i=>({name:i.name,count:i.count}))
  result.stage='spawn';mark('spawn.ready');await gate('go')
  result.stage='walk';await walk(0.5,2.5);position('approach');mark('approach.ready');await gate('inspect')
  const resource=bot.blockAt(new Vec3(0,70,4));result.resource=resource?resource.name:null
  if(arm==='absent'){
    if(result.resource!=='air')throw new Error('missing-resource control not air')
    result.stage='refused_missing_resource';mark('refused.ready');await gate('finish');finish(0);return
  }
  if(!resource||resource.name!=='oak_log')throw new Error('missing oak log')
  result.stage='harvest';result.actions.push('dig')
  result.dig_time_ms=bot.digTime(resource);result.on_ground_before_dig=bot.entity.onGround
  const digStart=Date.now();await bot.dig(resource,true,digFace)
  result.dig_elapsed_ms=Date.now()-digStart
  result.client_after_dig=at(0,70,4)
  position('dig_returned');mark('dig.ready')
  if(!await observeDigOracle()){finish(1);return}
  await gate('pickup')
  result.stage='pickup';await walk(0.5,4.5);position('pickup')
  await until(()=>count('oak_log')===1,'pickup not observed')
  result.harvested=count('oak_log');mark('harvest.ready');await gate('craft')
  result.stage='craft';const item=bot.registry.itemsByName.oak_planks
  if(!item)throw new Error('missing plank registry')
  const recipes=bot.recipesFor(item.id,null,1,null)
  if(!recipes.length)throw new Error('no inventory recipe')
  result.actions.push('craft')
  await bot.craft(recipes[0],1,null)
  await until(()=>count('oak_log')===0&&count('oak_planks')===4,'craft not observed')
  result.crafted=count('oak_planks');mark('craft.ready');await gate('place')
  result.stage='place';const planks=bot.inventory.items().find(i=>i.name==='oak_planks')
  await bot.equip(planks,'hand');await bot.waitForTicks(5)
  const ref=bot.blockAt(new Vec3(2,69,4))
  if(!ref||ref.name!=='stone')throw new Error('missing placement support')
  result.actions.push('place');await bot.placeBlock(ref,new Vec3(0,1,0))
  await until(()=>at(2,70,4)==='oak_planks'&&count('oak_planks')===3,'placement not observed')
  result.final_inventory=count('oak_planks');result.final_block=at(2,70,4)
  result.stage='complete';mark('placed.ready');await gate('finish');finish(0)
}catch(e){result.error=String(e.message||e);finish(1)}
})
setTimeout(()=>{if(!done){result.error='probe timeout';finish(2)}},150000).unref()
