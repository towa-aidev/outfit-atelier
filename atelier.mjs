#!/usr/bin/env node
// Single entry point for the project folder, with no installation or npm dependencies.
import fs from 'node:fs'
import path from 'node:path'
import {spawn} from 'node:child_process'
import {setTimeout as delay} from 'node:timers/promises'
import {parseArgs} from 'node:util'
import {data, directory, read, expect, Problem, root, runFile, upload} from './studio/files.mjs'
import {userAction, agentAction, library, list, transaction, findJob} from './studio/library.mjs'
import {catalog, registration, setBaseVersion, addBase} from './studio/bundle.mjs'

const [action='start', ...args]=process.argv.slice(2)
const output=value=>console.log(typeof value==='string'?value:JSON.stringify(value,null,2))
const help=`Outfit Atelier  ·  Codex・Claude Codeから使う操作
  node atelier.mjs start | status | stop
  node atelier.mjs list | demo | bases
  node atelier.mjs add-base --name 表示名 --model ファイル   素体一覧に保存
  node atelier.mjs set-base-version female V2   bodies に置いた素体の管理用の版を記録
  node atelier.mjs register --name 名前 [--base 種類・ID・表示名 | --model ファイル] [--memo メモ]
    省略時は一覧の先頭を使います。女性用素体があれば優先します。種類・IDは bases で確認できます。
  node atelier.mjs preview --character c_… [--body b_…] --out Body-preview.html
  node atelier.mjs import --character c_… --name 名前 --model ファイル [--worn]
  node atelier.mjs body --character c_… --text 調整内容 [--image 参考画像]
  node atelier.mjs body --character c_… [--body b_…] --match-drawings [--text 追加の希望]
  node atelier.mjs new --character c_… --name 衣装名 --text デザイン
  node atelier.mjs new --character c_… --name 衣装名 --image 参考画像 [--text 補足]
  node atelier.mjs edit --character c_… --outfit o_… --text 変更点 [--version v_…] [--body b_…]
  node atelier.mjs begin [r_…]
  node atelier.mjs progress r_… 2 "状況"
  node atelier.mjs check r_… [--garment-group Outfit] [--body-group Avatar] [--draft]
      [--sheet sheet.json | --no-sheet 理由]   設定画と並べる。省略時は work/sheet.json
  node atelier.mjs finish r_… "変更点と未確認の範囲"
  node atelier.mjs fail r_… "理由"
  node atelier.mjs revise r_… --text 修正内容 [--image 参考画像]   確認待ちの結果をもう一度直す
  node atelier.mjs accept | reject | cancel | retry r_…
  node atelier.mjs blender inspect | measure | fit | topology | relief | layers | compare | bend | rig | export | standalone | lookbook | demo …`

