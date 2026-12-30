// Exercise a fresh project with no data from the working copy.
// node tests/workflow.mjs <new-directory> [--render]
import fs from 'node:fs'
import path from 'node:path'
import {spawn, spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {once} from 'node:events'
import assert from 'node:assert/strict'
import {gunzipSync} from 'node:zlib'
import {Script} from 'node:vm'
import {createHash} from 'node:crypto'
import {decodeGeometry} from '../studio/web/morphs.mjs'
import {referenceRect} from '../studio/web/references.mjs'
import {drawingStore} from '../studio/web/body-drawings.mjs'
import {findBlender} from '../studio/blender.mjs'
import {setTimeout as delay} from 'node:timers/promises'

const [target,...options]=process.argv.slice(2)
assert(target && options.every(x=>x==='--render'),'Use node tests/workflow.mjs <new-directory> [--render]')
const render=options.includes('--render')
const root=fileURLToPath(new URL('../',import.meta.url))
const cwd=path.resolve(target)
assert(!fs.existsSync(cwd),'Choose a new output directory.')
fs.mkdirSync(cwd,{recursive:true})
for(const file of ['atelier.mjs','AGENTS.md','LICENSE','studio','skills/outfit-atelier','showcase/demo.webp']){
  const dest=path.join(cwd,file)
  fs.mkdirSync(path.dirname(dest),{recursive:true})
  fs.cpSync(path.join(root,file),dest,{recursive:true,force:false,errorOnExist:true,
    filter:f=>!f.includes('__pycache__')&&!f.endsWith('.pyc')})
}
function cli(args,code=0){
  const p=spawnSync(process.execPath,['atelier.mjs',...args],{cwd,encoding:'utf8',windowsHide:true,timeout:600000})
  assert.equal(p.status,code,[...args,p.error,p.stdout,p.stderr].join(' '))
  if(code)return p.stderr
  return args[0]==='blender'?p.stdout:JSON.parse(p.stdout)
}
const run=(...args)=>cli(args).result
const snapshot=()=>JSON.parse(fs.readFileSync(path.join(cwd,'atelier-data/library.json'),'utf8'))
const project=file=>path.join(cwd,file)
const license=fs.readFileSync(project('LICENSE'),'utf8').replaceAll('\r\n','\n')
const licenseBlock='<pre lang="en" id="license-text">'+license.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')+'</pre>'
// The picture lives in model space, not at a fixed position in the browser.
const pose={height:1600,x:35,z:800,scale:125}
const camera={fit:.25,w:640.5,h:600,centerZ:800,pan:[0,0]}
assert.deepEqual(referenceRect(pose,.5,35,camera),{left:320.25,top:300,width:250,height:500})
assert.deepEqual(referenceRect(pose,.5,-5,{...camera,fit:.5,pan:[0,.2],centerZ:1192}),
  {left:340.25,top:436,width:500,height:1000})
assert.deepEqual(referenceRect(pose,.5,35,{...camera,w:800,h:400,pan:[-.25,-.5]}),
  {left:300,top:300,width:250,height:500})
console.log('OK  Front and side image projection, upper-body camera, zoom, pan and resize')
// A slow upload must not discard later nudges or the other direction.
{
  const sent=[],uploads=[]
  const {promise,resolve}=Promise.withResolvers()
  const done=Promise.withResolvers()
  const store=drawingStore({character:'one',body:{id:'two'},
    upload:async file=>{uploads.push(file);await promise;return file.name},
    post:async (action,p)=>{
      assert.equal(action,'saveDrawing')
      assert.equal(p.character,'one')
      assert.equal(p.body,'two')
      sent.push(p)
      return {drawings:{},drawingRevision:p.drawingRevision+1}
    },
    updated:result=>{if(result.drawingRevision===3)done.resolve()}
  })
  const file={name:'front'},value={...pose}
  store.save('front',file,value)
  store.save('side',{name:'side'},value)
  for(let i=1;i<=50;i++){value.x=i;store.save('front',file,value)}
  value.x=-1
  assert(store.dirty())
  resolve()
  await done.promise
  assert(!store.dirty())
  assert.equal(uploads.length,2)
  assert.deepEqual(sent.map(p=>[p.direction,p.file,p.pose.x,p.drawingRevision]),
    [['front','front',35,0],['front',undefined,50,1],['side','side',35,2]])
  console.log('OK  Coalesced drawing saves, reserved target and single upload per file')
}
const image='showcase/demo.webp'
const src='検証 用.gltf'
const content=JSON.stringify({asset:{version:'2.0'},nodes:[],scenes:[{nodes:[]}]})
fs.writeFileSync(project(src),content)
const person=run('register','--model',src,'--name','Example <&>')
const c=person.character
assert.match(cli(['register','--name','No body'],1),/--model/)
const bases=project('bodies')
fs.mkdirSync(bases)
const master=path.join(bases,'配布用.gltf')
fs.writeFileSync(path.join(bases,'.hidden.gltf'),content)
fs.writeFileSync(path.join(bases,'Base.blend1'),'Backup')
fs.writeFileSync(master,content)
const second=run('register','--name','Second')
const copied=snapshot().characters[1].bodies[0]
assert.equal(copied.origin,'bundled')
assert(copied.source.path.startsWith('atelier-data/imports/'))
assert.equal(copied.source.name,'配布用.gltf')
assert.equal(fs.readFileSync(master,'utf8'),content)
assert.notEqual(c,second.character)
const imported=run('import','--model',src,'--name','One','--character',c)
assert(!snapshot().characters[0].looks[0].versions[0].wear)
cli(['edit','--outfit',imported.look,'--text','Test','--character',second.character],1)
const a=run('new','--character',c,'--name','Text','--text','Keep the hood','--reuse',src)
const b=run('new','--character',c,'--name','Images','--image',image,'--image',image)
cli(['begin'],1)
const info=run('begin',a.job)
assert(info.input.reuse.path && info.kind==='text')
assert.equal(info.character.body.id,person.body)
assert.equal(run('progress',a.job,'2','Drafting').step,2)
assert.equal(run('begin',a.job).step,2)
cli(['progress',a.job,'1','Back'],1)
cli(['finish',a.job,'Empty'],1)
run('cancel',a.job)
cli(['begin',a.job],2)
cli(['finish',a.job,'Canceled'],2)
assert.equal(run('begin').input.references.length,2)
run('fail',b.job,'Insufficient information')
const retry=run('retry',b.job)
assert.notEqual(retry.job,b.job)
run('cancel',retry.job)
const edit=run('edit','--character',c,'--outfit',imported.look,'--text','Longer sleeves')
assert.equal(run('begin',edit.job).input.previous.outfit.label,src)
run('cancel',edit.job)
const body=run('body','--character',c,'--text','Narrower shoulders')
assert(run('begin',body.job).required.includes('body.blend'))
run('cancel',body.job)
assert.equal(fs.readFileSync(project(src),'utf8'),content)
assert.equal(run('list')[0].requests.length,0)
console.log('OK  Registration, imports, isolated IDs, image/text/body/edit, resume, incomplete output, cancellation, retry')

async function serve(test){
  const child=spawn(process.execPath,['atelier.mjs','serve'],{cwd,windowsHide:true,stdio:['ignore','pipe','inherit']})
  const stopped=once(child,'close')
  try{
    let url=''
    child.stdout.setEncoding('utf8')
    child.stdout.on('data',s=>{url+=s})
    for(let i=0;i<300&& !url.includes('http://');i++){
      assert(child.exitCode===null,'Test server exited early.')
      await delay(50)
    }
    const origin=url.match(/http:\/\/127\.0\.0\.1:\d+/)?.[0]
    assert(origin,'No loopback URL returned by server.')
    const index=await (await fetch(origin)).text()
    assert(index.includes('href="/LICENSE"')&&index.includes('MIT License'))
    const terms=await fetch(origin+'/LICENSE')
    assert(terms.ok&&terms.headers.get('content-type').includes('text/plain'))
    assert.equal((await terms.text()).replaceAll('\r\n','\n'),license)
    assert((await fetch(origin+'/sample.webp')).ok)
    const key=index.match(/name="atelier" content="([a-f0-9]+)"/)?.[1]
    assert(key)
    // A synchronous Blender child can keep this test runner busy for longer than an idle socket's lifetime.
    const call=(route,data,headers={})=>fetch(origin+route,{headers:{'Connection':'close','x-atelier':key,'Content-Type':'application/json',...headers},
      ...(data?{method:'POST',body:JSON.stringify(data)}:{})})
    const json=async (...args)=>{
      const r=await call(...args)
      const j=await r.json()
      assert(r.ok,j.error)
      return j
    }
    await test(call,json,origin)
  }finally{
    if(child.exitCode===null){
      const stop=spawnSync(process.execPath,['atelier.mjs','stop'],{cwd,windowsHide:true,timeout:12000})
      if(stop.status!==0)child.kill()
    }
    await stopped
  }
}
await serve(async(call,json,origin)=>{
  const state=await json('/api/state')
  assert.equal(state.characters.length,2)
  assert.equal((await call('/api/state',null,{'x-revision':String(state.rev)})).status,204)
  assert.equal((await fetch(origin+'/api/state')).status,403)
  assert.equal((await fetch(origin+'/api/portable',{method:'POST'})).status,403)
  for(const name of ['morphs.mjs','sliders.mjs','references.mjs','body-drawings.mjs']){
    const res=await fetch(origin+'/'+name)
    assert(res.ok&&res.headers.get('content-type').includes('javascript'))
  }
  assert.equal((await call('/api/action',{action:'demo'},{origin:'https://example.invalid'})).status,403)
  assert.equal((await call('/api/agent',{action:'stop'})).status,403)
  assert(!(await fetch(origin+'/atelier-data/library.json')).ok)
  assert.equal((await call('/api/action',{action:'queue',character:c,kind:'image',name:'No image'})).status,400)
  const act=(action,p={})=>json('/api/action',{action,character:c,...p})
  const kit=state.bundledBody
  assert.equal(kit.name,'配布用.gltf')
  assert.equal(kit.size,Buffer.byteLength(content))
  assert(!kit.path)
  assert(!(await fetch(origin+'/bodies/'+encodeURIComponent(kit.name))).ok)
  const add={action:'register',name:'From bundle',bundled:kit.stamp}
  assert.equal((await call('/api/action',{...add,bundled:'../atelier-data/library.json'})).status,409)
  assert.equal((await call('/api/action',{...add,file:'not-a-model'})).status,400)
  const replacement=JSON.stringify({asset:{version:'2.0',generator:'replacement'},nodes:[]})
  fs.writeFileSync(master,replacement)
  assert.equal((await call('/api/action',add)).status,409)
  const updatedKit=(await json('/api/state')).bundledBody
  assert.notEqual(updatedKit.stamp,kit.stamp)
  const created=await act('register',{...add,bundled:updatedKit.stamp})
  const latest=snapshot().characters.find(x=>x.id===created.character).bodies[0]
  assert.equal(latest.origin,'bundled')
  assert.notEqual(latest.source.path,copied.source.path)
  assert.equal(fs.readFileSync(project(latest.source.path),'utf8'),replacement)
  assert.equal(fs.readFileSync(project(copied.source.path),'utf8'),content)
  const other=path.join(bases,'other.glb')
  fs.writeFileSync(other,'invalid')
  assert.match((await json('/api/state')).bundledBody.error,/複数/)
  fs.renameSync(other,project('unused.glb'))
  fs.writeFileSync(master,'')
  assert((await json('/api/state')).bundledBody.error)
  fs.writeFileSync(master,JSON.stringify({asset:{version:'2.0'},buffers:[{uri:'data.bin'}]}))
  assert.match((await json('/api/state')).bundledBody.error,/外部/)
  fs.renameSync(master,project('retired.gltf'))
  assert.equal((await json('/api/state')).bundledBody,null)
  assert.equal(fs.readFileSync(project(latest.source.path),'utf8'),replacement)
  assert.equal((await call('/api/action',add)).status,409)
  assert.equal(snapshot().characters.length,3)
  console.log('OK  Optional bundled body, CLI, HTTP, fallback, stale selection and independent copies')
  const r=await act('queue',{kind:'text',name:'Live',note:'Test'})
  run('begin',r.job)
  assert.equal((await json('/api/state')).characters[0].jobs.at(-1).status,'working')
  await act('cancel',{job:r.job})
  cli(['progress',r.job,'2','Late work'],2)
  await act('archive',{archived:true})
  await act('archive',{archived:false})
  console.log('OK  Loopback, origin, file scope, browser and CLI state, archive and restore')
  const uploads=state.characters[0].jobs[1].refs.map(f=>f.path.split('/')[2])
  const placement={...pose,flipped:false,visible:true,opacity:0}
  const profile={...placement,x:-14.7,z:795,flipped:true,visible:false,opacity:62,scale:116.5}
  const save={action:'saveDrawing',...person,direction:'front',file:uploads[0],pose:placement,drawingRevision:0}
  const match={action:'queue',...person,kind:'body',matchDrawings:true}
  const invalid=(p,code=400)=>call('/api/action',p).then(r=>assert.equal(r.status,code))
  await invalid(match)
  await invalid({...save,character:second.character},404)
  await invalid({...save,body:undefined},404)
  await invalid({...save,direction:'back'})
  await invalid({...save,file:copied.source.path.split('/')[2]})
  await invalid({...save,file:'../../bad.png'})
  await invalid({...save,file:undefined})
  for(const invalidPose of [{scale:0},{height:-5},{x:'3'},{z:null},{opacity:101},{visible:1},{flipped:'yes'}]){
    await invalid({...save,pose:{...placement,...invalidPose}})
  }
  const front=await json('/api/action',save)
  assert.equal(front.drawingRevision,1)
  assert.deepEqual(front.drawings.front.pose,placement)
  assert.equal(front.rev,(await json('/api/state')).rev)
  assert.deepEqual(Buffer.from(await (await call('/media/'+front.drawings.front.file.id)).arrayBuffer()),fs.readFileSync(project(image)))
  await invalid(save,409)
  const moved=await act('saveDrawing',{...save,drawingRevision:1,file:undefined,pose:{...placement,z:810}})
  assert.equal(moved.drawings.front.file.id,front.drawings.front.file.id)
  const pairSaved=await act('saveDrawing',{...save,drawingRevision:2,direction:'side',file:uploads[1],pose:profile})
  await invalid({...match,drawingRevision:1},409)
  await invalid({...match,kind:'image',name:'no',refs:[uploads[0]]})
  await invalid({...match,refs:[uploads[0]]})
  const auto=await json('/api/action',{...match,drawingRevision:3})
  assert.equal(snapshot().characters[0].jobs.at(-1).status,'queued')
  const single=await act('saveDrawing',{...save,drawingRevision:3,file:null})
  assert.deepEqual(Object.keys(single.drawings),['side'])
  const handoff=run('begin',auto.job)
  assert(handoff.required.includes('compare.json'))
  assert.equal(handoff.input.references.length,2)
  assert.deepEqual(handoff.input.bodyDrawings.map(d=>d.direction),['front','side'])
  assert.deepEqual(handoff.input.bodyDrawings[0].centerMm,[35,0,810])
  assert.deepEqual(handoff.input.bodyDrawings[1].centerMm,[0,-14.7,795])
  assert.equal(handoff.input.bodyDrawings[1].heightMm,1864)
  assert.equal(handoff.input.bodyDrawings[1].path,pairSaved.drawings.side.file.path)
  assert.deepEqual(handoff.input.bodyDrawings[1].pose,profile)
  assert.match(handoff.input.instructions,/正面.*側面/)
  run('cancel',auto.job)
  const one=run('body','--character',c,'--match-drawings','--text','Keep shoulders')
  const side=run('begin',one.job).input
  assert.match(side.instructions,/側面.*\n.*Keep shoulders/)
  assert.deepEqual(side.bodyDrawings.map(d=>d.direction),['side'])
  run('cancel',one.job)
  cli(['body','--character',second.character,'--match-drawings'],1)
  cli(['body','--character',c,'--match-drawings','--image',image],1)
  const manual=run('body','--character',c,'--text','No drawings')
  const plain=run('begin',manual.job)
  assert.deepEqual(plain.input.references,[])
  assert.equal(plain.input.bodyDrawings,undefined)
  assert(!plain.required.includes('compare.json'))
  run('cancel',manual.job)
  const retried=run('retry',auto.job)
  assert.deepEqual(run('begin',retried.job).input.bodyDrawings,handoff.input.bodyDrawings)
  run('cancel',retried.job)
  assert.deepEqual(run('list')[0].bodies[0].drawings,['side'])
  console.log('OK  Per-body drawings, local media, invalid placements, stale writes, manual requests and frozen handoff')
  if(!render)return
  const sample=await act('demo')
  const first=snapshot().characters.at(-1)
  assert.equal(first.bodies[0].scan.keys.length,3)
  assert(first.bodies[0].scan.keys.every(k=>k.live))
  await act('saveDrawing',{...save,...sample})
  const sampleRefs=await act('saveDrawing',{...save,...sample,direction:'side',pose:profile,file:uploads[1],drawingRevision:1})
  const download=await call('/api/portable',{...sample,changes:{'1':.72}})
  assert.equal(download.status,200)
  assert.match(download.headers.get('content-disposition'),/Body-preview\.html/)
  const html=await download.text()
  assert(html.includes(licenseBlock)&&html.includes('id="show-license"'))
  const code=html.match(/<script>([\s\S]*?)<\/script>/)[1]
  assert.doesNotThrow(()=>new Script(code))
  assert(html.includes('img-src data: blob:')&&html.includes("connect-src 'none'"))
  assert(html.includes('class="references"')&&code.includes('function mountReferences('))
  assert(!html.includes(sample.character))
  assert(!html.includes(sampleRefs.drawings.side.file.id)&&!html.includes('indexedDB')&&!code.includes('matchDrawings')&&!html.includes('data-go="matchDrawings"'))
  assert(html.includes("'sha256-"+createHash('sha256').update(code).digest('base64')+"'"))
  assert(!/atelier-data\/|<script[^>]+src=|\/api\/|\.blend\b/.test(html))
  const spec=JSON.parse(html.match(/<script id="meta"[^>]*>(.*?)<\/script>/)[1])
  assert.deepEqual(spec.overrides,{'1':.72})
  const bytes=gunzipSync(Buffer.from(html.match(/<script id="shape-data"[^>]*>(.*?)<\/script>/)[1],'base64'))
  assert(bytes.equals(fs.readFileSync(project(first.bodies[0].scan.mesh.path))))
  const model=decodeGeometry(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.length))
  assert(model.dynamic)
  assert.notDeepEqual(model.deform(spec.overrides),model.base)
  assert.deepEqual(model.deform({}),model.base)
  assert.equal((await call('/api/portable',{...sample,changes:{'1':200}})).status,400)
  const command=['preview','--character',sample.character,'--out','Body-preview.html']
  assert.equal(cli(command).live,3)
  assert(fs.readFileSync(project('Body-preview.html'),'utf8').includes(licenseBlock))
  cli(command,1)
  console.log('OK  Portable HTML, asset scope, current edits, script hash, simple sliders and CLI output')
  const shape=await act('shape',{...sample,changes:{'1':.72}})
  const pair=snapshot().characters.at(-1).bodies
  assert.equal(pair.length,2)
  assert.deepEqual(pair[1].drawings,sampleRefs.drawings)
  await act('saveDrawing',{...save,...shape,file:null})
  assert.deepEqual(snapshot().characters.at(-1).bodies[0].drawings,sampleRefs.drawings)
  assert.equal(pair[1].scan.keys[1].value,.72)
  assert.equal(pair[0].scan.keys[1].value,0)
  assert.equal(snapshot().characters.at(-1).body,sample.body)
  const [orig,actual]=pair.map(x=>fs.readFileSync(project(x.scan.mesh.path)))
  const count=orig.readUInt32LE(4)
  const q=Array.from({length:count*3},(_,idx)=>orig.readFloatLE(12+4*idx))
  let pos=12+12*(count+orig.readUInt32LE(8))
  while(pos<orig.length){
    const id=orig.readUInt32LE(pos),length=orig.readUInt32LE(pos+4),value=orig.readFloatLE(pos+8)
    pos+=12
    const delta=pair[1].scan.keys[id].value-value
    for(let j=0;j<length;j++){
      const v=orig.readUInt32LE(pos+j*4)
      for(let k=0;k<3;k++)q[v*3+k]+=delta*orig.readFloatLE(pos+length*4+12*j+4*k)
    }
    pos+=length*16
  }
  const max=q.reduce((m,x,i)=>Math.max(m,Math.abs(x-actual.readFloatLE(12+4*i))),0)
  assert(max<.001,'Preview disagrees with saved geometry')
  const r1=await act('queue',{...sample,kind:'image',name:'Sample',refs:state.characters[0].jobs[1].refs.map(f=>f.path.split('/')[2])})
  await act('selectBody',shape)
  const start=run('begin',r1.job)
  assert.equal(start.character.body.id,sample.body)
  run('blender','export',first.looks[0].versions[0].wear.path,'--body-group','Mannequin','--garment-group','Outfit',
    '--stem','Dress','--formats','blend','--out-dir',start.work+'/exports')
  for(const [source,dest] of [['Dress','wear'],['Dress-Outfit','outfit']]){
    fs.copyFileSync(project(start.work+'/exports/'+source+'.blend'),project(start.result+'/'+dest+'.blend'),fs.constants.COPYFILE_EXCL)
  }
  // A request with pictures needs a comparison with them, or a reason.
  assert(start.required.includes('compare.json')&&start.required.includes('layers.json'))
  assert.match(cli(['check',r1.job,'--size','320','--samples','2'],1),/--no-sheet/)
  assert(!fs.existsSync(project(start.result+'/front.png')))
  fs.writeFileSync(project(start.work+'/sheet.json'),JSON.stringify({sheet:path.relative(project(start.work),project(start.input.references[0].path)),
    parts:[{name:'スカート',views:[{angle:0,box:[0,0,200,120],top_mm:640,bottom_mm:280}]}]}))
  const check=run('check',r1.job,'--size','320','--samples','2')
  assert.deepEqual(check.sheet,['スカート'])
  assert.equal(typeof check.layers.look,'number')
  assert.equal(check.trianglePairs,0)
  assert.deepEqual(check.relief,{pictures:0,smooth:5,look:[]})
  assert(start.required.includes('relief.json')&&start.required.includes('topology.json'))
  assert(check.topology.triangles>1000&&!check.topology.look.length)
  cli(['check',r1.job],1)
  assert.equal(run('finish',r1.job,'Test render').status,'review')
  const shown=snapshot().characters.at(-1).jobs.find(j=>j.id===r1.job).result
  assert.equal(shown.compare.parts[0].name,'スカート')
  assert(fs.statSync(project(shown.compare.parts[0].file.path)).size>1000)
  assert.equal(shown.overlap.look,check.layers.look)
  cli(['revise',r1.job],1)
  const r2=run('revise',r1.job,'--text','Recheck details')
  cli(['revise',r1.job,'--text','Twice'],1)
  const follow=run('begin',r2.job)
  assert.equal(follow.input.references.length,2)
  // The same dress with nothing recorded about its surfaces, and one faulty face, stops before the slow views.
  const unsaid=['wear','outfit'].map(n=>project(follow.result+'/'+n+'.blend'))
  fs.copyFileSync(project(start.result+'/wear.blend'),unsaid[0],fs.constants.COPYFILE_EXCL)
  const strip=`import bpy\n[m.pop('relief_note',None) for m in bpy.data.materials]\nf=bpy.data.meshes.new('Five')\nf.from_pydata([(2,0,0),(3,0,0),(3,0,1),(2.5,0,2),(2,0,1)],[],[(0,1,2,3,4)])\nbpy.data.collections['Outfit'].objects.link(bpy.data.objects.new('Five',f))\nbpy.ops.wm.save_as_mainfile(filepath=${JSON.stringify(unsaid[1])},copy=True)`
  const stripped=spawnSync(findBlender(),['--background','--factory-startup',project(start.result+'/outfit.blend'),
    '--python-exit-code','1','--python-expr',strip],{encoding:'utf8',windowsHide:true,timeout:120000})
  assert.equal(stripped.status,0,stripped.stdout+stripped.stderr)
  const stopped=cli(['check',r2.job,'--no-sheet','Only the materials matter here'],1)
  assert.match(stopped,/凹凸の絵を確認してください（5素材）/)
  assert.match(stopped,/Petrol satin/)
  assert.match(stopped,/面の作りを確認してください（1部品）.*Five：5角以上の面 1、最初の位置/)
  assert(!fs.existsSync(project(follow.result+'/front.png')))
  for(const file of unsaid)fs.rmSync(file)
  for(const item of follow.required)fs.copyFileSync(project(start.result+'/'+item),project(follow.result+'/'+item),fs.constants.COPYFILE_EXCL)
  assert.match(cli(['finish',r2.job,'No picture'],1),/compare-01/)
  fs.copyFileSync(project(start.result+'/compare-01.png'),project(follow.result+'/compare-01.png'),fs.constants.COPYFILE_EXCL)
  // A report that still lists a material to fix cannot be finished either.
  const surface=project(follow.result+'/relief.json'),good=fs.readFileSync(surface,'utf8'),wrong=JSON.parse(good)
  Object.values(wrong.parts)[0].fix.push('undecided')
  fs.writeFileSync(surface,JSON.stringify(wrong))
  assert.match(cli(['finish',r2.job,'Reviewing'],1),/凹凸の絵を確認してください（1素材）/)
  fs.writeFileSync(surface,good)
  const faces=project(follow.result+'/topology.json'),sound=fs.readFileSync(faces,'utf8'),broken=JSON.parse(sound)
  Object.assign(Object.values(broken.parts)[0],{fix:['ngons'],ngons:3})
  fs.writeFileSync(faces,JSON.stringify(broken))
  assert.match(cli(['finish',r2.job,'Reviewing'],1),/面の作りを確認してください（1部品）/)
  fs.writeFileSync(faces,sound)
  run('finish',r2.job,'Reviewing')
  const accept=run('accept',r2.job)
  assert.equal(snapshot().characters.at(-1).looks.at(-1).versions[0].body,sample.body)
  const adjusted=run('edit','--character',sample.character,'--outfit',accept.look,'--body',shape.body,'--text','Refit waist')
  const refit=run('begin',adjusted.job)
  assert.equal(refit.character.body.id,shape.body)
  assert.equal(refit.input.previous.bodyVersion,sample.body)
  assert.equal(refit.input.previousBody.source.path,first.bodies[0].source.path)
  assert.equal(refit.input.designHistory.at(-1).request,r1.job)
  assert.equal(refit.input.designHistory.at(-1).references.length,2)
  run('cancel',adjusted.job)
  const bodyJob=run('body','--character',sample.character,'--body',sample.body,'--text','Use the saved test shape')
  const bodyTask=run('begin',bodyJob.job)
  fs.copyFileSync(project(pair[1].source.path),project(bodyTask.result+'/body.blend'),fs.constants.COPYFILE_EXCL)
  assert.equal(run('check',bodyJob.job,'--size','256','--samples','1').review.length,4)
  assert.equal(run('finish',bodyJob.job,'Mannequin body').status,'review')
  assert.equal(snapshot().characters.at(-1).body,shape.body)
  run('accept',bodyJob.job)
  const updated=snapshot().characters.at(-1)
  assert.equal(updated.body,updated.bodies.at(-1).id)
  assert.equal(updated.bodies.at(-1).shots.length,4)
  assert.equal(updated.looks.at(-1).versions[0].body,sample.body)
  const automatic=await act('shape',{...sample,changes:{'1':.68},drawingRevision:2,matchDrawings:true,note:'Keep shoulders'})
  const autoTask=run('begin',automatic.job)
  assert.equal(autoTask.character.body.id,automatic.body)
  assert.deepEqual(autoTask.input.bodyDrawings.map(d=>d.direction),['front','side'])
  await act('saveDrawing',{...save,...automatic,file:null})
  fs.copyFileSync(project(pair[1].source.path),project(autoTask.result+'/body.blend'),fs.constants.COPYFILE_EXCL)
  const matchedCheck=run('check',automatic.job,'--size','256','--samples','1')
  assert.deepEqual(matchedCheck.sheet,['正面','側面'])
  assert.equal(matchedCheck.review.length,7)
  assert.equal(run('finish',automatic.job,'Body with matched views').status,'review')
  const matched=snapshot().characters.at(-1).jobs.at(-1)
  assert.equal(matched.result.compare.parts.length,2)
  for(const {file} of matched.result.compare.parts)assert(fs.statSync(project(file.path)).size>1000)
  const revise=run('revise',automatic.job,'--text','Slight change','--image',image)
  const revision=run('begin',revise.job)
  assert.equal(revision.input.references.length,3)
  assert.deepEqual(revision.input.bodyDrawings,autoTask.input.bodyDrawings)
  for(const file of [...revision.required,'compare-01.png','compare-02.png']){
    fs.copyFileSync(project(autoTask.result+'/'+file),project(revision.result+'/'+file),fs.constants.COPYFILE_EXCL)
  }
  run('finish',revise.job,'Rechecked')
  run('accept',revise.job)
  assert.deepEqual(snapshot().characters.at(-1).bodies.at(-1).drawings,sampleRefs.drawings)
  console.log('OK  Blender draws both calibrated comparisons, originals survive replacement, revision and adoption')
  console.log('OK  Blender, four renders, intersections, rework, adoption and refit. Max live coordinate difference in mm',max)
})
await serve(async(_,json)=>{
  const state=await json('/api/state')
  assert.equal(state.characters[0].name,'Example <&>')
  assert.deepEqual(Object.keys(state.characters[0].bodies[0].drawings),['side'])
  assert.equal(state.characters[0].bodies[0].drawings.side.pose.flipped,true)
  assert.equal(state.characters.length,render?4:3)
  assert.equal(fs.readFileSync(project(state.characters[1].bodies[0].source.path),'utf8'),content)
})
console.log('OK  Restart without data loss')

