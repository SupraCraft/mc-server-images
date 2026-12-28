'use strict'
const assert = require('node:assert/strict')
const { EventEmitter } = require('node:events')
const run = require('../tools/workbay_interactions.cjs')
class Point {
  constructor (x,y,z) { Object.assign(this,{x,y,z}) }
  offset (x,y,z) { return new Point(this.x+x,this.y+y,this.z+z) }
  equals (p) { return this.x===p.x && this.y===p.y && this.z===p.z }
}
async function test (mode) {
  const b = new EventEmitter()
  b.entity = {position:new Point(0,70,3),onGround:true}
  b.clearControlStates = () => {}
  b.lookAt = p => { b.look=p }
  b.setControlState = () => { b.entity.position=new Point(b.look.x,70,b.look.z) }
  b.blockAt = position => (b.target={position,name:position.z===-1?'barrel':'crafting_table'})
  b.blockAtCursor = () => mode==='blocked'?null:b.target
  b.activateBlock = t => b.emit('windowOpen',{id:1,type:mode==='wrong'?'invalid':t.name==='barrel'?'minecraft:generic_9x3':'minecraft:crafting'})
  b.closeWindow = () => {}
  const r = await run(b,Point,async()=>{})
  assert.equal(r.passed,mode==='valid')
  assert.equal(b.listenerCount('windowOpen'),0)
  if (r.passed) assert.equal(r.events.filter(e=>e.kind).length,4)
}
Promise.all(['valid','blocked','wrong'].map(test)).catch(e=>{console.error(e);process.exitCode=1})
