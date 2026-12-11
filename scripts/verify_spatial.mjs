// Windows end-to-end check. Uses only local media, weights, a temporary database and Edge profile.
import {spawn,execFileSync} from 'node:child_process'
import {mkdtemp,readFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import path from 'node:path'
import assert from 'node:assert/strict'
const root=process.cwd(), temp=await mkdtemp(path.join(tmpdir(),'tactivision-spatial-'))
const python=path.join(root,'.venv/Scripts/python.exe')
const sleep=ms=>new Promise(r=>setTimeout(r,ms))
async function until(check,ms=90000){
  const deadline=Date.now()+ms
  while(Date.now()<deadline){const result=await check();if(result)return result;await sleep(150)}
  throw Error('Timed out waiting for '+check.toString().slice(0,160))
}
const server=spawn(python,['-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','0'],{
  env:{...process.env,AI_PROVIDER:'off',TACTI_STORAGE:path.join(temp,'data'),YOLO_CONFIG_DIR:path.join(temp,'yolo'),
    YOLO_WEIGHTS:path.join(root,'storage/models/yolo11n.pt')},stdio:['ignore','ignore','pipe'],windowsHide:true})
let logs='',browser,ws
server.stderr.on('data',data=>logs+=data)
try{
  const base=await until(()=>logs.match(/http:\/\/127\.0\.0\.1:\d+/)?.[0])
  const fixture=path.join(temp,'geometry-test.mp4')
  execFileSync(python,['scripts/spatial_fixture.py','storage/validation/soccer.mp4',fixture])
  const response=await fetch(base+'/api/projects?name=geometry-test.mp4',{method:'POST',body:await readFile(fixture)})
  assert.equal(response.status,202)
  const project=base+'/api/projects/'+(await response.json()).id
  await until(async()=>{const p=await (await fetch(project)).json();assert.notEqual(p.vision_status,'failed',p.vision_error);return p.vision_status==='ready'})
  const timeline=async()=>(await (await fetch(project+'/spatial')).text()).trim().split('\n').map(JSON.parse)
  const before=await timeline()
  assert.equal(before.length,30);assert(before.some(r=>r.players.length))
  assert(before.every(r=>r.metrics===null&&r.players.every(p=>p.pitch===null)))
  const profile=path.join(temp,'edge')
  browser=spawn(path.join(process.env['ProgramFiles(x86)'],'Microsoft/Edge/Application/msedge.exe'),
    ['--headless','--disable-sync','--disable-gpu','--no-first-run','--remote-debugging-port=0','--user-data-dir='+profile,base],{windowsHide:true,stdio:'ignore'})
  const port=await until(async()=>{try{return (await readFile(path.join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]}catch{return false}})
  const tab=await until(async()=>(await (await fetch('http://127.0.0.1:'+port+'/json/list')).json()).find(t=>t.type==='page'&&t.url.startsWith(base)))
  ws=new WebSocket(tab.webSocketDebuggerUrl);await new Promise(r=>ws.addEventListener('open',r,{once:true}))
  let id=0
  async function evaluate(expression){
    const seq=++id
    const reply=new Promise(resolve=>{const handle=e=>{const msg=JSON.parse(e.data);if(msg.id===seq){ws.removeEventListener('message',handle);resolve(msg)}};ws.addEventListener('message',handle)})
    ws.send(JSON.stringify({id:seq,method:'Runtime.evaluate',params:{expression,awaitPromise:true,returnByValue:true}}))
    const msg=await reply
    if(msg.result.exceptionDetails)throw Error(msg.result.exceptionDetails.exception.description)
    return msg.result.result.value
  }
  const click=text=>evaluate(`Array.from(document.querySelectorAll('button')).find(b=>b.textContent.includes(${JSON.stringify(text)}))?.click()`)
  const waitText=text=>until(()=>evaluate(`document.body.innerText.includes(${JSON.stringify(text)})`))
  await waitText('geometry-test.mp4');await click('geometry-test.mp4')
  await waitText('Image-space tracking');await evaluate("document.querySelector('.spatial summary').click()")
  await until(()=>evaluate("document.querySelector('.landmarks img')?.naturalWidth>0"))
  const points=[[.1,.1],[.9,.1],[.9,.9],[.1,.9],[.25,.45],[.72,.61]]
  for(const [x,y] of points)await evaluate(`(()=>{const img=document.querySelector('.landmarks img'),r=img.getBoundingClientRect();img.dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:r.left+r.width*${x},clientY:r.top+r.height*${y}}))})()`)
  const values=[105,68,...points.flatMap(([x,y])=>[x*105,y*68])]
  for(let i=0;i<values.length;i++)await evaluate(`(()=>{const el=document.querySelectorAll('.spatial input[type=number]')[${i}];Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,'${values[i]}');el.dispatchEvent(new Event('input',{bubbles:true}))})()`)
  await click('Validate calibration');await waitText('Validated frames');await waitText('Calibrated pitch')
  const after=await timeline(),active=after.filter(r=>r.calibration!==null)
  assert.equal(active.length,15);assert(active.some(r=>r.players.some(p=>p.pitch!==null)))
  assert(after.slice(15).every(r=>r.metrics===null&&r.players.every(p=>p.pitch===null)))
  await evaluate("document.querySelector('video').currentTime=.8");await waitText('Frame 8 ·')
  await evaluate("document.querySelectorAll('.spatial input[type=checkbox]')[1].click()")
  assert(await evaluate("document.querySelectorAll('.spatial svg rect[opacity]').length>0 && document.querySelectorAll('.spatial svg polyline').length>0"))
  await evaluate("document.querySelector('video').currentTime=1.8");await waitText('Frame 18 ·');await waitText('Image-space tracking')
  assert.equal(await evaluate("document.querySelector('svg[aria-label=\"Synchronized pitch positions\"]')!==null"),false)
  await click('Where was the ball detected?');await click('Ask question')
  await until(()=>evaluate("!!document.querySelector('.answer-frames button')"))
  const cited=await evaluate("document.querySelector('.answer-frames button').innerText")
  await evaluate("document.querySelector('.answer-frames button').click()")
  await until(()=>evaluate("document.querySelector('.answer-frames img').naturalWidth>0"))
  const parts=cited.match(/(\d+):(\d+\.\d+)/)
  assert(parts)
  assert(Math.abs(await evaluate("document.querySelector('video').currentTime")-(Number(parts[1])*60+Number(parts[2])))<.011)
  assert(await evaluate("document.querySelectorAll('.answer-timeline button').length>0"))
  console.log(JSON.stringify({frames:after.length,mappedFrames:active.length,trackedObservations:after.reduce((n,r)=>n+r.players.length,0),browser:'Edge',cameraShiftFrame:15}))
}finally{
  ws?.close()
  if(browser?.pid){try{execFileSync('taskkill',['/PID',String(browser.pid),'/T','/F'],{stdio:'ignore'})}catch{}}
  server.kill();await sleep(500)
  await rm(temp,{recursive:true,force:true,maxRetries:5,retryDelay:200}).catch(e=>console.warn(e.message))
}

