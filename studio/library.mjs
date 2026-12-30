import path from 'node:path'
import fs from 'node:fs'
import {Problem, expect, text, timestamp, makeId, data, read, write, fileIndex, models, pictures,
  imported, regular, folder, local, validateFile, asset} from './files.mjs'

const file = path.join(data,'library.json')
export const phases = {
  body:['素体と体型の確認','ボディの調整','見た目と可動部の確認','調整版の保存'],
  text:['デザインと採寸','衣装のモデリング','試着と調整','四方向の撮影・保存'],
  image:['資料の確認と採寸','衣装のモデリング','試着と調整','四方向の撮影・保存'],
  edit:['元の衣装と変更点の確認','選んだ箇所の調整','試着と比較','四方向の撮影・保存']
}
export const active = ['queued','working','review']
export const byId = (list,id) => {
  const item = list.find(x=>x.id===id)
  expect(item,'指定されたキャラ、版、または依頼が見つかりません。',404)
  return item
}
const next = (tag, items, values) => ({id:makeId(tag),no:items.length+1, created:timestamp(),...values})
export function library() {
  const s = fs.existsSync(file) ? read(file) : {version:1,rev:0,characters:[]}
  expect(s.version===1 && Array.isArray(s.characters),'保存形式が異なります。元のフォルダーを確認してください。')
  return s
}
export function commit(state) {
  state.rev++
  write(file, state)
}
// The browser and the Codex CLI can be in separate sessions. Serialize writes, even
// when the browser is closed. Blender never runs while the library lock is held.
export async function transaction(change) {
  const lock=path.join(data,'library.lock')
  for(let i=0;i<300;i++){
    try{
      fs.writeFileSync(lock,String(process.pid),{flag:'wx',mode:0o600})
    }catch(e){
      if(e.code!=='EEXIST')throw e
      if(i===50){
        try{
          const pid=Number(fs.readFileSync(lock,'utf8'))
          if(pid>0 && Number.isSafeInteger(pid)){
            try{ process.kill(pid,0) }
            catch(e){
              if(e.code==='ESRCH' && fs.readFileSync(lock,'utf8')===String(pid))fs.unlinkSync(lock)
            }
          }
        }catch(e){if(e.code!=='ENOENT')throw e}
      }
      await new Promise(resolve=>setTimeout(resolve,50))
      continue
    }
    try{
      const state=library()
      const result=change(state)
      expect(!result?.then,'保存処理を確認してください。')
      commit(state)
      return result
    }finally{fs.unlinkSync(lock)}
  }
  throw new Problem('ほかの操作を保存中です。少し待ってからお試しください。',409)
}
export function addCharacter(state, name, memo, source, scan=null, demo=false) {
  const first = next('b',[],{label:'登録時',source,scan,shots:[]})
  const ch={id:makeId('c'),name:text(name,64,true),memo:text(memo,1600),created:timestamp(),
    body:first.id,bodies:[first],looks:[],jobs:[],demo}
  state.characters.push(ch)
  return ch
}
export function addLook(ch, name, version) {
  const look = {id:makeId('o'),name:text(name,80,true),current:version.id,versions:[version]}
  ch.looks.push(look)
  return look
}
export function bodyFor(ch, id) { return byId(ch.bodies,id || ch.body) }
const takeImages = (ids=[])=>{
  expect(Array.isArray(ids)&&ids.length<=6,'画像は6枚までです。')
  return ids.map(id=>imported(id,pictures))
}
// Store the original import once. Body versions and requests each keep their
// own placement and asset reference, including an explicit empty set after removal.
const directions=['front','side']
export function checkDrawingRevision(body,revision){
  expect(revision===(body.drawingRevision??0),'別の画面で下絵が変わりました。最新の内容を表示してからやり直してください。',409)
}
function saveDrawing(ch,p){
  const body=byId(ch.bodies,p.body)
  const key=p.direction
  expect(directions.includes(key),'正面か側面を選んでください。')
  checkDrawingRevision(body,p.drawingRevision)
  const drawings={...body.drawings}
  if(p.file===null)delete drawings[key]
  else{
    const file=p.file===undefined?drawings[key]?.file:imported(p.file,pictures)
    expect(file,'先に下絵を選んでください。')
    regular(file.path)
    const {x,z,height,scale,flipped,opacity,visible}=p.pose||{}
    expect([x,z,height,scale,opacity].every(Number.isFinite)&&height>0&&
      Math.max(Math.abs(x),Math.abs(z),height)<=1e9&&scale>=10&&scale<=400&&opacity>=0&&opacity<=100&&
      typeof flipped==='boolean'&&typeof visible==='boolean','下絵の位置、大きさ、向きと不透明度を確認してください。')
    drawings[key]={file,pose:{x,z,height,scale,flipped,opacity,visible}}
  }
  body.drawings=drawings
  body.drawingRevision=(body.drawingRevision??0)+1
  return {character:ch.id,body:body.id,drawings,drawingRevision:body.drawingRevision}
}
function inheritDrawings(drawings){
  return drawings?{drawings:structuredClone(drawings)}:{}
}
function drawingFiles(drawings){
  return directions.filter(d=>drawings[d]).map(d=>drawings[d].file)
}
function matchBody(job,body,p){
  expect(job.kind==='body'&&!p.redo&&!job.refs.length&&!job.extra,'下絵からの調整はボディの依頼で指定してください。')
  if(p.drawingRevision!==undefined)checkDrawingRevision(body,p.drawingRevision)
  const drawings=body.drawings||{}
  const refs=drawingFiles(drawings)
  expect(refs.length,'この版の正面画像か側面画像を設定してください。')
  for(const f of refs)validateFile(regular(f.path))
  job.drawings=structuredClone(drawings)
  job.refs=refs
  const focus=[drawings.front&&'正面の幅とバランス',drawings.side&&'側面の厚みと曲線'].filter(Boolean).join('、')
  job.note='保存した下絵に合わせて、'+focus+'を調整してください。身長と顔・髪を保ち、姿勢や髪、服の輪郭を体型に含めず、見えない部分は今の形を優先してください。'+
    (job.note?'\n追加の希望　'+job.note:'')
}
// The viewer projects +X to the right in front and +Y to the right in profile.
// Keep the actual centre and span in mm even if a new mesh has different bounds.
export function bodyDrawings(job){
  return directions.filter(d=>job.drawings?.[d]).map(direction=>{
    const {file,pose}=job.drawings[direction]
    const front=direction==='front'
    return {direction,...compact(file),pose,angle:front?0:90,horizontal:front?'+X':'+Y',
      centerMm:front?[pose.x,0,pose.z]:[0,pose.x,pose.z],heightMm:pose.height*pose.scale/100}
  })
}
export function findJob(state,id) {
  const people=state.characters.filter(c=>c.jobs.some(j=>j.id===id))
  expect(people.length===1,'依頼が見つかりません。開いているプロジェクトを確認してください。',404)
  return [people[0], byId(people[0].jobs,id)]
}
export function queue(ch,p) {
  const kind=p.kind
  expect(Object.hasOwn(phases,kind),'依頼の種類を確認してください。')
  const ref=takeImages(p.refs)
  const match=p.matchDrawings===true
  const instruction=text(p.note,6000,(!match&&kind!=='image')||!!p.redo)
  const prior=kind==='edit'?byId(ch.looks,p.look):null
  const previous=prior?byId(prior.versions,p.version||prior.current):null
  const body=bodyFor(ch,p.body||previous?.body)
  const name=prior?.name||text(p.name,80,kind!=='body')||(match?'下絵に合わせた体型調整':'体型の調整')
  const extra=p.extra?imported(p.extra,models):null
  const job={id:makeId('r'),created:timestamp(),kind,name,note:instruction,refs:ref,extra,
    body:body.id,look:prior?.id,version:previous?.id,status:'queued',step:0,log:[]}
  if(match)matchBody(job,body,p)
  if(p.redo){
    const old=byId(ch.jobs,p.redo)
    expect(old.status==='review' && old.kind===kind && old.look===job.look && old.version===job.version && old.body===job.body,'見直し元の結果を確認してください。')
    job.redo=old.id
    if(old.drawings)job.drawings=structuredClone(old.drawings)
    job.refs=ref.length?[...drawingFiles(old.drawings||{}),...ref]:old.refs
    job.extra=extra||old.extra
    old.status='revised'
  }
  expect(kind!=='image'||job.refs.length>0,'参考画像を少なくとも1枚選んでください。')
  ch.jobs.push(job)
  return job
}
function history(job,status,step,line) {
  job.step=step
  job.status=status
  job.log.push({time:timestamp(),step,line})
}
export function decide(ch,p) {
  const job=byId(ch.jobs,p.job)
  if(p.action==='cancel'){
    expect(['queued','working'].includes(job.status),'この依頼はすでに終了しています。')
    history(job,'canceled',job.step,'依頼を中止しました。')
  } else if(p.action==='retry'){
    expect(['failed','canceled','rejected'].includes(job.status),'再依頼する内容を確認してください。')
    const copy={...job,id:makeId('r'),created:timestamp(),status:'queued',step:0,log:[]}
    delete copy.result
    delete copy.noteFromAgent
    ch.jobs.push(copy)
    return copy
  } else {
    expect(job.status==='review','確認待ちの結果を選んでください。')
    if(p.action==='reject'){
      history(job,'rejected',4,'採用せず履歴に残しました。')
    } else {
      expect(p.action==='accept' && job.result,'採用する結果を選んでください。')
      for(const f of fileIndex(job.result).values())regular(f.path)
      const info={label:job.name,job:job.id,shots:job.result.shots,note:job.noteFromAgent}
      if(job.kind==='body'){
        const parent=bodyFor(ch,job.body)
        const ver=next('b',ch.bodies,{...info,parent:job.body,base:parent.base,source:job.result.body,
          ...inheritDrawings(job.drawings??parent.drawings)})
        ch.bodies.push(ver)
        ch.body=ver.id
        job.approved=ver.id
      }else{
        let look=job.look?byId(ch.looks,job.look):null
        const ver=next('v',look?.versions||[],{...info,body:job.body,parent:job.version,
          wear:job.result.wear,outfit:job.result.outfit,report:job.result.fit})
        if(look){ look.versions.push(ver);look.current=ver.id }
        else look=addLook(ch,job.name,ver)
        job.approved=ver.id
        job.approvedLook=look.id
      }
      history(job,'accepted',4,'採用して新しい版として保存しました。')
    }
  }
  return job
}
export function userAction(state,p) {
  if(p.action==='register'){
    const ch=addCharacter(state,p.name,p.memo,imported(p.file,models))
    if(p.bundled===true){
      ch.bodies[0].origin=p.base.id.startsWith('base_')?'saved':'bundled'
      ch.bodies[0].base=p.base
    }
    return {character:ch.id,body:ch.body,base:ch.bodies[0].base}
  }
  const ch=byId(state.characters,p.character)
  switch(p.action){
    case 'profile':
      ch.name=text(p.name,64,true);ch.memo=text(p.memo,1600);break
    case 'archive':
      expect(!ch.jobs.some(j=>active.includes(j.status))||!p.archived,'進行中の依頼を完了するか中止してください。')
      ch.archived=!!p.archived;break
    case 'saveDrawing':return {...saveDrawing(ch,p),rev:state.rev+1}
    case 'selectBody':
      ch.body=bodyFor(ch,p.body).id;break
    case 'selectLook':{
      const look=byId(ch.looks,p.look)
      look.current=byId(look.versions,p.version).id
      return {character:ch.id,look:look.id}
    }
    case 'import':{
      const file=imported(p.file,models)
      const k=p.worn?'wear':'outfit'
      const shots=takeImages(p.refs).map((f,i)=>({angle:['front','left','back','right'][i]||'detail',file:f}))
      const ver=next('v',[],{label:'持ち込み',body:bodyFor(ch,p.body).id,[k]:file,shots,note:text(p.note)})
      const look=addLook(ch,p.name,ver)
      return {character:ch.id,look:look.id}
    }
    case 'queue':return {character:ch.id,job:queue(ch,p).id}
    case 'cancel':case 'retry':case 'accept':case 'reject':{
      const job=decide(ch,p)
      return {character:ch.id,job:job.id,look:job.approvedLook}
    }
    default:throw new Problem('操作を確認してください。')
  }
  return {character:ch.id}
}
export function addBody(ch,base,source,scan,label,changes) {
  const ver=next('b',ch.bodies,{label:text(label,80)||'スライダー調整',parent:base.id,base:base.base,source,scan,changes,shots:[],
    ...inheritDrawings(base.drawings)})
  ch.bodies.push(ver)
  return ver
}
const required = kind => kind==='body' ?
  ['body.blend','front.png','left.png','back.png','right.png'] :
  ['wear.blend','outfit.blend','front.png','left.png','back.png','right.png','fit.json','relief.json','topology.json','layers.json']
