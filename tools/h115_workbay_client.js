/* Ordinary 26.3 player work-bay use. Controller only sets initial state. */
const fs=require('fs')
const mineflayer=require('mineflayer')
const {Vec3}=require('vec3')
const env=process.env
const bot=mineflayer.createBot({host:'127.0.0.1',port:Number(env.MC_PORT),username:'SupraCraftBay',auth:'offline',version:'26.3'})
const result={schema:'h115-workbay-client/v1',version:'26.3',player:'SupraCraftBay',stock_client:false}
const file=env.H115_TRACE
function record(direction,name,data){
  fs.appendFileSync(file,JSON.stringify({at:Date.now(),direction,name,data},(_k,v)=>typeof v==='bigint'?v.toString():v)+'\n')
}
const write=bot._client.write.bind(bot._client)
bot._client.write=(name,data)=>{
  if(['chat','chat_command','block_place','use_item_on','window_click','container_click','close_window','position','position_look'].includes(name)) record('client_send',name,data)
  return write(name,data)
}
bot._client.on('packet',(data,meta)=>{
  if(meta && /sound/.test(meta.name)) record('server_to_client',meta.name,data)
})
const sleep=ms=>new Promise(r=>setTimeout(r,ms))
const pos=()=>bot.entity.position.toArray().map(x=>Number(x.toFixed(3)))
async function waitFile(path,ms){
  const end=Date.now()+ms
  while(Date.now()<end){if(fs.existsSync(path))return;await sleep(100)}
  throw Error('witness timeout: '+path)
}
let finished=false
function finish(code,error){
  if(finished)return
  finished=true
  if(error)result.error=String(error)
  fs.writeFileSync(env.H115_RESULT,JSON.stringify(result,null,2)+'\n')
  try{bot.clearControlStates();bot.quit('work-bay rep complete')}catch{}
  setTimeout(()=>process.exit(code),250)
}
async function walk(axis,target){
  const start=bot.entity.position.clone()
  const direction=Math.sign(target-start[axis])
  if(!direction)return
  const p=start.clone();p.y+=1.62;p[axis]=target
  await bot.lookAt(p,true)
  const deadline=Date.now()+9000
  bot.setControlState('forward',true)
  try{
    while(Date.now()<deadline && direction*(target-bot.entity.position[axis])>.25) await bot.waitForTicks(1)
  }finally{bot.setControlState('forward',false)}
  await bot.waitForTicks(4)
  if(Math.abs(bot.entity.position[axis]-target)>.85 || !bot.entity.onGround)throw Error('grounded route failed '+axis+': '+JSON.stringify(pos()))
}
const countWheat=items=>items.filter(i=>i&&i.name==='wheat').reduce((n,i)=>n+i.count,0)
const wheatCount=()=>countWheat(bot.inventory.items())
// The pinned Mineflayer currentWindow owns the inventory view while open;
// closeWindow copies its player region to bot.inventory.
const windowPlayerWheat=window=>countWheat(window.slots.slice(window.inventoryStart,window.inventoryEnd))
bot.on('error',e=>finish(1,e))
bot.on('kicked',e=>finish(1,e))
bot.once('spawn',async()=>{
  try{
    if(bot.version!=='26.3'||bot.protocolVersion!==777)throw Error('protocol drift')
    result.protocol=bot.protocolVersion
    fs.writeFileSync(env.H115_READY,'ready\n')
    await waitFile(env.H115_SETUP,20000)
    await bot.waitForTicks(8)
    result.start=pos()
    if(Math.abs(result.start[0]-.5)>.5||result.start[2]<8.5||result.start[2]>10.5)throw Error('wrong start')
    await walk('z',-1)
    result.aisle=pos()
    await walk('x',-3.8)
    result.station=pos()
    if(result.station[0]>-2.95||result.station[2]<-2.2||result.station[2]>.2)throw Error('not at workstation')
    result.inventory_before=wheatCount()
    if(result.inventory_before!==0)throw Error('wheat already present')
    const block=bot.blockAt(new Vec3(-6,70,-1))
    if(!block||block.name!=='barrel')throw Error('barrel missing')
    await bot.lookAt(block.position.offset(.5,.5,.5),true)
    const container=await bot.openContainer(block)
    try{
      const item=bot.registry.itemsByName.wheat
      if(!item)throw Error('wheat registry missing')
      const before=container.containerItems().filter(i=>i.name==='wheat').reduce((n,i)=>n+i.count,0)
      result.container_before=before
      result.window_player_before=windowPlayerWheat(container)
      if(before!==1||result.window_player_before!==0)throw Error('wrong seeded content')
      await container.withdraw(item.id,null,1)
      await bot.waitForTicks(4)
      result.container_after=container.containerItems().filter(i=>i.name==='wheat').reduce((n,i)=>n+i.count,0)
      result.window_player_after=windowPlayerWheat(container)
      result.inventory_while_window_open=wheatCount()
    }finally{await container.close()}
    await bot.waitForTicks(4)
    result.window_closed=bot.currentWindow===null
    result.inventory_after=wheatCount()
    // Request the independent authoritative witness even if the client's
    // observed counts are wrong. A discrepancy still fails acceptance.
    fs.writeFileSync(env.H115_RESULT,JSON.stringify(result,null,2)+'\n')
    fs.writeFileSync(env.H115_TRANSFER,'done\n')
    await waitFile(env.H115_VERIFIED,20000)
    result.official_witness_seen=true
    if(!result.window_closed||result.container_after!==0||
       result.window_player_after!==1||result.inventory_after!==1)throw Error('transfer not observed consistently across both views')
    finish(0)
  }catch(e){finish(1,e)}
})
setTimeout(()=>finish(2,'bounded timeout'),120000).unref()