// Only synthetic fixtures in the new test project. Never copy the kit's actual masters here.
await serve(async(call,json,origin)=>{
  const female=path.join(bases,'female'),male=path.join(bases,'male')
  fs.mkdirSync(female)
  fs.mkdirSync(male)
  const f=path.join(female,'BaseBody_female.gltf'),m=path.join(male,'BaseBody_male.gltf')
  const other=JSON.stringify({asset:{version:'2.0',generator:'alternate'},nodes:[]})
  fs.writeFileSync(f,content)
  fs.writeFileSync(path.join(male,'sample.blend1'),'backup')
  assert.equal(cli(['bases']).bases[0].label,'女性用素体')
  cli(['set-base-version','../female','V22'],1)
  cli(['set-base-version','male','V1'],1)
  cli(['set-base-version','female','invalid'],1)
  const unlabeled=(await json('/api/state')).bundledBody.stamp
  assert.equal(cli(['set-base-version','female','V22']).name,'BaseBody_female.gltf')
  assert.equal((await call('/api/action',{action:'register',name:'stale',bundled:unlabeled})).status,409)
  // Simulate an in-place upgrade without removing the old kit's file.
  fs.writeFileSync(path.join(female,'BaseBody_female_v22.gltf'),other)
  const one=cli(['bases'])
  assert.equal(one.bases[0].name,'BaseBody_female.gltf')
  assert.equal(one.default,'female')
  assert.deepEqual(one.bases.map(b=>b.label),['女性用素体'])
  assert.match(cli(['register','--name','missing','--base','male'],1),/指定した素体/)
  cli(['register','--name','bad','--base','../male'],1)
  cli(['register','--name','two','--model',src,'--base','female'],1)
  const def=run('register','--name','Default')
  assert.deepEqual(def.base,{id:'female',version:'V22',label:'女性用素体'})
  fs.writeFileSync(m,other)
  cli(['set-base-version','male','V1'])
  const state=await json('/api/state')
  assert.equal(state.bundledBody.id,'female')
  assert.deepEqual(state.bundledBodies.map(b=>b.id),['female','male'])
  const [bf,bm]=state.bundledBodies
  assert.notEqual(bf.stamp,bm.stamp)
  assert(!(await fetch(origin+'/bodies/male/BaseBody_male.gltf')).ok)
  const request={action:'register',name:'Slot',bundled:bm.stamp,base:{id:'female'}}
  const added=await json('/api/action',request)
  assert.equal(added.base.id,'male')
  const viaCli=run('register','--name','Alternate','--base','male')
  assert.equal(viaCli.base.label,'男性用素体')
  const originalFile=state.characters.find(ch=>ch.id===def.character).bodies[0].source
  const download=await fetch(origin+'/media/'+originalFile.id)
  assert.match(download.headers.get('content-disposition'),/BaseBody_female\.gltf$/)
  assert.equal(await download.text(),content)
  const bodyOf=id=>snapshot().characters.find(c=>c.id===id).bodies[0]
  assert.equal(bodyOf(c).base,undefined)
  const before=bodyOf(added.character)
  assert.equal(fs.readFileSync(project(before.source.path),'utf8'),other)
  assert.equal(fs.readFileSync(project(bodyOf(def.character).source.path),'utf8'),content)
  assert.notEqual(before.source.path,bodyOf(viaCli.character).source.path)
  const job=run('body','--character',added.character,'--text','Test')
  const task=run('begin',job.job)
  assert.deepEqual(task.character.body.base,added.base)
  assert.equal(task.character.body.source.path,before.source.path)
  run('cancel',job.job)
  fs.renameSync(m,project('old-alt.gltf'))
  assert.equal((await call('/api/action',request)).status,409)
  fs.writeFileSync(m,content)
  assert.equal((await call('/api/action',request)).status,409)
  assert.equal((await json('/api/state')).bundledBodies[1].label,'男性用素体')
  assert.equal(cli(['set-base-version','male','V2']).name,'BaseBody_male.gltf')
  const updated=(await json('/api/state')).bundledBodies[1]
  assert.equal(updated.label,'男性用素体')
  assert.equal(updated.version,'V2')
  assert.equal(bodyOf(added.character).base.version,'V1')
  assert.equal(updated.name,bm.name)
  assert.equal(bodyOf(added.character).base.label,'男性用素体')
  assert.deepEqual(bodyOf(added.character),before)
  assert.equal(fs.readFileSync(project(before.source.path),'utf8'),other)
  fs.writeFileSync(path.join(male,'duplicate.gltf'),other)
  assert.match((await json('/api/state')).bundledBody.error,/male.*複数/)
  fs.renameSync(path.join(male,'duplicate.gltf'),project('unlisted.gltf'))
  console.log('OK  Default and selectable bases, saved identity, independent copies, missing, stale and duplicate slots')
})

