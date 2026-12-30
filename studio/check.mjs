// Prepare four views plus the intersection report, without marking a job accepted.
import path from 'node:path'
import fs from 'node:fs'
import {parseArgs} from 'node:util'
import {root, folder, makeId, validateFile, local, read, write, expect, regular} from './files.mjs'
import {findJob, library, checkRelief, checkTopology, checkLayers, needs, bodyDrawings} from './library.mjs'
import {findBlender, runBlender} from './blender.mjs'

export async function check([request,...args]){
  const str={type:'string'}
  const {values:o}=parseArgs({args,options:{
    'garment-group':str,'body-group':{type:'string',multiple:true},gpu:str,size:str,samples:str,draft:{type:'boolean'},sheet:str,'no-sheet':str
  }})
  const running=()=>{
    const [,job]=findJob(library(),request)
    expect(job.status==='working','制作中の依頼を指定してください。中止時はここで作業を止めます。',409)
    return job
  }
  const job=running()
  const size=Number(o.size??1024),samples=Number(o.samples??8)
  expect(Number.isInteger(size)&&size>=128&&size<=4096&&Number.isInteger(samples)&&samples>=1&&samples<=256,
    '画像の一辺は128～4096、サンプル数は1～256で指定してください。')
  expect(!o.gpu||['CUDA','OPTIX','HIP','METAL','ONEAPI'].includes(o.gpu),'GPU設定を確認してください。')
  const bodyOnly=job.kind==='body'
  const result=folder('requests',job.id,'result')
  const source=path.join(result,bodyOnly?'body.blend':'wear.blend')
  const outfit=path.join(result,'outfit.blend')
  validateFile(source)
  if(!bodyOnly)validateFile(outfit)
  const names=['front.png','left.png','back.png','right.png']
  if(!bodyOnly)names.push('fit.json','relief.json','topology.json','layers.json')
  const pictured=needs(job).includes('compare.json')
  const usual=path.join(folder('requests',job.id,'work'),'sheet.json')
  const why=o['no-sheet']?.trim()
  expect(!(o.sheet&&why),'--sheet と --no-sheet はどちらか一つを指定してください。')
  const drawings=bodyDrawings(job)
  expect(!o.sheet||!drawings.length,'下絵の依頼では保存した位置を自動で使います。--sheet は不要です。')
  const plan=why||bodyOnly?null:o.sheet?path.resolve(o.sheet):fs.existsSync(usual)?usual:null
  if(plan)expect(fs.existsSync(plan)&&fs.statSync(plan).isFile(),'設定画の並べ方のファイルを確認してください。')
  if(pictured&&!o.draft)expect(plan||drawings.length||why,'設定画のある依頼です。部品ごとの並べ方を '+local(usual)+
    ' に書いてからもう一度実行してください。書き方は skills/outfit-atelier/references/run.md の「設定画と並べる」にあります。並べられない資料なら --no-sheet "理由" を付けてください。')
  if(plan||pictured)names.push('compare.json')
  if(!o.draft)expect(!names.some(n=>fs.existsSync(path.join(result,n))),
    '検査結果があります。上書きはしません。--draft で別の作業フォルダーに出力できます。')
  const work=folder('requests',job.id,'work',makeId('check'))
  const program=findBlender()
  const tool=async(name,params)=>{
    running()
    const py=path.join(root,'skills','outfit-atelier','scripts',name+'.py')
    await runBlender(program,py,params,work,1800000)
  }
  const select=[source,'--visible-avatar']
  for(const group of o['body-group']||[])select.push('--body-group',group)
  let count=null,triangles=null,visual=[],relief=null,faces=null,layers=null
  if(!bodyOnly){
    // Quick, so both come before the slow views. The standalone file is what gets handed over.
    const stops=[]
    const quick=async(command,verdict)=>{
      const report=path.join(work,command+'.json')
      await tool('outfit',[command,outfit,'--report',report])
      try{return verdict(read(regular(report)))}
      catch(error){stops.push(error);return error.message}
    }
    relief=await quick('relief',checkRelief)
    faces=await quick('topology',checkTopology)
    if(stops.length&&!o.draft){
      stops[0].message=stops.map(e=>e.message).join('\n')
      throw stops[0]
    }
    select.push('--garment-group',o['garment-group']||'Outfit')
    const report=path.join(work,'fit.json')
    await tool('outfit',['fit',...select,'--report',report])
    const fit=read(regular(report))
    count=fit.triangle_pairs
    triangles=fit.garment_triangles
    visual=Object.keys(fit.visual_only||{})
    const overlap=path.join(work,'layers.json')
    await tool('outfit',['layers',outfit,'--report',overlap])
    layers=checkLayers(read(regular(overlap)))
    await tool('outfit',['inspect',outfit,'--report',path.join(work,'standalone.json')])
  }
  const views=path.join(work,'views')
  await tool('lookbook',[...select,'--out-dir',views,'--size',String(size),String(size),
    '--samples',String(samples),...(o.gpu?['--gpu',o.gpu]:[])])
  const sheets=[]
  if(plan||(drawings.length&&!why)){
    const dir=path.join(work,'sheet')
    let options=['--plan',plan]
    if(drawings.length){
      const spec=path.join(work,'drawings.json')
      write(spec,drawings.map(d=>({...d,path:path.relative(work,regular(d.path))})))
      options=['--drawings',spec,'--height',String(Math.min(size,1024))]
    }
    await tool('compare',[...select,...options,'--out-dir',dir,'--samples',String(samples),...(o.gpu?['--gpu',o.gpu]:[])])
    const made=read(regular(path.join(dir,'compare.json')))
    for(const [i,part] of made.parts.entries()){
      const picture=`compare-${String(i+1).padStart(2,'0')}.png`
      fs.renameSync(path.join(dir,part.picture),path.join(work,picture))
      sheets.push({name:part.name,picture})
    }
  }
  if(names.includes('compare.json'))write(path.join(work,'compare.json'),{parts:sheets,reason:why||''})
  names.push(...sheets.map(x=>x.picture))
  const files=names.map((label,i)=>label.startsWith('compare-')||label.endsWith('.json')?path.join(work,label):path.join(views,'0'+(i+1)+'-'+label))
  for(const file of files)validateFile(file)
  running()
  if(!o.draft){
    for(const [i,file] of files.entries())fs.copyFileSync(file,path.join(result,names[i]),fs.constants.COPYFILE_EXCL)
  }
  return {request,work:local(work),review:files.map(local),staged:!o.draft,trianglePairs:count,garmentTriangles:triangles,visualOnly:visual,
    ...(layers?{layers}:{}),...(sheets.length?{sheet:sheets.map(x=>x.name)}:{}),
    ...(bodyOnly?{}:{relief,topology:faces}),
    todo:(sheets.length&&bodyOnly?'下絵に重ねた輪郭で、姿勢と体型の差を分けて確認してください。':sheets.length?'設定画と並べた画像を部品ごとに見て、輪郭・段数・厚み・向きの違いを直してから進めてください。':'')+
      (layers?.look?'服どうしの重なりは、縫い目や結び目なら記録し、ほかは直してください。':'')+'四方向の画像と検査対象を確認し、確認できたことと残る制約を finish で伝えてください。'}
}