// Requests with pictures also show the result beside them, or say why that is not possible.
export const needs = job => [...required(job.kind),...(job.drawings||(job.kind!=='body'&&job.refs?.length)?['compare.json']:[])]
const reliefWords={undecided:'凹凸の絵も「なし」の記録もない',bump_only:'Blenderの計算だけで絵がない',missing:'画像を読めない',flat:'凹凸の絵が平ら',
  color_space:'Non-Colorになっていない',no_color_picture:'色の絵がない',name:'色の絵と名前がそろっていない',layout:'色の絵と並べ方が違う'}
// Every garment material has a normal map picture or a recorded reason for having none.
export function checkRelief(report){
  const parts=Object.entries(report?.parts||{})
  expect(parts.length&&report.materials===parts.length&&parts.every(([,x])=>Array.isArray(x?.fix)&&Array.isArray(x.look)),
    '凹凸の絵の検査結果を relief.json に登録してください。')
  const bad=parts.filter(([,x])=>x.fix.length)
  expect(!bad.length,`凹凸の絵を確認してください（${bad.length}素材）。`
    +bad.slice(0,12).map(([name,x])=>`${name}：${x.fix.map(f=>reliefWords[f]||f).join('・')}`).join('、')+(bad.length>12?' ほか':'')
    +'。決まりと直し方は skills/outfit-atelier/references/tailoring.md の「凹凸の絵」にあります。')
  return {pictures:report.pictures,smooth:report.smooth,look:parts.filter(([,x])=>x.look.length).map(([name])=>name)}
}
const faceWords={ngons:'5角以上の面',loose_vertices:'面のない点',loose_edges:'面のない辺',crowded_edges:'3枚以上の面が付く辺',
  degenerate_triangles:'つぶれた面'}