// Personal masters survive restarts, stay private and never become release slots.
const privateBase=cli(['add-base','--name','長身タイプ','--model',src])
assert.match(privateBase.id,/^base_[a-f0-9]{20}$/)
cli(['add-base','--name','女性用素体','--model',src],1)
cli(['add-base','--name','長身タイプ','--model',src],2)
cli(['add-base','--name','画像','--model',image],1)
assert.equal(cli(['bases']).default,'female')
const extra=run('register','--name','Saved','--base',privateBase.id)
assert.deepEqual(extra.base,{id:privateBase.id,label:'長身タイプ',version:null})
const independent=snapshot().characters.find(v=>v.id===extra.character).bodies[0]
assert.equal(independent.origin,'saved')
const masterPath=project('atelier-data/imports/'+snapshot().savedBases[0].upload+'/source.gltf')
assert.notEqual(project(independent.source.path),masterPath)
const remember=run('register','--name','By label','--base','長身タイプ')
assert.equal(remember.base.id,privateBase.id)
const releaseSlots=JSON.parse(spawnSync(process.execPath,['studio/bundle.mjs','--all'],{cwd,encoding:'utf8'}).stdout)
assert.deepEqual(releaseSlots.bundledBodies.map(b=>b.id),['female','male'])
assert(!JSON.stringify(releaseSlots).includes(privateBase.id))
let savedSelection
await serve(async(call,json)=>{
  const item=(await json('/api/state')).savedBases[0]
  assert.equal(item.label,'長身タイプ')
  assert(!item.path&&!item.upload&&!item.sha256)
  savedSelection={action:'register',name:'Reused',bundled:item.stamp}
  const file=(await json('/api/upload',JSON.parse(content),{'x-filename':'extra.gltf'})).id
  const added=await json('/api/action',{action:'addBase',name:'別の素体',file})
  assert.equal(added.label,'別の素体')
  assert.equal((await call('/api/action',{action:'addBase',name:'別の素体',file})).status,409)
  assert.equal((await call('/api/action',{action:'forgetBase',id:'female'})).status,404)
  assert.equal((await json('/api/state')).savedBases.length,2)
  assert.equal((await json('/api/action',savedSelection)).base.id,item.id)
  assert.notEqual(item.stamp,(await json('/api/state')).savedBases[1].stamp)
})
await serve(async(call,json)=>{
  assert.equal((await json('/api/action',savedSelection)).base.id,privateBase.id)
  fs.writeFileSync(masterPath,content.replace('2.0','2.1'))
  const state=await json('/api/state')
  assert(state.savedBases[0].error)
  assert(state.savedBases[1].stamp&&state.bundledBody.stamp)
  assert.equal((await call('/api/action',savedSelection)).status,409)
  fs.writeFileSync(masterPath,content)
  await json('/api/action',{action:'forgetBase',id:privateBase.id})
  assert.equal((await call('/api/action',savedSelection)).status,409)
  assert.equal((await json('/api/state')).savedBases.length,1)
  assert.equal(fs.readFileSync(project(independent.source.path),'utf8'),content)
  assert.equal(fs.readFileSync(masterPath,'utf8'),content)
  assert.deepEqual(snapshot().characters.find(v=>v.id===extra.character).bodies[0],independent)
  console.log('OK  Personal bases, names, private imports, restart, stale selections and independent copies')
})