async function call(session, route, options={}){
  const {origin,key}=session
  expect(/^http:\/\/127\.0\.0\.1:\d{4,5}$/.test(origin),'セッション情報を確認してください。')
  const res=await fetch(origin+route,{...options,redirect:'error',headers:{'x-atelier':key,...options.headers}})
  if(!res.headers.get('content-type')?.startsWith('application/json'))throw new Problem('プロジェクトとの接続を確認してください。')
  const body=await res.json()
  if(!res.ok)throw new Problem(body.error||'操作を実行できません。',res.status)
  return body
}
async function current(){
  if(!fs.existsSync(runFile))return null
  const session=read(runFile)
  try{
    const info=await call(session,'/api/ping',{signal:AbortSignal.timeout(3500)})
    if(info.pid===session.pid && info.ok)return session
  }catch{}
  try{process.kill(session.pid,0)}catch(err){if(err.code==='ESRCH')return null}
  throw new Problem('起動中のプロジェクトが応答しません。少し待ってから確認してください。')
}
async function start(foreground=false){
  directory()
  const existing=await current()
  if(existing)return existing
  const lock=path.join(data,'starting')
  let own=false
  for(let n=0;n<100;n++){
    try{
      fs.writeFileSync(lock,String(process.pid),{flag:'wx'})
      own=true
      break
    }catch(e){
      if(e.code!=='EEXIST')throw e
      if(fs.existsSync(lock)&&Date.now()-fs.statSync(lock).mtimeMs>30000){
        const pid=Number(fs.readFileSync(lock,'utf8'))
        if(Number.isSafeInteger(pid)&&pid>0){
          try{process.kill(pid,0)}catch(err){if(err.code==='ESRCH')fs.unlinkSync(lock)}
        }
      }
      await delay(120)
      const running=await current()
      if(running)return running
    }
  }
  expect(own,'起動処理が重なっています。少し待ってからお試しください。')
  try{
    const existing=await current()
    if(existing)return existing
    if(foreground){
      const {serve}=await import('./studio/http.mjs')
      await serve()
    }else{
      const log=fs.openSync(path.join(data,'server.log'),'a')
      try{
        const child=spawn(process.execPath,[path.join(root,'atelier.mjs'),'_run',String(process.pid)],{
          cwd:root,detached:true,windowsHide:true,stdio:['ignore',log,log]
        })
        child.unref()
      }finally{fs.closeSync(log)}
    }
    for(let i=0;i<120;i++){
      await delay(100)
      const session=await current()
      if(session)return session
    }
    throw new Problem('起動できませんでした。atelier-data/server.log を確認してください。')
  }finally{if(own)fs.unlinkSync(lock)}
}
async function sendFile(filename) {
  const file=path.resolve(filename)
  const stat=fs.statSync(file)
  expect(stat.isFile(),'ファイルを選んでください。')
  const res=await upload(fs.createReadStream(file),path.basename(file),stat.size)
  return res.id
}
async function blender(){
  const {findBlender}=await import('./studio/blender.mjs')
  const [command,...options]=args
  expect(['inspect','measure','fit','topology','relief','layers','compare','bend','rig','export','standalone','demo','lookbook'].includes(command),help)
  const program=findBlender()
  expect(program,'Blenderの場所を BLENDER で指定してください。')
  const single=['demo','lookbook','compare','bend','rig'].includes(command)
  const script=path.join(root,'skills','outfit-atelier','scripts',(single?command:'outfit')+'.py')
  const proc=spawn(program,['--background','--factory-startup','--disable-autoexec','-noaudio','--python-exit-code','1',
    '--python',script,'--',...(single?[]:[command]),...options],{stdio:'inherit',windowsHide:true})
  process.exitCode=await new Promise((resolve,reject)=>{
    proc.once('error',reject)
    proc.once('close',code=>resolve(code??1))
  })
}
function baseChoices(){
  const {bundledBody,bundledBodies,savedBases}=catalog()
  const choices=[...bundledBodies,...savedBases.filter(b=>b.stamp)]
  if(!choices.length)expect(!bundledBody?.error,bundledBody?.error)
  return choices
}
async function main(){
  expect(Number(process.versions.node.split('.')[0])>=22,'Node.js 22以上を用意してください。')
  if(action==='help'||action==='--help')return output(help)
  if(action==='blender')return blender()
  if(action==='set-base-version'){
    expect(args.length===2,help)
    return output(setBaseVersion(args[0],args[1]))
  }
  if(action==='bases'){
    const choices=baseChoices()
    return output({default:choices[0]?.id??null,bases:choices.map(({id,version,label,name,size})=>({id,version,label,name,size}))})
  }
  if(action==='add-base'){
    const opt={type:'string'}
    const {values:{model,name}}=parseArgs({args,options:{model:opt,name:opt}})
    expect(model&&name?.trim(),help)
    directory()
    return output(await addBase({name,file:await sendFile(model)}))
  }
  if(action==='preview'){
    const str={type:'string'}
    const {values:v}=parseArgs({args,options:{character:str,body:str,out:str}})
    expect(v.character&&v.out&&path.extname(v.out).toLowerCase()==='.html',help)
    const dest=path.resolve(v.out)
    expect(!fs.existsSync(dest),'別のHTMLファイル名を指定してください。')
    const {byId,bodyFor}=await import('./studio/library.mjs')
    const ch=byId(library().characters,v.character)
    const b=bodyFor(ch,v.body)
    const ids={character:ch.id,body:b.id}
    if(!b.scan||b.scan.schema!==3)await (await import('./studio/blender.mjs')).buildBody({action:'scan',...ids})
    const html=await (await import('./studio/portable.mjs')).portable(ids)
    fs.writeFileSync(dest,html,{flag:'wx',mode:0o600})
    const scan=bodyFor(byId(library().characters,ch.id),b.id).scan
    return output({file:dest,...ids,base:b.base,controls:scan.keys.length,live:scan.keys.filter(k=>k.live).length,drivers:scan.driverCount})
  }
  if(action==='check'){
    directory()
    const {check}=await import('./studio/check.mjs')
    return output({result:await check(args)})
  }
  if(action==='_run'){
    expect(fs.readFileSync(path.join(data,'starting'),'utf8')===args[0],'start から起動してください。')
    const {serve}=await import('./studio/http.mjs')
    return serve()
  }
  const agent=['list','begin','progress','finish','fail','stop']
  const user=['register','demo','import','body','new','edit','retry','cancel','accept','reject','revise']
  expect([...user,...agent,'start','serve','status'].includes(action),help)
  directory()
  const control=['start','serve','stop','status'].includes(action)
  const session=!control?null:['status','stop'].includes(action)?await current():await start(action==='serve')
  if(control&&!session)return output('停止中です。')
  if(action==='serve')return
  async function post(p,cli=true){
    if(p.action==='list')return list(library())
    if(p.action==='demo')return (await import('./studio/blender.mjs')).buildBody(p)
    if(p.action==='stop')return call(session,'/api/agent',{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)
    })
    return transaction(state=>cli?agentAction(state,p):userAction(state,p))
  }
  const url=session?session.origin+'/':undefined
  if(action==='status'||action==='start'){
    const summary=await post({action:'list'})
    const requests=summary.flatMap(c=>c.requests.map(j=>({character:c.name,...j})))
    return output({url,characters:summary.filter(c=>!c.archived).length,...catalog(),requests})
  }
  if(agent.includes(action)){
    const payload={action,job:args[0],step:action==='progress'?Number(args[1]):undefined,
      note:args.slice(action==='progress'?2:1).join(' ')}
    return output({url,result:await post(payload)})
  }
  if(['accept','reject','retry','cancel'].includes(action)){
    const all=library()
    const c=all.characters.find(c=>c.jobs.some(j=>j.id===args[0]))
    expect(c,'対象の依頼を選んでください。')
    return output({url,result:await post({action,job:args[0],character:c.id},false)})
  }
  if(action==='revise'){
    const opt={type:'string'}
    const {values:{text,image},positionals}=parseArgs({args,allowPositionals:true,options:{text:opt,image:{...opt,multiple:true}}})
    expect(positionals.length===1&&text?.trim(),help)
    const [c,job]=findJob(library(),positionals[0])
    expect(job.status==='review','確認待ちの結果を選んでください。採用済みの衣装は edit で調整できます。')
    const refs=[]
    for(const file of image||[])refs.push(await sendFile(file))
    return output({url,result:await post({action:'queue',character:c.id,kind:job.kind,name:job.name,body:job.body,look:job.look,
      version:job.version,redo:job.id,note:text,refs},false)})
  }
  const str={type:'string'}
  const {values:v}=parseArgs({args,options:{character:str,model:str,base:str,body:str,name:str,text:str,memo:str,
    outfit:str,version:str,reuse:str,image:{type:'string',multiple:true},worn:{type:'boolean'},'match-drawings':{type:'boolean'}}})
  const p={action,character:v.character,body:v.body,name:v.name,note:v.text,memo:v.memo,
    look:v.outfit,version:v.version,worn:v.worn,refs:[]}
  if(['body','edit','new'].includes(action)){
    p.action='queue'
    p.kind=action==='new'?(v.image?.length?'image':'text'):action
  }
  if(v['match-drawings']){
    expect(action==='body'&&!v.image&&!v.reuse&&!v.model,'--match-drawings は body で保存済みの下絵を使うときに指定してください。')
    p.matchDrawings=true
  }
  if(v.base!==undefined){
    expect(action==='register','--base はキャラ登録に使います。')
    expect(v.model===undefined,'--base と --model は同時に指定できません。')
  }
  if(v.model!==undefined)p.file=await sendFile(v.model)
  else if(action==='register'){
    const choices=baseChoices()
    const model=v.base===undefined?choices[0]:choices.find(b=>b.id===v.base||b.label===v.base)
    expect(model?.stamp,v.base===undefined?
      '素体がありません。--model で指定するか、add-base で素体を追加してください。':
      '指定した素体がありません。node atelier.mjs bases で一覧を確認してください。')
    p.bundled=model.stamp
  }
  if(v.reuse)p.extra=await sendFile(v.reuse)
  for(const file of v.image||[])p.refs.push(await sendFile(file))
  output({url,result:await post(await registration(p),false)})
}
main().catch(e=>{console.error(e.message);process.exitCode=e.code===409?2:1})
