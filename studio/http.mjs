import http from 'node:http'
import fs from 'node:fs'
import path from 'node:path'
import {once} from 'node:events'
import {randomBytes} from 'node:crypto'
import {data, directory, read, write, expect, Problem, root, runFile, regular, mime, fileIndex, upload} from './files.mjs'
import {library, userAction, transaction, phases} from './library.mjs'
import {buildBody, findBlender} from './blender.mjs'
import {catalog, registration, addBase, forgetBase} from './bundle.mjs'
import {portable} from './portable.mjs'
import {baseSuffix} from './web/sliders.mjs'

const web = path.join(root,'studio','web')
const publicFiles = new Map([
  ['/',[path.join(web,'index.html'),'text/html; charset=utf-8']],
  ['/LICENSE',[path.join(root,'LICENSE'),'text/plain; charset=utf-8']],
  ...['app.js','viewer.js','icons.js','morphs.mjs','sliders.mjs','references.mjs','body-drawings.mjs'].map(name=>['/'+name,[path.join(web,name),'text/javascript; charset=utf-8']]),
  ['/style.css',[path.join(web,'style.css'),'text/css; charset=utf-8']],
  ['/mark.svg',[path.join(web,'mark.svg'),'image/svg+xml']],
  ['/sample.webp',[path.join(root,'showcase','demo.webp'),'image/webp']]
])
const json=(res,data,status=200)=>{
  res.writeHead(status,{'Content-Type':'application/json; charset=utf-8'})
  res.end(JSON.stringify(data))
}
async function payload(req) {
  expect(req.headers['content-type']?.startsWith('application/json'),'JSON形式で送ってください。')
  let bytes=0
  const chunks=[]
  for await (const part of req){
    bytes+=part.length
    expect(bytes<1024*1024,'入力が長すぎます。')
    chunks.push(part)
  }
  let p
  try { p=JSON.parse(Buffer.concat(chunks).toString()) } catch { throw new Problem('入力を読み取れません。') }
  expect(p && typeof p==='object' && !Array.isArray(p),'入力を確認してください。')
  return p
}
// Keep original source names and revision IDs in storage. The browser and its
// Content-Disposition header must agree, including for pre-update registrations.
function downloadLibrary(){
  const state=library()
  for(const ch of state.characters){
    const tags=new Map()
    for(const b of ch.bodies){
      const tag=baseSuffix(b.base)
      if(!tag)continue
      tags.set(b.id,tag)
      const stem=b.parent?'Body'+tag:'BaseBody_'+b.base.id
      b.source.downloadName=stem+'.'+b.source.ext
    }
    for(const j of ch.jobs){
      const body=j.result?.body,tag=tags.get(j.body)
      if(body&&tag)body.downloadName='Body'+tag+'.'+body.ext
    }
  }
  return state
}
function sendFile(req,res,file,type) {
  const stat=fs.statSync(file)
  res.writeHead(200,{'Content-Type':type,'Content-Length':stat.size})
  if(req.method==='HEAD')return res.end()
  const source=fs.createReadStream(file)
  source.on('error',()=>res.destroy())
  res.on('close',()=>source.destroy())
  source.pipe(res)
}

