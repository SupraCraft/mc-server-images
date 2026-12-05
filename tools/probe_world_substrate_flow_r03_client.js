/* R03 public synthetic supply depot: native survival input, no client commands. */
const fs=require('fs')
const mineflayer=require('mineflayer')
const {Vec3}=require('vec3')
const env=process.env
const bot=mineflayer.createBot({host:'127.0.0.1',port:Number(env.MC_PORT),username:'SupraCraftSupply',auth:'offline',version:'26.3'})
const result={schema:'world-substrate.r03-client/v1',player:'SupraCraftSupply',stock_client:false,events:[],path:[]}
const sleep=ms=>new Promise(r=>setTimeout(r,ms))
const file=n=>env.R03_CONTROL+'/'+n
const pos=()=>bot.entity.position.toArray().map(x=>Number(x.toFixed(3)))
function record(direction,name,data){
  fs.appendFileSync(env.R03_PACKETS,JSON.stringify({at:Date.now(),direction,name,data},(_k,v)=>typeof v==='bigint'?v.toString():v)+'\n')
}
const send=bot._client.write.bind(bot._client)
bot._client.write=(name,data)=>{
  if(/chat|command|block_place|use_item_on|window_click|container_click|close_window|position|position_look/.test(name))record('client_send',name,data)
  return send(name,data)
}
async function waitFile(path,ms=20000){
  const end=Date.now()+ms
  while(Date.now()<end){if(fs.existsSync(path))return;await sleep(100)}
  throw Error('timeout '+path)
}
let done=false
function finish(code,error){
  if(done)return;done=true
  if(error)result.error=String(error)
  fs.writeFileSync(env.R03_RESULT,JSON.stringify(result,null,2)+'\n')
  try{bot.clearControlStates();bot.quit('supply depot experiment done')}catch{}
  setTimeout(()=>process.exit(code),250)
}
const names=['copper_ingot','iron_ingot']
function counts(items){
  return Object.fromEntries(names.map(n=>[n,items.filter(i=>i&&i.name===n).reduce((a,b)=>a+b.count,0)]))
}
async function walk(axis,target){
  const start=bot.entity.position.clone(),dir=Math.sign(target-start[axis])
  if(!dir)return
  const p=start.clone();p.y+=1.62;p[axis]=target
  await bot.lookAt(p,true)
  const deadline=Date.now()+9000
  bot.setControlState('forward',true)
  try{
    while(Date.now()<deadline&&dir*(target-bot.entity.position[axis])>.25)await bot.waitForTicks(1)
  }finally{bot.setControlState('forward',false)}
  await bot.waitForTicks(4)
  if(Math.abs(bot.entity.position[axis]-target)>.85||!bot.entity.onGround)throw Error('ground route '+axis+': '+JSON.stringify(pos()))
  result.path.push({axis,target,actual:pos()})
}
async function transfer(point,withdraw,items){
  const block=bot.blockAt(point)
  if(!block||block.name!=='barrel')throw Error('barrel not found '+point)
  await bot.lookAt(point.offset(.5,.5,.5),true)
  const win=await bot.openContainer(block)
  const before=counts(win.containerItems()),playerBefore=counts(win.slots.slice(win.inventoryStart,win.inventoryEnd))
  let after,playerAfter
  try{
    for(const n of items){
      const item=bot.registry.itemsByName[n]
      if(!item)throw Error('missing registry '+n)
      if(withdraw)await win.withdraw(item.id,null,1)
      else await win.deposit(item.id,null,1)
      await bot.waitForTicks(4)
    }
    after=counts(win.containerItems())
    playerAfter=counts(win.slots.slice(win.inventoryStart,win.inventoryEnd))
  }finally{await win.close()}
  await bot.waitForTicks(4)
  const closed=bot.currentWindow===null
  const player=counts(bot.inventory.items())
  result.events.push({kind:withdraw?'withdraw':'deposit',point:point.toArray(),items,before,after,playerBefore,playerAfter,player,closed,position:pos()})
  for(const n of names){
    const delta=items.includes(n)?1:0
    if(after[n]!==before[n]+(withdraw?-delta:delta)||
       playerAfter[n]!==playerBefore[n]+(withdraw?delta:-delta)||
       player[n]!==playerAfter[n]||!closed)throw Error('client inventory disagreement '+n)
  }
}
async function toggle(){
  const p=new Vec3(8,70,3),b=bot.blockAt(p)
  if(!b||b.name!=='lever')throw Error('lever missing')
  await bot.lookAt(p.offset(.5,.3,.5),true)
  await bot.activateBlock(b)
  await bot.waitForTicks(8)
  result.events.push({kind:'toggle',point:p.toArray(),position:pos()})
}
async function phase(name){
  result.events.push({kind:'phase',name,position:pos(),player:counts(bot.inventory.items())})
  fs.writeFileSync(env.R03_RESULT,JSON.stringify(result,null,2)+'\n')
  fs.writeFileSync(file(name),'done\n')
  await waitFile(file(name+'.ack'))
}
bot.on('error',e=>finish(1,e))
bot.on('kicked',e=>finish(1,e))
bot.once('spawn',async()=>{
  try{
    if(bot.version!=='26.3'||bot.protocolVersion!==777)throw Error('protocol drift')
    result.protocol=bot.protocolVersion
    fs.writeFileSync(file('ready'),'ready\n')
    await waitFile(file('go'))
    await bot.waitForTicks(8)
    result.start=pos()
    if(Math.abs(result.start[0]-2.5)>.6||Math.abs(result.start[2]-8.5)>.6)throw Error('wrong start '+result.start)
    await walk('z',4.5)
    await transfer(new Vec3(2,70,2),true,names)
    await phase('ACQUIRED')
    await walk('x',8.5)
    await transfer(new Vec3(8,71,2),false,['copper_ingot'])
    await phase('WRONG_DEPOSIT')
    await toggle()
    await phase('WRONG_DELIVERED')
    await toggle()
    await phase('RELOCKED')
    await transfer(new Vec3(8,71,2),false,['iron_ingot'])
    await phase('CORRECT_DEPOSIT')
    await toggle()
    await phase('CORRECT_DELIVERED')
    finish(0)
  }catch(e){finish(1,e)}
})
setTimeout(()=>finish(2,'bounded timeout'),150000).unref()
