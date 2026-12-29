// Each slot holds one replaceable master. Characters always work on independent copies.
import fs from 'node:fs'
import path from 'node:path'
import {createHash} from 'node:crypto'
import {fileURLToPath} from 'node:url'
import {root, models, text, expect, upload, Problem, validateContents, read, write, imported, regular, makeId} from './files.mjs'
import {library,transaction} from './library.mjs'
import {baseLabel} from './web/sliders.mjs'

const folder=path.join(root,'bodies')
const slots=['female','male'] // selection order, never inferred from the mesh or filename
const changed='選んだ素体が変更されました。画面を再読み込みして、選び直してください。'

function directory(dir,label){
  const stat=fs.lstatSync(dir,{throwIfNoEntry:false})
  if(!stat)return false
  expect(stat.isDirectory()&&!stat.isSymbolicLink(),label+' には通常のフォルダーを使ってください。')
  return true
}

// Labels belong to a specific file's contents. Replacing the model in place must
// not carry the old label forward or require a new filename.
const digests=new Map()
function digest(file,stat){
  const key=JSON.stringify([stat.dev,stat.ino,stat.size,stat.mtimeMs,stat.ctimeMs])
  const prior=digests.get(file)
  if(prior?.key===key)return prior.hash
  const h=createHash('sha256'),chunk=Buffer.allocUnsafe(1024*1024)
  const fd=fs.openSync(file,fs.constants.O_RDONLY|(fs.constants.O_NOFOLLOW||0))
  try{
    for(let n;(n=fs.readSync(fd,chunk,0,chunk.length,null));)h.update(chunk.subarray(0,n))
  }finally{fs.closeSync(fd)}
  const hash=h.digest('hex')
  digests.set(file,{key,hash})
  return hash
}

const validVersion=v=>typeof v==='string' && /^V\d+(?:\.\d+)*$/.test(v) && v.length<=24
function metadata(dir){
  const file=path.join(dir,'metadata.json')
  const stat=fs.lstatSync(file,{throwIfNoEntry:false})
  if(!stat)return null
  expect(stat.isFile()&&!stat.isSymbolicLink()&&stat.nlink===1&&stat.size<=2048,'素体の metadata.json を確認してください。')
  let info
  try{info=read(file)}catch{throw new Problem('素体の metadata.json を読み取れません。')}
  expect(validVersion(info?.version)&&/^[a-f0-9]{64}$/.test(info.sha256)&&Object.keys(info).length===2,
    '素体の metadata.json の版とハッシュを確認してください。')
  return info
}

function master(dir,id){
  let files=fs.readdirSync(dir).filter(name=>!name.startsWith('.')&&models.includes(path.extname(name).slice(1).toLowerCase()))
  if(!files.length)return null
  // Unpacking onto a previous edition can leave the old kit's named master.
  // Prefer only the exact stable name, and never discard unrelated duplicates.
  if(id!=='default'&&files.length>1){
    const stable=files.find(n=>path.parse(n).name==='BaseBody_'+id)
    const old=new RegExp('^BaseBody_'+id+'_v\\d+(?:\\.\\d+)*$','i')
    if(stable)files=files.filter(n=>!old.test(path.parse(n).name))
  }
  const location=id==='default'?'bodies':'bodies/'+id
  expect(files.length===1,location+' に複数のモデルがあります。各フォルダーのモデルは1ファイルにしてください。')
  const name=files[0]
  expect(name.length<=240 && name===name.trim() && !/[\\/\x00-\x1f]/.test(name),'同梱ボディのファイル名を確認してください。')
  const file=path.join(dir,name)
  const stat=fs.lstatSync(file)
  expect(stat.isFile() && stat.nlink===1 && !stat.isSymbolicLink(),'同梱ボディにはリンクを使えません。')
  expect(stat.size>0 && stat.size<=1024**3,'同梱ボディには空でない1 GiB以下のファイルを使ってください。')
  // Include the slot so identically named assets can never substitute for each other.
  const meta=id==='default'?null:metadata(dir)
  const version=meta&&meta.sha256===digest(file,stat)?meta.version:null
  const stamp=createHash('sha256').update(JSON.stringify([id,name,version,stat.dev,stat.ino,stat.size,stat.mtimeMs,stat.ctimeMs])).digest('hex')
  const label=baseLabel({id})||'同梱ボディ'
  return {file,stat,info:{id,version,label,name,size:stat.size,stamp}}
}

function masters(){
  if(!directory(folder,'bodies'))return []
  const flat=master(folder,'default')
  const items=[]
  for(const id of slots){
    const dir=path.join(folder,id)
    if(!directory(dir,'bodies/'+id))continue
    const item=master(dir,id)
    if(item)items.push(item)
  }
  expect(!flat||!items.length,'bodies 直下と種類別フォルダーに複数のモデルがあります。種類別にまとめてください。')
  return flat?[flat]:items
}

