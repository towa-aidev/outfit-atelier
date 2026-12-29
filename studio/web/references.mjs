// Shared underlay editor. Only the local studio supplies a drawing store.
import {icon} from './icons.js'

const directions=[['0','正面',0],['-90','側面',1]]

// Positions are in the same world coordinates as the base mesh. A changed waist, a
// different bounding box after saving, or a new viewport must not stretch the drawing.
export function referenceRect(pose,aspect,centerX,{fit,w,h,centerZ,pan}){
  const height=pose.height*pose.scale/100
  return {
    left:(1+pan[0])*w/2+(pose.x-centerX)*fit,
    top:(1-pan[1])*h/2+(centerZ-pose.z)*fit,
    width:height*aspect*fit,
    height:height*fit
  }
}

function controls(){
  return `<div class="ref-bar">
    <strong>${icon('gallery',16)}下絵</strong>
    ${directions.map(([angle,name])=>`<button type="button" class="ref-slot" data-ref="${angle}" aria-label="${name}画像を選ぶ">
      ${icon('plus',15)}<img alt="" draggable="false" hidden>${name}画像</button>`).join('')}
    <input type="file" accept=".png,.jpg,.jpeg,.webp" hidden>
    <span class="ref-hint"></span>
    <button type="button" class="ref-toggle" hidden></button>
    <button type="button" class="ref-edit" aria-expanded="false" aria-controls="ref-tools" hidden></button>
  </div>
  <div id="ref-tools" hidden>
    <div class="ref-levels">
      <div><label for="ref-opacity">不透明度</label><input id="ref-opacity" type="range" min="0" max="100" data-setting="opacity">
        <input aria-label="下絵の不透明度（%）" type="number" min="0" max="100" inputmode="numeric">%</div>
      <div><label for="ref-scale">大きさ</label><input id="ref-scale" type="range" min="10" max="400" step="0.1" data-setting="scale">
        <input aria-label="下絵の大きさ（%）" type="number" min="10" max="400" step="0.1" inputmode="decimal">%</div>
    </div>
    <div class="ref-actions">
      <button type="button" data-flip aria-pressed="false">左右反転</button>
      <button type="button" data-align title="位置・大きさ・左右の向きを元に戻す">配置を戻す</button>
      <button type="button" data-replace>差し替え</button>
      <button type="button" data-remove>外す</button>
    </div>
    <div class="ref-tip"><span></span><span></span></div>
  </div>
  <div class="ref-error" role="alert" hidden></div>`
}

async function checkFile(file){
  if(!file.size||file.size>32*1024**2)throw Error('空でない32 MB以下の画像を選んでください。')
  const head=new Uint8Array(await file.slice(0,12).arrayBuffer())
  const prefix=String.fromCharCode(...head)
  if(!prefix.startsWith('\x89PNG\r\n\x1a\n')&&!prefix.startsWith('\xff\xd8\xff')&&
    !(prefix.startsWith('RIFF')&&prefix.slice(8)==='WEBP')){
    throw Error('PNG・JPEG・WebPの画像を選んでください。')
  }
}

