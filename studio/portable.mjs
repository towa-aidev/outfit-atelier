// A self-contained, offline HTML view. It carries geometry and control data, never the source Blend or job history.
import fs from 'node:fs'
import path from 'node:path'
import {promisify} from 'node:util'
import {gzip} from 'node:zlib'
import {createHash} from 'node:crypto'
import {root,expect,regular} from './files.mjs'
import {library,byId,bodyFor} from './library.mjs'

const compress=promisify(gzip)
const readAsset=file=>fs.readFileSync(path.join(root,'studio','web',file),'utf8').replaceAll('\r\n','\n')
const dataUri='data:image/svg+xml;base64,'+Buffer.from(readAsset('mark.svg')).toString('base64')

function include(file,names){
  // Only package the project's own checked-in modules. Model inputs remain inert JSON and binary data.
  const code=readAsset(file).replace(/^import \{[^\n]+\} from '\.\/[^']+'\n/gm,'').replace(/^export /gm,'')
  expect(!/^import |^export |<\/script/i.test(code),'プレビューの構成を確認してください。')
  return `const {${names}}=(()=>{\n${code}\nreturn {${names}}\n})();\n`
}
function script(){
  return "'use strict';\n"+include('icons.js','icon')+include('morphs.mjs','decodeGeometry')+
    include('references.mjs','mountReferences')+include('viewer.js','mount')+
    include('sliders.mjs','sliderFields,wireSliders,downloadSettings,baseLabel,baseSuffix')+
    readAsset('preview.js')
}
export async function portable({character,body,changes={}}){
  const ch=byId(library().characters,character)
  const version=bodyFor(ch,body), scan=version.scan
  expect(scan?.mesh,'先にボディを読み込んでください。')
  expect(scan.mesh.ext==='bin'&&scan.mesh.size<=160*1024**2,'単体プレビューの容量を超えています。')
  expect(changes&&typeof changes==='object'&&!Array.isArray(changes),'調整値を確認してください。')
  const overrides={}
  for(const [id,value] of Object.entries(changes)){
    const k=byId(scan.keys,id)
    expect(k.live,'保存時に反映する項目を含んでいます。先に調整版を保存してから書き出してください。')
    expect(Number.isFinite(value)&&value>=k.min&&value<=k.max,'調整値の範囲を確認してください。')
    overrides[id]=value
  }
  const keys=scan.keys.map(({id,part,name,value,min,max,live,linked})=>({id,part,name,value,min,max,live,linked}))
  const meta=JSON.stringify({name:ch.name,no:version.no,base:version.base,keys,overrides}).replaceAll('<','\\u003c')
  const file=regular(scan.mesh.path)
  const binary=await fs.promises.readFile(file)
  const packed=await compress(binary,{level:5})
  const css=readAsset('style.css')+'\n'+readAsset('preview.css')
  const code=script()
  const hash=createHash('sha256').update(code).digest('base64')
  // The viewer travels separately from the ZIP. Keep the complete notice with its code.
  const license=fs.readFileSync(path.join(root,'LICENSE'),'utf8').replace(/^\uFEFF/,'').replaceAll('\r\n','\n')
  expect(license.trim(),'プレビューのライセンスが空です。')
  const parts={ICON:dataUri,HASH:hash,CSS:css,META:meta,PAYLOAD:packed.toString('base64'),CODE:code,
    LICENSE:license.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')}
  return readAsset('preview.html').replace(/@@([A-Z]+)@@/g,(_,key)=>parts[key])
}
