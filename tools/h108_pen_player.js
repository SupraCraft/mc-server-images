/* H108 actual unprivileged 26.3 Mineflayer pen gate + grounded entry.
   Produces only real client actions. The official server independently checks
   gate state and player region before releasing the witness handshake.
*/
const fs = require('fs')
const mineflayer = require('mineflayer')
const { Vec3 } = require('vec3')

const port = Number(process.env.MC_PORT || 25581)
const username = 'SupraCraftPen'
const required = ['BOT_READY_FILE','BOT_SETUP_FILE','BOT_POSITION_FILE',
  'BOT_WITNESS_FILE','BOT_RESULT_FILE']
if (required.some(k => !process.env[k])) {
  throw new Error('incomplete H108 pen player source evidence envelope')
}
const file = key => process.env[key]
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms))
async function waitFile (path, ms) {
  const end = Date.now() + ms
  while (Date.now() < end) {
    if (fs.existsSync(path)) return
    await sleep(100)
  }
  throw new Error('source-witness timeout: ' + path)
}

const output = {
  schema: 'supracraft-h108-pen-player/v1',
  mode: 'unprivileged_real_client_gate_activation',
  player: username, requested_version: '26.3',
  connected: false, placed_or_teleported_by_bot: false,
  gate_before: null, gate_after: null, inside: false,
  server_position_witness: false,
  stock_client: false, private_lantern: false
}
function persist () {
  fs.writeFileSync(file('BOT_RESULT_FILE'), JSON.stringify(output, null, 2) + '\n')
}
const bot = mineflayer.createBot({
  host:'127.0.0.1',port,username,auth:'offline',version:'26.3'
})

bot.on('error', err => {
  output.error = String(err && err.stack ? err.stack : err).slice(0,1000)
  persist()
})
bot.on('kicked', reason => {
  output.kicked = String(reason).slice(0,500)
  persist()
})

let done = false
function finish (code) {
  if (done) return
  done = true
  persist()
  try { bot.clearControlStates() } catch {}
  try { bot.quit('H108 source qualification completed') } catch {}
  setTimeout(() => process.exit(code), 250)
}

bot.once('spawn', async () => {
  output.connected = true
  output.protocol = bot.protocolVersion
  output.negotiated_version = bot.version
  persist()
  fs.writeFileSync(file('BOT_READY_FILE'), 'spawned\n')
  try {
    await waitFile(file('BOT_SETUP_FILE'), 15000)
    await bot.waitForTicks(7)
    const source = new Vec3(-14,70,6)
    const gate = bot.blockAt(source)
    if (!gate || gate.name !== 'oak_fence_gate') {
      throw new Error('expected actual left pen gate source block missing')
    }
    output.gate_before = gate.getProperties().open
    if (output.gate_before !== false) {
      throw new Error('gate was already open; no actual player action proved')
    }
    const p0 = bot.entity.position
    output.start = p0.toArray().map(n => Number(n.toFixed(3)))
    if (Math.abs(p0.x + 14.5) > 0.8 || p0.z < 7 || p0.z > 11) {
      throw new Error('player not at authorized outside pen approach')
    }
    await bot.lookAt(new Vec3(-13.5,71,6.5), true)
    await bot.activateBlock(gate)
    await bot.waitForTicks(7)
    const updated = bot.blockAt(source)
    output.gate_after = updated && updated.getProperties().open
    if (output.gate_after !== true) {
      throw new Error('gate did not open after real unprivileged activateBlock')
    }
    await bot.lookAt(new Vec3(-14.5,p0.y + 1.62,0),true)
    const until = Date.now() + 5500
    bot.setControlState('forward',true)
    try {
      while (Date.now() < until && bot.entity.position.z > 4.5) {
        await bot.waitForTicks(2)
      }
    } finally { bot.setControlState('forward',false) }
    const p=bot.entity.position
    output.end = p.toArray().map(n => Number(n.toFixed(3)))
    output.inside = p.x > -17 && p.x < -12 && p.z > -6 && p.z < 5
      && p.y >= 69.8 && p.y <= 71 && bot.entity.onGround === true
    if (!output.inside) {
      throw new Error('normal forward player movement did not enter pen: '+JSON.stringify(output.end))
    }
    fs.writeFileSync(file('BOT_POSITION_FILE'),JSON.stringify(output.end)+'\n')
    await waitFile(file('BOT_WITNESS_FILE'),18000)
    output.server_position_witness = true
    finish(0)
  } catch (error) {
    output.error = String(error && error.stack ? error.stack : error).slice(0,1200)
    finish(1)
  }
})

setTimeout(() => {
  if (!done) {
    output.error = output.error || 'bounded player timeout'
    finish(2)
  }
}, 75000).unref()
