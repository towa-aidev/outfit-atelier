// Loaded as part of the self-contained document built by portable.mjs.
const el=id=>document.getElementById(id)
const spec=JSON.parse(el('meta').textContent)
const {keys,overrides}=spec
const live=keys.filter(k=>k.live)
const form=el('shape')
const canvas=el('mesh')
const stateLabel=el('state')
el('show-license').onclick=()=>el('license').showModal()
el('close-license').onclick=()=>el('license').close()
let timer,controller,ready=false
function notice(line,error=false){
  clearTimeout(timer)
  const message=el('message')
  message.hidden=false;message.textContent=line
  message.className=error?'error':''
  timer=setTimeout(()=>message.hidden=true,error?8500:3800)
}
function update(){
  const values=controller.changes()
  const total=Object.keys(values).length
  el('pending').textContent=total?total+'項目を変更中':'変更なし'
  el('reset').disabled=!total
  if(ready)canvas.dispatchEvent(new CustomEvent('adjust',{detail:values}))
}
function stamp(target,glyph){
  target.insertAdjacentHTML('afterbegin',icon(glyph,16))
}

async function openView(){
  el('name').textContent=spec.name
  el('version').textContent=[baseLabel(spec.base),'制作室の履歴 v'+spec.no].filter(Boolean).join(' · ')
  document.title=[spec.name,baseLabel(spec.base),'体型の調整'].filter(Boolean).join(' · ')
  el('offline').download='Body-preview'+baseSuffix(spec.base)+'.html'
  el('offline').hidden=!['http:','https:'].includes(location.protocol)
  stamp(el('load'),'fold');stamp(el('save'),'download');stamp(el('reset'),'turn')
  stamp(document.querySelector('.legend'),'turn')
  form.innerHTML=sliderFields(keys)
  form.onsubmit=e=>e.preventDefault()
  controller=wireSliders(form,keys,update)
  controller.apply(overrides)
  el('settings').onchange=async e=>{
    const file=e.target.files[0]
    if(!file)return
    e.target.value=''
    try{
      const count=await controller.load(file)
      notice(count?count+'項目を読み込みました。':'名前と範囲が合う設定がありません。',!count)
    }catch(error){notice(error.message,true)}
  }
  el('load').onclick=()=>el('settings').click()
  el('save').onclick=()=>{
    if(!form.reportValidity())return
    downloadSettings(keys,controller.changes(),'Body-settings'+baseSuffix(spec.base)+'.txt')
    notice('現在の体型を設定ファイルに保存しました。')
  }
  el('reset').onclick=()=>controller.reset()
  if(live.length<keys.length){
    const text=document.createElement('p')
    text.className='sub';text.textContent='「保存時」の項目は設定を衣装制作室で読み込み、調整版を保存すると反映されます。'
    form.prepend(text)
  }
  if(!keys.length){
    form.innerHTML='<p class="sub">このボディに操作できるスライダーはありません。</p>'
    el('load').disabled=el('save').disabled=true
  }
  if(!window.DecompressionStream)throw Error('新しいバージョンのSafari、ChromeまたはEdgeで開いてください。')
  const encoded=el('shape-data').textContent
  el('shape-data').remove()
  const parts=[]
  // Use bounded slices to avoid temporary arrays the size of a high-density model.
  for(let start=0;start<encoded.length;start+=262144){
    const chunk=atob(encoded.slice(start,start+262144))
    const bytes=new Uint8Array(chunk.length)
    for(let i=0;i<chunk.length;i++)bytes[i]=chunk.charCodeAt(i)
    parts.push(bytes)
  }
  const stream=new Blob(parts).stream().pipeThrough(new DecompressionStream('gzip'))
  const raw=await new Response(stream).arrayBuffer()
  await mount(canvas,raw,new AbortController().signal)
  ready=true
  el('loading').hidden=true
  stateLabel.textContent=keys.length?(live.length===keys.length?'リアルタイム':live.length+'項目を即時反映'):'3D表示'
  update()
}
openView().catch(error=>{
  el('loading').textContent=error.message||'3Dデータを読み込めませんでした。'
  stateLabel.classList.add('lost')
  stateLabel.textContent='3D表示を確認'
  console.error(error)
})
