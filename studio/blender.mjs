import path from 'node:path'
import fs from 'node:fs'
import {spawn} from 'node:child_process'
import {Problem, expect, root, folder, asset, write, read, regular, makeId, timestamp} from './files.mjs'
import {library, bodyFor, byId, transaction, addCharacter, addBody, addLook, checkDrawingRevision, queue} from './library.mjs'

export function findBlender() {
  const win = process.platform === 'win32'
  const exe = win ? 'blender.exe' : 'blender'
  const bin = process.env.BLENDER
  const candidates = []
  if(bin && path.isAbsolute(bin)) candidates.push(bin)
  if(win){
    const base = path.join(process.env.ProgramFiles||'C:\\Program Files','Blender Foundation')
    if(fs.existsSync(base)){
      const dirs=fs.readdirSync(base).filter(n=>/^Blender \d/.test(n)).sort((a,b)=>b.localeCompare(a,'en',{numeric:true}))
      candidates.push(...dirs.map(d=>path.join(base,d,exe)))
    }
  }else if(process.platform==='darwin'){
    candidates.push('/Applications/Blender.app/Contents/MacOS/Blender')
  }
  for(const dir of (process.env.PATH||'').split(path.delimiter)){
    if(path.isAbsolute(dir)) candidates.push(path.join(dir,exe))
  }
  return candidates.find(p=>fs.existsSync(p)&&fs.statSync(p).isFile())
}
export function runBlender(blender, script, args, directory, timeout=240000){
  expect(blender,'Blenderが見つかりません。BLENDER に実行ファイルを指定して起動し直してください。')
  return new Promise((resolve,reject)=>{
    const proc=spawn(blender,['--background','--factory-startup','--disable-autoexec','-noaudio',
      '--python-exit-code','1','--python',script,'--',...args],{
      stdio:['ignore','pipe','pipe'],cwd:directory,windowsHide:true,timeout
    })
    let last=''
    for (const readable of [proc.stdout,proc.stderr]){
      readable.setEncoding('utf8')
      readable.on('data',data=>last=(last+data).slice(-24000))
    }
    proc.on('error',()=>reject(new Problem('Blenderを起動できません。実行ファイルと権限を確認してください。')))
    proc.on('close',(code,signal)=>{
      if(code===0) return resolve()
      try { fs.writeFileSync(path.join(directory,'blender.log'),last,{flag:'wx'}) }catch{}
      const message=signal?'処理が時間内に終わりませんでした。':
        last.includes('Some external images')?'外部画像が不足しています。画像を内蔵した素体を登録してください。':
        last.includes('No visible')?'表示中のメッシュがありません。':
        last.includes('exceeds the')?'このモデルは簡易表示の上限を超えています。CodexかClaude Codeで個別に調整できます。':
        last.includes('Localize linked')?'リンクされたデータがあります。CodexかClaude Codeで個別に調整してください。':
        'モデルを開けませんでした。ファイルとBlenderのバージョンを確認してください。'
      reject(new Problem(message+' 作業記録は '+path.basename(directory)+'/blender.log にあります。'))
    })
  })
}
export async function buildBody(p) {
  const initial=library()
  const mode=p.action
  expect(['demo','scan','shape'].includes(mode),'ボディ操作を確認してください。')
  const ch=mode==='demo'?null:byId(initial.characters,p.character)
  const body=ch?bodyFor(ch,p.body):null
  const name=makeId('preview')
  const dir=folder('bodies',name)
  const spec={mode,source:body?regular(body.source.path):undefined}
  if(mode==='shape'){
    if(p.drawingRevision!==undefined)checkDrawingRevision(body,p.drawingRevision)
    expect(body.scan && p.changes && typeof p.changes==='object','ボディを読み込んでください。')
    spec.changes=Object.entries(p.changes).map(([id,value])=>{
      const key=byId(body.scan.keys,id)
      expect(Number.isFinite(value)&&value>=key.min&&value<=key.max,'スライダーの値が範囲外です。')
      return {id,part:key.part,name:key.name,value}
    })
    expect(spec.changes.length,'調整する項目を変更してください。')
  }
  const config=path.join(dir,'operation.json')
  write(config,spec)
  await runBlender(findBlender(),path.join(root,'studio','body.py'),[config],dir)
  const info=read(regular(path.join(dir,'scan.json')))
  info.mesh=asset(path.join(dir,'view.bin'))
  return transaction(state=>saveVersion(state,mode,ch,body,info,dir,p,spec))
}

function saveVersion(state,mode,ch,body,info,dir,p,spec) {
  let current,selected
  if(mode==='demo'){
    const src=asset(path.join(dir,'body.blend'),'Mannequin.blend')
    current=addCharacter(state,'マネキン','同梱の練習用モデルです。肩幅や腰回りを変え、保存した体型に衣装を合わせてみましょう。',src,info,true)
    selected=bodyFor(current)
    addLook(current,'青緑のプリーツドレス',{id:makeId('v'),no:1,created:timestamp(),body:current.body,
      label:'サンプル',note:'金の縁取りと18本のプリーツ。トップス、スカート、ベルトを別々に編集できます。',
      wear:asset(path.join(dir,'wear.blend'),'Demo-Dress.blend'),shots:[],demo:true})
  } else {
    current=byId(state.characters,ch.id)
    const original=bodyFor(current,body.id)
    if(mode==='scan'){ original.scan=info; selected=original }
    else{
      if(p.drawingRevision!==undefined)checkDrawingRevision(original,p.drawingRevision)
      selected=addBody(current,original,asset(path.join(dir,'body.blend')),info,p.label,spec.changes)
    }
  }
  const result={character:current.id,body:selected.id}
  if(mode==='shape'&&p.matchDrawings===true){
    // One commit for the edited starting body and the request made from it.
    result.job=queue(current,{kind:'body',body:selected.id,note:p.note,matchDrawings:true}).id
  }
  return result
}
