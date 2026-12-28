'use strict'

// Run after all presentation frames and the independently witnessed threshold.
// Vanilla survival movement and ordinary use. Never teleport or change inventory.
module.exports = async function trial (bot, Vec3, pause) {
  const events = []
  const report = { events, passed: false, stock_client: false, item_transfer: false }
  async function walk (x, z) {
    const end = Date.now() + 6000
    bot.clearControlStates()
    try {
      while (Date.now() < end) {
        const p = bot.entity.position
        if (Math.hypot(x - p.x, z - p.z) < 0.39) break
        await bot.lookAt(new Vec3(x, p.y + 1.62, z), true)
        bot.setControlState('forward', true)
        await pause(50)
      }
    } finally { bot.clearControlStates() }
    await pause(340)
    const p = bot.entity.position
    events.push({ walk: [x,z], actual: [p.x,p.y,p.z], grounded: bot.entity.onGround })
    if (!bot.entity.onGround || Math.hypot(x-p.x,z-p.z)>0.65) throw Error('waypoint missed')
  }

  async function use (x,z,kind,pattern) {
    const at = new Vec3(x,70,z)
    const b = bot.blockAt(at)
    if (!b || b.name !== kind || bot.currentWindow) throw Error('target state mismatch')
    await bot.lookAt(at.offset(0.5,0.65,0.5), true)
    await pause(180)
    const hit = bot.blockAtCursor(4.5)
    if (!hit || !hit.position.equals(at)) throw Error('ray missed ' + kind)
    let timer, listener
    try {
      const opened = new Promise((resolve,reject) => {
        listener = resolve
        bot.once('windowOpen', listener)
        timer = setTimeout(() => reject(Error('no window for ' + kind)), 4500)
      })
      const [window] = await Promise.all([opened,bot.activateBlock(b)])
      events.push({ target: [x,70,z], kind, window: window.type, id: window.id })
      if (!pattern.test(window.type) || !(window.id > 0)) throw Error('wrong window')
      bot.closeWindow(window)
      await pause(300)
      if (bot.currentWindow) throw Error('window still open')
    } finally {
      clearTimeout(timer)
      bot.removeListener('windowOpen',listener)
    }
  }

  try {
    await walk(0.5,0.2)
    for (const [station,approach] of [[6,3.35],[-6,-2.35]]) {
      await walk(approach,0.2)
      await use(station,-1,'barrel',/^(minecraft:)?generic_9x3$/)
      await walk(approach,-4.65)
      await use(station,-5,'crafting_table',/^(minecraft:)?crafting$/)
      await walk(approach,0.2)
    }
    report.passed = true
  } catch (e) {
    report.first_failure = String(e.message)
  } finally { bot.clearControlStates() }
  return report
}
