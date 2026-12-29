// Same slider controls and two-way settings format in the studio and the standalone preview.
const html=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const shortName=name=>name.split('｜',1)[0].trim()
const labelNumber=/^(\d{1,3})\s+/
const isPrimary=(k,i)=>Number(labelNumber.exec(k.name)?.[1])===i+1

function presets(k,hint){
  const levels=[]
  const band=hint.match(/^(\d+) *= *([A-Z])\s*[～〜~-]\s*(\d+) *= *([A-Z])$/)
  if(band && +band[1]===k.min && +band[3]===k.max && k.max-k.min<=9
    && band[4].charCodeAt(0)-band[2].charCodeAt(0)===k.max-k.min){
    for(let v=k.min;v<=k.max;v++)levels.push([v,String.fromCharCode(band[2].charCodeAt(0)+v-k.min)])
  }else{
    for(const m of hint.matchAll(/(?:^|\s)(-?\d+(?:\.\d+)?)=([^\s]{1,9})(?=\s|$)/gu)){
      if(+m[1]>=k.min&&+m[1]<=k.max)levels.push([+m[1],m[2]])
    }
  }
  return levels.length<2||levels.length>10?'':`<div class="presets">${levels.map(([number,name])=>
    `<button type="button" data-set="${number}" title="${number}" aria-pressed="${number===k.value}">${html(name)}</button>`).join('')}</div>`
}
// The original Siroino meshes start with 44 garment masks. Keep Blender's
// names and indices for interchange, and localize just the controls.
function siroinoGroups(keys){
  const part=keys[0]?.part
  if(!/^SiroinoSotai_(PC|Mobile)$/.test(part)||!keys.every(k=>k.part===part&&!k.linked&&!k.name.startsWith('_')))return
  const names=new Set(keys.map(k=>k.name))
  if(!['Shoulder_OFF','All_Slim','All_M','All_L','Nail_Off'].every(n=>names.has(n)))return
  const words=new Map(Object.entries({
    All:'全身',Shoulder:'肩',UpperArm:'二の腕',UppreArm:'二の腕',Elbow:'ひじ',LowerArm:'前腕',
    Wrist:'手首',Hand:'手',Neck:'首',Chest:'胸まわり',Spine:'ウエスト',Hips:'ヒップ',
    UpperLeg:'太もも',Knee:'ひざ',LowerLeg:'すね',Foot:'足',Toe:'つま先',Breasts:'バスト',
    flat:'平らに',In:'寄せる',Slim:'細く',Heels:'ヒール',Highheels:'ハイヒール',
    Nail:'爪',Off:'隠す',Round:'ラウンド',Square:'スクエア',LongAlmond:'ロングアーモンド'
  }))
  const sections={main:[],slim:[],off:[]}
  for(const k of keys){
    const mask=k.name.match(/^(.+)_OFF(?:_([LR]))?$/)
    const side=mask?.[2]==='L'?'左':mask?.[2]==='R'?'右':''
    const title=(mask?mask[1]:k.name).split('_').map(s=>words.get(s)??s).join(' ')
    const caption=side+title+(mask?'を隠す':'')
    const section=mask?'off':/_Slim$|^(Breasts_flat|Heels|Highheels)$/.test(k.name)?'slim':'main'
    sections[section].push({...k,caption,section})
  }
  const {main,slim,off}=sections
  return {ordered:[...main,...slim,...off],
    list:[['main','基本',main.length],['slim','細身・靴',slim.length],['off','隠す',off.length],['all','すべて',keys.length]]}
}

function groups(keys){
  const profile=siroinoGroups(keys)
  if(profile)return profile
  // A newer numbered control can follow older unnumbered keys in Blender.
  // Reorder the display only. Geometry, driver links and saved files use the original IDs.
  const numbered=keys.filter(k=>labelNumber.test(k.name))
  const separate=numbered.length>=3 && numbered.length<keys.length && numbered.every(isPrimary)
  const primary=separate?numbered.length:keys.length
  const ordered=separate?[...numbered,...keys.filter(k=>!labelNumber.test(k.name))]:keys
  const linked=keys.filter(k=>k.linked).length
  const list=[['all','すべて',keys.length]]
  if(primary<keys.length){
    list.unshift(['main','基本',primary])
    list.push(['extra','その他',keys.length-primary])
  }
  if(linked>0 && linked<keys.length)list.splice(1,0,['linked','連動',linked])
  return {list,primary,ordered}
}

export function sliderFields(keys){
  const {list,ordered}=groups(keys)
  const singlePart=new Set(keys.map(k=>k.part)).size===1
  return `<div class="find-controls"><input type="search" id="key-search" placeholder="項目を検索" aria-label="体型の項目を検索">
    ${list.length>1?`<select id="key-group" aria-label="表示する項目">${list.map(([id,name,n])=>`<option value="${id}">${name}　${n}</option>`).join('')}</select>`:''}</div>
    <p id="extra-note" class="sub" hidden>番号のない項目です。基本の項目と同じ部位に作用する場合があります。</p>
    <div class="sliders">${ordered.map(k=>{
      const [name,...rest]=k.name.split('｜')
      const hint=rest.join('｜').trim(), choices=presets(k,hint)
      const parts=name.trim().match(labelNumber)
      const caption=k.caption??(parts?name.slice(parts[0].length):name)
      const badge=k.linked?'<i class="linked">連動</i>':k.live?'':'<i class="on-save">保存時</i>'
      const detail=[singlePart?'':k.part,choices?'':hint].filter(Boolean).map(html).join('　')
      const label=html(k.caption?k.caption+'（'+k.name+'）':k.name)
      return `<div class="slider" title="${label}" role="group" aria-label="${label}">
        <div class="control-title">${parts?`<span class="control-id">${parts[1]}</span>`:''}<span>${html(caption)}</span>${badge}
          ${detail?`<small>${detail}</small>`:''}</div>
        <div class="control-number"><input type="number" inputmode="decimal" aria-label="${label}の数値" value="${k.value}" min="${k.min}" max="${k.max}" step="any" data-key="${k.id}">
          <button type="button" data-reset aria-label="${label}を元の値に戻す" title="元の値に戻す" disabled>↺</button></div>
        <input type="range" aria-label="${label}" value="${k.value}" min="${k.min}" max="${k.max}" step="${k.max-k.min<.1?.0001:.001}" data-key="${k.id}">
        ${choices}
      </div>`
    }).join('')}<p id="no-key" hidden>一致する項目がありません。</p></div>`
}