// Faults in the faces stop a request, unless the maker recorded why a piece stays as it is.
export function checkTopology(report){
  const parts=Object.entries(report?.parts||{})
  expect(parts.length&&report.objects===parts.length&&Number.isSafeInteger(report.triangles)
    &&parts.every(([,x])=>Array.isArray(x?.fix)&&Array.isArray(x.look)),'面の作りの検査結果を topology.json に登録してください。')
  const bad=parts.filter(([,x])=>x.fix.length)
  const place=x=>{const p=x.where_mm?.[x.fix[0]]?.[0];return Array.isArray(p)?`、最初の位置 ${p.join(', ')} mm`:''}
  expect(!bad.length,`面の作りを確認してください（${bad.length}部品）。`
    +bad.slice(0,12).map(([name,x])=>`${name}：${x.fix.map(f=>`${faceWords[f]||f} ${x[f]}`).join('・')}${place(x)}`).join('／')+(bad.length>12?' ほか':'')
    +'。直し方と、理由を記録してそのまま残す方法は skills/outfit-atelier/references/retopology.md の「確かめる」にあります。')
  return {triangles:report.triangles,look:parts.filter(([,x])=>x.look.length).map(([name])=>name)}
}
function small(directory,name){
  const f=path.join(directory,name)
  expect(fs.statSync(f).size<8*1024*1024,name+' のサイズを確認してください。')
  try{return read(f)}catch{throw new Problem(name+' を読み込めません。')}
}
// Crossings between garment pieces are reported, not forbidden. Seams and ties cross on purpose.
export function checkLayers(report){
  expect(Number.isSafeInteger(report?.to_look)&&Array.isArray(report.crossings)&&report.crossings.length===report.to_look
    &&Array.isArray(report.joints),'服どうしの重なりの結果を layers.json に登録してください。')
  return {look:report.to_look,joined:report.joints.length,
    pairs:report.crossings.slice(0,40).map(x=>({pieces:x.pieces,count:x.triangle_pairs}))}
}
export function checkCompare(report){
  const parts=report?.parts,reason=typeof report?.reason==='string'?report.reason.trim():''
  expect(Array.isArray(parts)&&parts.length<=24&&(parts.length||reason)&&parts.every(x=>/^compare-\d\d\.png$/.test(x?.picture)&&x.name),
    '設定画と並べた画像がありません。check に --sheet で並べ方を渡すか、並べられない理由を --no-sheet で書いてください。')
  return {reason:text(reason,400),parts:parts.map(x=>({name:text(x.name,80,true),picture:x.picture}))}
}
function compact(value) {
  if(!value)return null
  return {label:value.name,path:value.path}
}
function brief(v){
  if(!v)return null
  return {id:v.id,number:v.no,label:v.label,base:v.base,comment:v.note,bodyVersion:v.body,wear:compact(v.wear),
    outfit:compact(v.outfit),source:compact(v.source),images:v.shots?.map(s=>compact(s.file))}
}
// Collect the design brief and source pictures from this branch only, newest first.
function historyOf(ch,job,look,base){
  const previous=[]
  const seen=new Set()
  let cursor=job.redo || base?.job
  while(cursor&&!seen.has(cursor)){
    const prev=byId(ch.jobs,cursor)
    seen.add(cursor)
    previous.push({request:prev.id,kind:prev.kind,instructions:prev.note,references:prev.refs.map(compact),
      fittedBody:prev.body,summary:prev.noteFromAgent})
    cursor=prev.redo || (look && prev.version ? byId(look.versions,prev.version).job : null)
  }
  return previous
}
function task(ch,job) {
  const work=folder('requests',job.id,'work'), out=folder('requests',job.id,'result')
  const body=bodyFor(ch,job.body)
  const look=job.look?byId(ch.looks,job.look):null
  const ver=look?byId(look.versions,job.version):null
  const old=job.redo?byId(ch.jobs,job.redo):null
  return {request:job.id,kind:job.kind,steps:phases[job.kind],step:job.step,progress:job.log.slice(-2),
    guide:['AGENTS.md','skills/outfit-atelier/SKILL.md','skills/outfit-atelier/references/run.md','skills/outfit-atelier/references/tailoring.md',
      ...(job.kind==='body'?[]:['skills/outfit-atelier/references/retopology.md'])],
    character:{id:ch.id,name:ch.name,memo:ch.memo,body:brief(body)},
    input:{name:job.name,instructions:job.note,references:job.refs.map(compact),reuse:compact(job.extra),previous:brief(ver),
      previousBody:ver&&ver.body!==body.id?brief(bodyFor(ch,ver.body)):null,
      ...(job.drawings?{bodyDrawings:bodyDrawings(job)}:{}),
      designHistory:historyOf(ch,job,look,ver),
      revisionOf:old?{request:old.id,original:old.note,result:old.result}:null},
    work:local(work),result:local(out),required:needs(job),
    report:[`node atelier.mjs progress ${job.id} 2 "進み具合"`,`node atelier.mjs check ${job.id}`,
      `node atelier.mjs finish ${job.id} "変更点と未確認の範囲"`,
      `node atelier.mjs fail ${job.id} "理由"`]}
}
function publish(job){
  const directory=folder('requests',job.id,'result')
  const names=needs(job)
  const missing=names.filter(n=>!fs.existsSync(path.join(directory,n)))
  expect(!missing.length,'成果物が不足しています。'+missing.join('、'))
  for(const n of names)validateFile(path.join(directory,n))
  if(job.kind!=='body'){
    const f=path.join(directory,'fit.json')
    expect(fs.statSync(f).size<128*1024*1024,'交差レポートのサイズを確認してください。')
    let json
    try {json=read(f)}catch{throw new Problem('fit.json を読み込めません。')}
    expect(Number.isSafeInteger(json?.triangle_pairs)&&json.triangle_pairs>=0&&Array.isArray(json.contacts)
      && Object.keys(json.body||{}).length && Object.keys(json.garments||{}).length,'試着検査の結果を fit.json に登録してください。')
  }
  let relief=null
  if(job.kind!=='body'){
    const f=path.join(directory,'relief.json')
    expect(fs.statSync(f).size<8*1024*1024,'relief.json のサイズを確認してください。')
    let json
    try {json=read(f)}catch{throw new Problem('relief.json を読み込めません。')}
    relief=checkRelief(json)
  }
  let layers=null,sheet=null,faces=null
  if(job.kind!=='body')faces=checkTopology(small(directory,'topology.json'))
  if(job.kind!=='body')layers=checkLayers(small(directory,'layers.json'))
  if(names.includes('compare.json')){
    sheet=checkCompare(small(directory,'compare.json'))
    for(const part of sheet.parts)validateFile(path.join(directory,part.picture))
  }
  const published=folder('requests',job.id,makeId('saved'))
  const result={shots:[]}
  for(const n of names){
    const input=path.join(directory,n)
    const copy=path.join(published,n)
    fs.copyFileSync(input,copy,fs.constants.COPYFILE_EXCL)
    if(n==='compare.json')continue
    const item=asset(copy)
    const key=n.split('.')[0]
    if(n.endsWith('.png'))result.shots.push({angle:key,file:item})
    else result[key]=item
  }
  if(result.fit){
    const report=read(regular(result.fit.path))
    result.contacts=report.triangle_pairs
    result.visual=Object.keys(report.visual_only||{})
  }
  if(relief)result.surface=relief
  if(faces)result.faces=faces
  if(layers)result.overlap=layers
  if(sheet){
    result.compare={reason:sheet.reason,parts:sheet.parts.map(part=>{
      const copy=path.join(published,part.picture)
      fs.copyFileSync(path.join(directory,part.picture),copy,fs.constants.COPYFILE_EXCL)
      return {name:part.name,file:asset(copy,part.name+'.png')}
    })}
  }
  return result
}
export function list(state) {
  return state.characters.map(c=>({
    id:c.id,name:c.name,body:c.body,archived:!!c.archived,
    bodies:c.bodies.map(v=>({id:v.id,number:v.no,label:v.label,base:v.base,
      ...(v.drawings?{drawings:directions.filter(d=>v.drawings[d])}:{})})),
    outfits:c.looks.map(o=>({id:o.id,name:o.name,current:o.current,versions:o.versions.map(v=>({id:v.id,body:v.body,no:v.no}))})),
    requests:c.jobs.filter(j=>active.includes(j.status)).map(j=>({id:j.id,kind:j.kind,name:j.name,status:j.status,step:j.step}))
  }))
}
export function agentAction(state,p){
  if(p.action==='list')return list(state)
  let id=p.job
  if(!id && p.action==='begin'){
    const jobs=state.characters.flatMap(c=>c.jobs.filter(j=>['queued','working'].includes(j.status)))
    expect(jobs.length===1,'依頼を一つ選んでください。node atelier.mjs list で確認できます。')
    id=jobs[0].id
  }
  const [ch,job]=findJob(state,id)
  expect(job.status!=='canceled','この依頼は中止されました。作業を止めてください。',409)
  if(p.action==='begin'){
    expect(job.status==='queued'||job.status==='working','この依頼の制作は終了しています。')
    if(job.status==='queued')history(job,'working',1,phases[job.kind][0])
    return task(ch,job)
  }
  expect(job.status==='working','制作中の依頼を指定してください。',409)
  const line=text(p.note,1800,true)
  if(p.action==='progress'){
    expect(Number.isInteger(p.step)&&p.step>=job.step&&p.step<=phases[job.kind].length,'現在の工程番号を確認してください。')
    history(job,'working',p.step,line)
  }else if(p.action==='fail')history(job,'failed',job.step,line)
  else if(p.action==='finish'){
    job.result=publish(job)
    job.noteFromAgent=line
    history(job,'review',4,'仕上がりを確認してください。')
  }else throw new Problem('未対応の操作です。')
  return {id:job.id,status:job.status,step:job.step,view:`#${ch.id}/job/${job.id}`}
}