export function setBaseVersion(id,version){
  expect(slots.includes(id)&&validVersion(version),'例　node atelier.mjs set-base-version female V2')
  const item=masters().find(m=>m.info.id===id)
  expect(item,'指定した種類の同梱ボディがありません。')
  validateContents(item.file)
  const file=path.join(path.dirname(item.file),'metadata.json')
  write(file,{version,sha256:digest(item.file,item.stat)})
  return {id,version,name:item.info.name}
}

// Keep bundledBody for older clients. Only the metadata and selection token leave the server.
export function bundleState(){
  try{
    const bundledBodies=masters().map(item=>{
      validateContents(item.file)
      return item.info
    })
    return {bundledBody:bundledBodies[0]??null,bundledBodies}
  }catch(error){
    const message=error instanceof Problem?error.message:'同梱ボディを読み取れません。bodies のファイルを確認してください。'
    return {bundledBody:{error:message},bundledBodies:[]}
  }
}

// For local scripts written for the previous single-body kit.
export function bundledBody(){return bundleState().bundledBody}

// Personal bases are private imports. Neither the bundle builder nor the
// public metadata sees an import path. Each character receives its own copy.
const comparable=label=>label.normalize('NFKC').toLowerCase()
const reserved=['female','male','default','同梱ボディ',...slots.map(id=>baseLabel({id}))]
const baseStamp=({id,label,sha256})=>createHash('sha256').update(JSON.stringify([id,label,sha256])).digest('hex')
function personalMaster(entry){
  const {id,label}=entry
  const source=imported(entry.upload,models)
  const file=regular(source.path),stat=fs.statSync(file)
  expect(stat.size===source.size&&digest(file,stat)===entry.sha256,'保存した素体の内容が変わっています。')
  const stamp=baseStamp(entry)
  return {file,stat,info:{id,label,version:null,name:source.name,size:stat.size,stamp}}
}
export async function addBase({name,file}){
  const label=text(name,48,true)
  const key=comparable(label)
  expect(!/[\x00-\x1f\x7f]/.test(label)&&!reserved.includes(key)&&!/^base_[a-f0-9]{20}$/.test(key),
    '別の表示名を入力してください。')
  const source=imported(file,models),model=regular(source.path)
  validateContents(model)
  const entry={id:makeId('base'),label,upload:file,sha256:digest(model,fs.statSync(model))}
  return transaction(state=>{
    const list=state.savedBases ??= []
    expect(!list.some(b=>comparable(b.label)===key),'同じ名前の素体があります。別の表示名を入力してください。',409)
    list.push(entry)
    return {id:entry.id,label}
  })
}
export async function forgetBase(id){
  return transaction(state=>{
    const i=state.savedBases?.findIndex(b=>b.id===id)
    expect(i>=0,'一覧に追加した素体を選んでください。',404)
    state.savedBases.splice(i,1)
    return {id}
  })
}
export function catalog(state=library()){
  const savedBases=(state.savedBases||[]).map(entry=>{
    try{return personalMaster(entry).info}
    catch{return {id:entry.id,label:entry.label,error:'保存したモデルを読み込めません。追加し直してください。'}}
  })
  return {...bundleState(),savedBases}
}

export async function registration(input){
  if(input.action!=='register'||input.bundled===undefined)return input
  expect(!input.file,'使う素体は1つだけ選んでください。')
  text(input.name,64,true)
  text(input.memo,1600)
  const selected=()=>{
    const entry=library().savedBases?.find(item=>baseStamp(item)===input.bundled)
    if(!entry)return masters().find(item=>item.info.stamp===input.bundled)
    try{return personalMaster(entry)}catch{return null}
  }
  const item=selected()
  expect(item,changed,409)
  const {file,stat,info}=item
  const fd=await fs.promises.open(file,fs.constants.O_RDONLY|(fs.constants.O_NOFOLLOW||0))
  try{
    const opened=await fd.stat()
    expect(opened.dev===stat.dev && opened.ino===stat.ino && opened.isFile() && opened.nlink===1,changed,409)
    const copy=await upload(fd.createReadStream({autoClose:false}),info.name,info.size)
    expect(selected(),changed,409)
    const {id,version,label}=info
    return {...input,file:copy.id,bundled:true,base:{id,version,label}}
  }finally{await fd.close()}
}

// The release builder performs the same preflight, without starting the studio.
if(process.argv[1] && path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const state=bundleState()
  console.log(JSON.stringify(process.argv.includes('--all')?state:state.bundledBody))
}