export function mountReferences({panel,canvas,signal,center,height,selectCamera,schedule,drawings}){
  panel.innerHTML=controls()
  panel.setAttribute('role','group')
  panel.setAttribute('aria-label','下絵')
  panel.hidden=false
  const get=s=>panel.querySelector(s)
  const input=get('[type=file]'),hint=get('.ref-hint'),error=get('.ref-error')
  const edit=get('.ref-edit'),toggle=get('.ref-toggle'),tools=get('#ref-tools')
  const ranges=[...panel.querySelectorAll('[data-setting]')]
  const settings=[toggle,edit,...tools.querySelectorAll('button,input')]
  const layer=document.createElement('div')
  layer.className='reference-layer'
  layer.setAttribute('aria-hidden','true')
  canvas.after(layer)
  const label=canvas.getAttribute('aria-label')
  const moveTip=matchMedia('(pointer: coarse)').matches?'1本指で下絵を移動 · 2本指で全体を拡大・移動':'下絵をドラッグで移動 · 矢印キーで微調整'
  if(!drawings)get('.ref-tip span:last-child').textContent='この画面でのみ使用'
  const slots=directions.map(([angle,name,axis])=>({
    angle,name,axis,button:get(`[data-ref="${angle}"]`),key:axis?'side':'front',ticket:0
  }))
  let active,picking,projection,moved,editing=false,interacted=false
  const placement=slot=>({x:center[slot.axis],z:center[2],height,scale:100,flipped:false})
  function warn(message){
    error.hidden=!message
    error.textContent=message
  }
  function save({key,file,pose}){
    drawings?.save(key,file,pose)
  }
  function updateLevel(range,typing=false){
    const value=active.pose[range.dataset.setting]
    range.value=value
    if(!typing)range.nextElementSibling.value=value
    range.setAttribute('aria-valuetext',value+'%')
  }
  function refresh(){
    const hasImage=!!active?.image
    editing=hasImage&&editing
    layer.hidden=!hasImage||!active.pose.visible
    if(layer.hidden)layer.replaceChildren()
    else if(layer.firstChild!==active.image)layer.replaceChildren(active.image)
    for(const slot of slots){
      const {button,image,name}=slot
      button.setAttribute('aria-pressed',String(!!image&&slot===active))
      button.setAttribute('aria-label',name+'画像を'+(image?'調整':'選ぶ'))
      button.title=image?slot.file.name:'選択またはここにドロップ（PNG・JPEG・WebP）'
      button.querySelector('svg').style.display=image?'none':''
      const thumb=button.querySelector('img')
      thumb.hidden=!image
      if(!image)thumb.removeAttribute('src')
      else if(thumb.src!==image.src)thumb.src=image.src
    }
    hint.hidden=hasImage
    hint.textContent=slots.some(s=>s.image)?'正面・側面で表示':'PNG・JPEG・WebP'
    toggle.hidden=edit.hidden=!hasImage
    tools.hidden=!editing
    for(const setting of settings)setting.disabled=!!active?.reading
    edit.setAttribute('aria-expanded',String(editing))
    canvas.classList.toggle('moving-reference',editing&&!layer.hidden)
    canvas.setAttribute('aria-label',editing&&!layer.hidden?'下絵をドラッグ、または矢印キーで移動。Shiftとドラッグで全体を移動':label)
    if(hasImage){
      toggle.textContent=active.pose.visible?'隠す':'表示'
      toggle.setAttribute('aria-label',active.name+'の下絵を'+toggle.textContent)
      edit.textContent=editing?'位置合わせ完了':'位置合わせ'
      get('[data-flip]').setAttribute('aria-pressed',String(active.pose.flipped))
      for(const range of ranges)updateLevel(range)
      get('.ref-tip span').textContent=layer.hidden?'「表示」で下絵を重ねます':moveTip
      get('[data-remove]').setAttribute('aria-label',active.name+'の下絵を外す')
    }
    schedule()
  }
  function show(slot){
    active=slot
    editing=true
    if(!slot.pose.visible){slot.pose.visible=true;save(slot)}
    selectCamera(slot.angle)
    refresh()
    canvas.focus({preventScroll:true})
    panel.scrollIntoView({block:'nearest'})
  }
  function release(slot){
    if(slot.image?.src.startsWith('blob:'))URL.revokeObjectURL(slot.image.src)
    slot.file=slot.image=slot.pose=null
  }
  async function install(slot,file,storedPose,copy=false){
    const ticket=++slot.ticket
    let url
    const local=file instanceof Blob
    if(local){
      slot.reading=true
      drawings?.reading(1)
      refresh()
    }
    try{
      if(local)await checkFile(file)
      const image=new Image()
      image.draggable=false
      image.alt=''
      if(local)url=URL.createObjectURL(file)
      image.src=url||drawings.url(file)
      await image.decode()
      if(signal.aborted||ticket!==slot.ticket)return
      release(slot)
      slot.file=file
      slot.image=image
      url=null
      slot.pose=storedPose?{...storedPose}:{...placement(slot),opacity:45,visible:true}
      if(!storedPose||copy)save(slot)
      if(!storedPose)show(slot)
      else refresh()
    }catch(e){
      if(!signal.aborted&&ticket===slot.ticket){
        if(!local)drawings.unavailable(slot.key)
        warn(slot.name+'　'+(e.name==='Error'?e.message:'画像が読み込めません。別の画像を選んでください。'))
      }
    }finally{
      if(url)URL.revokeObjectURL(url)
      if(local){
        drawings?.reading(-1)
        if(!signal.aborted&&slot.ticket===ticket){
          slot.reading=false
          refresh()
        }
      }
    }
  }
  function pick(slot){
    interacted=true
    picking=slot
    input.click()
  }
  input.onchange=()=>{
    const file=input.files[0]
    input.value=''
    if(file){warn('');install(picking,file)}
  }
  for(const slot of slots){
    const button=slot.button
    button.onclick=()=>slot.image?show(slot):pick(slot)
    button.ondragover=e=>{
      e.preventDefault()
      button.classList.add('over')
    }
    button.ondragleave=()=>button.classList.remove('over')
    button.ondrop=e=>{
      e.preventDefault()
      button.classList.remove('over')
      const files=e.dataTransfer.files
      if(files.length!==1){warn('下絵は1枚ずつ選んでください。');return}
      interacted=true
      warn('')
      install(slot,files[0])
    }
  }
  toggle.onclick=()=>{
    active.pose.visible=!active.pose.visible
    save(active)
    refresh()
  }
  edit.onclick=()=>{
    if(!editing)show(active)
    else{editing=false;refresh()}
  }
  get('[data-replace]').onclick=()=>pick(active)
  get('[data-remove]').onclick=()=>{
    active.ticket++
    release(active)
    save(active)
    warn('')
    refresh()
    active.button.focus()
  }
  get('[data-flip]').onclick=()=>{
    active.pose.flipped=!active.pose.flipped
    save(active)
    refresh()
  }
  get('[data-align]').onclick=()=>{
    Object.assign(active.pose,placement(active))
    save(active)
    refresh()
  }
  for(const range of ranges){
    const number=range.nextElementSibling
    for(const field of [range,number]){
      field.oninput=()=>{
        if(field.value===''||!field.validity.valid)return
        active.pose[range.dataset.setting]=+field.value
        updateLevel(range,field===number)
        schedule()
      }
      field.onchange=()=>{updateLevel(range);save(active)}
    }
    number.onkeydown=e=>{if(e.key==='Enter')number.blur()}
  }

  async function restore(items,copy=false){
    await Promise.all(slots.map(slot=>{
      const item=items[slot.key]
      if(item&&!slot.ticket)return install(slot,item.file,item.pose,copy)
    }))
    if(signal.aborted)return
    const first=slots.find(slot=>slot.image&&slot.pose.visible)
    if(!interacted&&first)selectCamera(first.angle)
    refresh()
  }
  if(drawings){
    drawings.bind(panel,items=>restore(items,true),signal)
    restore(drawings.initial)
  }
  signal.addEventListener('abort',()=>{
    for(const slot of slots){slot.ticket++;release(slot)}
  },{once:true})
  refresh()
  return {
    setView(angle){
      interacted=true
      active=slots.find(s=>s.angle===angle)
      refresh()
    },
    draw(camera){
      projection=camera
      if(layer.hidden)return
      const {pose,image,axis}=active
      const rect=referenceRect(pose,image.naturalWidth/image.naturalHeight,center[axis],camera)
      for(const [key,n] of Object.entries(rect))image.style[key]=n+'px'
      image.style.opacity=pose.opacity/100
      image.style.transform='translate(-50%,-50%) scaleX('+(pose.flipped?-1:1)+')'
    },
    move(dx,dy){
      if(!editing||layer.hidden||!projection)return false
      if(active.reading)return true
      active.pose.x+=dx/projection.fit
      active.pose.z-=dy/projection.fit
      moved=active
      return true
    },
    endMove(){
      if(moved){save(moved);moved=null}
    }
  }
}