export async function serve() {
  directory()
  const agent=randomBytes(24).toString('hex')
  const token=randomBytes(24).toString('hex')
  const index=fs.readFileSync(path.join(web,'index.html'),'utf8').replace('SESSION_TOKEN',token)
  const blender=findBlender()
  let origin, busy=false, closing=false
  const server=http.createServer({requestTimeout:600000,headersTimeout:20000},async(req,res)=>{
    res.setHeader('Cache-Control','no-store')
    res.setHeader('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
    res.setHeader('Cross-Origin-Resource-Policy','same-origin')
    res.setHeader('Referrer-Policy','no-referrer')
    res.setHeader('X-Content-Type-Options','nosniff')
    res.setHeader('X-Frame-Options','DENY')
    try{
      expect(!closing && origin && req.headers.host===origin.slice(7),'起動した画面のURLを使ってください。',403)
      expect(!req.headers.origin||req.headers.origin===origin,'アクセス元を確認してください。',403)
      const route=req.url.split('?')[0]
      const isAgent=req.headers['x-atelier']===agent
      if(['HEAD','GET'].includes(req.method)&&publicFiles.has(route)){
        const [file,type]=publicFiles.get(route)
        if(route!=='/')return sendFile(req,res,file,type)
        res.writeHead(200,{'Content-Type':type})
        return res.end(req.method==='HEAD'?undefined:index)
      }
      expect(!['cross-site','same-site'].includes(req.headers['sec-fetch-site']),'同じ画面から開いてください。',403)
      if(['HEAD','GET'].includes(req.method)&&/^\/media\/f_[a-f0-9]{20}$/.test(route)){
        const item=fileIndex(downloadLibrary()).get(route.slice(7))
        expect(item,'ファイルが見つかりません。',404)
        if(!mime[item.ext]&&item.ext!=='bin'){
          res.setHeader('Content-Disposition',"attachment; filename*=UTF-8''"+encodeURIComponent(item.downloadName||item.name).replace(/['()*]/g,c=>'%'+c.charCodeAt(0).toString(16)))
        }
        return sendFile(req,res,regular(item.path),mime[item.ext]||'application/octet-stream')
      }
      expect(isAgent||req.headers['x-atelier']===token,'再読み込みすると接続を更新できます。',403)
      if(req.method==='GET'&&route==='/api/ping')return json(res,{ok:true,pid:process.pid})
      if(req.method==='GET'&&route==='/api/state'){
        const state=downloadLibrary()
        if(req.headers['x-revision']===String(state.rev)){res.writeHead(204);return res.end()}
        return json(res,{...state,phases,blender:!!blender,...catalog(state)})
      }
      expect(req.method==='POST','この操作は使えません。',405)
      if(route==='/api/upload'){
        let label
        try{label=decodeURIComponent(req.headers['x-filename']||'')}catch{throw new Problem('ファイル名を確認してください。')}
        return json(res,await upload(req,label,Number(req.headers['content-length'])))
      }
      if(route==='/api/portable'){
        expect(!busy,'処理が終わってからもう一度お試しください。',409)
        busy=true
        try{
          const spec=await payload(req)
          const html=await portable(spec)
          const ch=library().characters.find(c=>c.id===spec.character)
          const tag=baseSuffix(ch?.bodies.find(b=>b.id===(spec.body||ch.body))?.base)
          res.writeHead(200,{'Content-Type':'application/octet-stream',
            'Content-Disposition':'attachment; filename="Body-preview'+tag+'.html"','Content-Length':Buffer.byteLength(html)})
          return res.end(html)
        }finally{busy=false}
      }
      if(route==='/api/agent')expect(isAgent,'CodexかClaude Codeのセッションから実行してください。',403)
      expect(['/api/agent','/api/action'].includes(route),'画面を確認してください。',404)
      const input=await payload(req)
      if(route==='/api/agent'){
        expect(input.action==='stop','操作を確認してください。')
        expect(!busy,'Blenderの処理が終わってから停止してください。',409)
        json(res,{stopped:true})
        return close()
      }
      if(route==='/api/action'&&['scan','demo','shape'].includes(input.action)){
        expect(!busy,'別のボディを処理しています。少し待ってからもう一度お試しください。',409)
        busy=true
        try{ return json(res,await buildBody(input)) }finally{busy=false}
      }
      if(input.action==='addBase')return json(res,await addBase(input))
      if(input.action==='forgetBase')return json(res,await forgetBase(input.id))
      const prepared=await registration(input)
      return json(res,await transaction(state=>userAction(state,prepared)))
    }catch(error){
      if(res.headersSent)return res.destroy()
      if(error instanceof Problem)return json(res,{error:error.message},error.code)
      console.error(error)
      json(res,{error:'処理を完了できませんでした。保存場所とファイルを確認してください。'},500)
    }
  })
  function close(){
    if(closing)return
    closing=true
    server.close()
    if(fs.existsSync(runFile)&&read(runFile).key===agent)fs.unlinkSync(runFile)
  }
  for(let port=8798;port<=8898;port++){
    try{
      server.listen(port,'127.0.0.1')
      await once(server,'listening')
      origin='http://127.0.0.1:'+port
      break
    }catch(e){if(e.code!=='EADDRINUSE')throw e}
  }
  if(!origin)throw new Problem('空いているポートが見つかりません。')
  write(runFile,{origin,key:agent,pid:process.pid})
  process.once('SIGTERM',close)
  process.once('SIGINT',close)
  console.log('Outfit Atelier  '+origin+'/')
}