export function writeSettings(keys,changes){
  const names=new Set(),dupes=new Set()
  for(const k of keys){
    if(names.has(k.name))dupes.add(k.name)
    names.add(k.name)
  }
  const clean=s=>s.replace(/[\r\n\t]/g,' ')
  const lines=keys.map(k=>{
    const fields=[clean(k.name),changes[k.id]??k.value]
    if(dupes.has(k.name))fields.push(clean(k.part))
    return fields.join('\t')
  })
  return '\ufeff'+lines.join('\n')+'\n'
}
export function readSettings(keys,content){
  const values={}
  for(const line of content.replace(/^\ufeff/,'').split(/\r?\n/)){
    const [label,raw,part]=line.split('\t')
    if(!label?.trim()||!raw?.trim()||!Number.isFinite(+raw))continue
    const name=label.trim()
    let choices=keys.filter(k=>k.name.trim()===name&&(!part||k.part===part))
    if(!choices.length){
      // Older previews omit the explanatory suffix following the full-width separator.
      choices=keys.filter(k=>shortName(k.name)===shortName(name)&&(!part||k.part===part))
    }
    if(choices.length!==1)continue
    const key=choices[0]
    if(+raw>=key.min&&+raw<=key.max)values[key.id]=+raw
  }
  return values
}
// Older project files may still store an English slot name and a version in label.
export function baseLabel(base){
  if(base?.id==='female')return '女性用素体'
  if(base?.id==='male')return '男性用素体'
  return base?.label
}
export function baseSuffix(base){
  return ['female','male'].includes(base?.id)?'-'+base.id:''
}

export function downloadSettings(keys,changes,filename){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([writeSettings(keys,changes)],{type:'text/plain;charset=utf-8'}))
  a.download=filename
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}

export function wireSliders(form,keys,onEdit){
  const {primary,ordered}=groups(keys)
  const list=form.querySelector('.sliders')
  const search=form.querySelector('#key-search')
  const group=form.querySelector('#key-group')
  const rows=Array.from(list.querySelectorAll('.slider'),(el,i)=>({
    el,k:ordered[i],number:el.querySelector('input[type=number]'),range:el.querySelector('input[type=range]'),
    reset:el.querySelector('[data-reset]'),presets:[...el.querySelectorAll('[data-set]')]
  }))
  const byRow=new Map(rows.map(row=>[row.el,row]))
  function display(row){
    const {k,number,range,reset,presets}=row
    const changed=+number.value!==k.value || number.value===''
    row.el.classList.toggle('modified',changed)
    reset.disabled=!changed
    const value=+range.value
    range.style.setProperty('--fill',((value-k.min)*100/(k.max-k.min))+'%')
    for(const b of presets)b.setAttribute('aria-pressed',String(+b.dataset.set===+number.value))
  }
  function set(row,value){
    row.number.value=row.range.value=value
    display(row)
  }
  function filter(){
    const type=group?.value||'all'
    const query=search.value.toLowerCase().trim()
    let count=0
    rows.forEach(({k,el},i)=>{
      const section=k.section??(i<primary?'main':'extra')
      const show=query?[k.name,k.part,k.caption].join(' ').toLowerCase().includes(query)
        :type==='all'||(type==='linked'?k.linked:section===type)
      el.hidden=!show
      if(show)++count
    })
    form.querySelector('#no-key').hidden=count!==0
    form.querySelector('#extra-note').hidden=!!query||type!=='extra'
    list.scrollTop=0
  }
  for(const row of rows)display(row)
  filter()
  group?.addEventListener('change',()=>{search.value='';filter()})
  search.addEventListener('input',filter)
  list.addEventListener('input',e=>{
    const row=byRow.get(e.target.closest('.slider'))
    if(!row)return
    if(e.target===row.range)row.number.value=row.range.value
    else if(row.number.value!==''&&row.number.validity.valid)row.range.value=row.number.value
    display(row)
    onEdit()
  })
  list.addEventListener('click',e=>{
    const button=e.target.closest('button')
    if(!button)return
    const row=byRow.get(button.closest('.slider'))
    if(!row)return
    set(row,button.dataset.set??row.k.value)
    onEdit()
  })
  return {
    reset(){for(const row of rows)set(row,row.k.value);onEdit()},
    apply(data){
      for(const row of rows)if(Object.hasOwn(data,row.k.id))set(row,data[row.k.id])
      onEdit()
    },
    async load(file){
      if(!file)return 0
      if(file.size>1024*1024)throw Error('体型の設定ファイルを選んでください。')
      const data=readSettings(keys,await file.text())
      this.apply(data)
      return Object.keys(data).length
    },
    changes(){
      const values={}
      for(const {k,number} of rows){
        if(number.value!==''&&number.validity.valid&&+number.value!==k.value)values[k.id]=+number.value
      }
      return values
    }
  }
}
