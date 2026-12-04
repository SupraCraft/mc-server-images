/* Real ordinary vanilla-compatible client: stationary lure actor only. */
const fs = require('fs')
const mineflayer = require('mineflayer')
const bot = mineflayer.createBot({host:'127.0.0.1', port:Number(process.env.MC_PORT), username:'SupraCraftLure',auth:'offline',version:'26.3'})
const path = process.env.H114_TRACE
const write=bot._client.write.bind(bot._client)
bot._client.write=(name,data)=>{
  if(['chat','chat_command','block_place','use_item_on','position','position_look'].includes(name))
    fs.appendFileSync(path,JSON.stringify({name,at:Date.now(),data},(_k,v)=>typeof v==='bigint'?v.toString():v)+'\n')
  return write(name,data)
}
bot.once('spawn',()=>{
  if(bot.protocolVersion!==777 || bot.version!=='26.3') throw Error('version drift')
  fs.writeFileSync(process.env.H114_READY,JSON.stringify({version:bot.version,protocol:bot.protocolVersion})+'\n')
})
bot.on('error',e=>{console.error(String(e));process.exit(1)})
bot.on('kicked',e=>{console.error(String(e));process.exit(1)})
let timer=setInterval(()=>{
 if(fs.existsSync(process.env.H114_DONE)){clearInterval(timer);bot.quit('pilot complete');setTimeout(()=>process.exit(0),200)}
},200)
setTimeout(()=>process.exit(2),120000).unref()
