const fs = require('fs')
const mineflayer = require('mineflayer')
const { Vec3 } = require('vec3')
const path = require('path')

const root = process.env.RDTE_HANDSHAKE
const arm = process.env.RDTE_ARM
const port = Number(process.env.MC_PORT)
if (!root || !['player', 'admin', 'hybrid'].includes(arm) || !port) throw new Error('fixture arguments')
const targets = [[0,70,0],[-1,70,0]]
const selected = arm === 'player' ? targets : arm === 'hybrid' ? targets.slice(0,1) : []
const result = { arm, selected_targets: selected, attempted: [], placed: [], stage: 'connect',
  requested_version: '26.3', mineflayer_version: require('mineflayer/package.json').version,
  minecraft_data_version: require('minecraft-data/package.json').version,
  minecraft_protocol_version: require('minecraft-protocol/package.json').version }
const bot = mineflayer.createBot({host:'127.0.0.1', port, username:'SupraCraftProbe', auth:'offline', version:'26.3'})
let done = false
function mark(name) { fs.writeFileSync(path.join(root, name), 'ready\n') }
function save() {
  const dst = path.join(root, 'bot.json')
  fs.writeFileSync(dst + '.tmp', JSON.stringify(result))
  fs.renameSync(dst + '.tmp', dst)
}
function finish(code) {
  if (done) return
  done = true
  save()
  try { bot.quit('fixture complete') } catch {}
  setTimeout(() => process.exit(code), 250)
}
function count() { return bot.inventory.items().filter(i=>i.name==='redstone_block').reduce((n,i)=>n+i.count,0) }
function blockAt(c) { const b=bot.blockAt(new Vec3(...c)); return b ? b.name : null }
async function until(test, label, timeout=30000) {
  const end = Date.now()+timeout
  while(Date.now()<end) {
    if(test()) return
    await new Promise(resolve=>setTimeout(resolve,100))
  }
  throw new Error(label)
}
bot.on('error', e => { result.error = String(e.message || e); finish(1) })
bot.on('kicked', () => { result.error = 'kicked'; finish(1) })
bot.on('end', () => { if (!done) { result.error = 'unexpected disconnect'; finish(1) } })
bot.once('spawn', async () => {
  try {
    result.negotiated_version=bot.version
    result.protocol_version=bot.protocolVersion
    mark('spawn.ready')
    result.stage='fixture'
    await until(()=>count()===2 && Math.abs(bot.entity.position.x-0.5)<0.6
      && Math.abs(bot.entity.position.y-70)<0.6 && Math.abs(bot.entity.position.z-2.5)<0.6
      && targets.every(c=>blockAt(c)==='air'),'fixture not received')
    result.before_inventory=count()
    result.before_blocks=targets.map(blockAt)
    mark('fixture.ready')
    await until(()=>fs.existsSync(path.join(root,'go')),'go timeout')
    result.stage='player_action'
    for(const c of selected) {
      const item=bot.inventory.items().find(i=>i.name==='redstone_block')
      if(!item) throw new Error('missing item')
      await bot.equip(item,'hand')
      await bot.waitForTicks(5)
      const reference=bot.blockAt(new Vec3(c[0],c[1]-1,c[2]))
      if(!reference || reference.name!=='stone') throw new Error('missing support')
      result.attempted.push(c)
      await bot.placeBlock(reference,new Vec3(0,1,0))
      await until(()=>blockAt(c)==='redstone_block','placement not observed')
      result.placed.push(c)
    }
    await until(()=>count()===2-selected.length,'consumption not observed')
    result.after_player_inventory=count()
    save()
    mark('action.ready')
    result.stage='observe'
    await until(()=>fs.existsSync(path.join(root,'observe')),'observe timeout')
    await until(()=>targets.every(c=>blockAt(c)==='redstone_block') &&
      blockAt([2,70,0])==='air' && blockAt([1,70,1])==='sea_lantern','client target not observed')
    result.after_inventory=count()
    result.after_blocks=targets.map(blockAt)
    result.after_access=blockAt([2,70,0])
    result.after_feedback=blockAt([1,70,1])
    result.stage='complete'
    finish(0)
  } catch(e) { result.error=String(e.message||e); finish(1) }
})
setTimeout(()=>{if(!done){result.error='probe timeout';finish(2)}},100000).unref()
