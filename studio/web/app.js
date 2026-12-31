import {icon} from './icons.js'
import {mount} from './viewer.js'
import {drawingStore} from './body-drawings.mjs'
import {sliderFields,wireSliders,downloadSettings,baseLabel,baseSuffix} from './sliders.mjs'

const $=id=>document.getElementById(id)
const all=(expr,where=document)=>Array.from(where.querySelectorAll(expr))
const esc=s=>String(s??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]))
const t=code=>document.querySelector('meta[name="atelier"]').content
const statuses={queued:'依頼待ち',working:'制作中',review:'確認待ち',accepted:'採用済み',rejected:'見送り',failed:'要確認',revised:'再調整',canceled:'中止'}
const kinds={body:'ボディの調整',text:'テキストから',image:'画像から',edit:'衣装の調整'}
const angles={front:'正面',left:'左側',back:'背面',right:'右側',detail:'細部'}
const find=(list,id)=>list?.find(x=>x.id===id)
const recent=list=>Array.from(list||[]).reverse()
const date=value=>new Date(value).toLocaleString('ja-JP',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})
const active=j=>['queued','working','review'].includes(j.status)
const status=j=>`<span class="badge ${j.status}">${statuses[j.status]}</span>`
const media=f=>'/media/'+f.id
const size=f=>f.size>1e6?(f.size/1048576).toFixed(1)+' MB':Math.ceil(f.size/1024)+' KB'
const action=(key,txt,glyph='',cls='plain',attrs='')=>`<button type="button" data-go="${key}" class="${cls}" ${attrs}>${glyph?icon(glyph):''}${txt}</button>`
const submit=(txt,ic='arrow')=>`<button class="primary" type="submit">${txt} ${icon(ic)}</button>`
const row=(...items)=>`<div class="row">${items.join('')}</div>`
const field=(label,control,optional=false)=>`<label class="field"><span>${label}${optional?'<small>任意</small>':''}</span>${control}</label>`
const input=(name,ph='',value='',length=80)=>`<input name="${name}" required maxlength="${length}" placeholder="${esc(ph)}" value="${esc(value)}">`
const memo=(name,ph='',value='',required=false,lines=4,len=6000)=>`<textarea name="${name}" ${required?'required':''} maxlength="${len}" rows="${lines}" placeholder="${esc(ph)}">${esc(value)}</textarea>`
const block=(title,hint,opts='')=>`<div class="page-title"><div><h1>${esc(title)}</h1>${hint?`<p>${esc(hint)}</p>`:''}</div>${opts}</div>`
const download=(file,label)=>file?`<a class="download" href="${media(file)}" download="${esc(file.downloadName||file.name)}">${icon('download',16)}<span>${esc(label||file.name)}</span><small>${size(file)}</small></a>`:''
const bodyName=b=>`${esc(baseLabel(b.base)||'ボディ')} · v${b.no}　${esc(b.label)}${!b.base&&b.origin==='bundled'?'・同梱ボディ':''}`
const saved=(list,value,fn)=>list.map(v=>`<option value="${v.id}" ${v.id===value?'selected':''}>${fn(v)}</option>`).join('')
const fold=(title,child,open=false)=>`<details ${open?'open':''}><summary>${title} ${icon('down',16)}</summary>${child}</details>`
const linked=(id,label,kind='file')=>action(kind,label,'','text-btn',`data-id="${id}"`)
const note=(message,warning=false)=>`<div class="note${warning?' warm':''}">${icon('info',16)}<span>${message}</span></div>`
const tiles=(items,render)=>items.map(render).join('')
function drop(name,label,isImage=false,required=false,mini=false,optional=!required) {
  const types=isImage?'.png,.jpeg,.jpg,.webp':'.blend,.glb,.fbx,.gltf'
  return `<div class="field upload"><span>${label}${optional?'<small>任意</small>':''}</span>
  <label class="drop${mini?' mini':''}" for="up-${name}"><input id="up-${name}" type="file" name="${name}" accept="${types}" ${required?'required':''} ${isImage?'multiple':''}>
  <span class="file-icon">${icon(isImage?'gallery':'box',26)}</span><span class="file-line"><b>${mini?'ファイルを選択':'ここにドラッグ、または<span>ファイルを選択</span>'}</b><small>${isImage?'PNG・JPEG・WebP　最大6枚':'Blend・GLB・FBX・glTF　1ファイル'}</small></span></label><div class="files"></div></div>`
}
function preview(id,label='表示中の体型') {
  return `<div class="model"><div class="stage"><span class="canvas-title">${esc(label)}</span>
  ${screen==='body'?`<div class="regions"><button type="button" data-region="full" aria-pressed="true">全身</button><button type="button" data-region="upper" aria-pressed="false">上半身</button></div>
    <button type="button" data-compare aria-pressed="false" disabled>変更前を見る</button>`:''}
  <canvas id="mesh" data-id="${id}" tabindex="0" aria-label="3Dプレビュー。ドラッグで回転、ホイールで拡大縮小、Shiftとドラッグで移動"></canvas>
  <p id="loading">3Dデータを読み込んでいます…</p>
  <div class="cameras">${[['0','正面'],['-45','斜め'],['-90','側面'],['180','背面'],['reset','リセット']].map(([angle,title])=>`<button data-camera="${angle}" type="button">${title}</button>`).join('')}</div></div>
  ${screen==='body'?`<div class="references" hidden></div>`:''}
  <div class="legend">${icon('turn')} ドラッグで回転　スクロールで拡大縮小　Shift＋ドラッグで移動</div></div>`
}
let state,person,screen,detail,version,controller,changed=false,toastTimer,busy=false
let controls=null,drawingSession=null
let objectUrls=[]
function toast(message,error=false){
  if(error&&$('dialog').open&&$('match-drawings')){
    const alert=$('match-drawings').querySelector('[role=alert]')
    alert.textContent=message
    alert.hidden=false
    return
  }
  if(error&&$('dialog').open&&$('add-base')){
    const messageBox=$('add-base').querySelector('.base-error')
    messageBox.textContent=message
    messageBox.hidden=false
    return
  }
  clearTimeout(toastTimer)
  const el=$('message');el.hidden=false;el.textContent=message;el.className=error?'error':''
  toastTimer=setTimeout(()=>el.hidden=true,error?8500:3500)
}
async function api(route,body=null,headers={}) {
  const opt={headers:{'x-atelier':t(),...headers}}
  if(body!==null){
    opt.method='POST'
    if(body instanceof File)opt.body=body
    else{opt.headers['Content-Type']='application/json';opt.body=JSON.stringify(body)}
  }
  const r=await fetch('/api/'+route,opt)
  if(r.status===204)return null
  const data=await r.json()
  if(!r.ok)throw Object.assign(Error(data.error||'操作できませんでした。'),{status:r.status})
  return data
}
const post=(action,data={})=>api('action',{character:person?.id,action,...data})
async function fetchState(poll=false){
  const latest=await api('state',null,poll?{'x-revision':String(state.rev)}:{})
  $('connection').textContent='ローカル保存'
  $('connection').classList.remove('lost')
  if(!latest||poll&&(busy||drawingSession?.dirty()||latest.rev<=state.rev))return
  state=latest
  if(!poll)return
  if($('dialog').open||changed||['new','edit','import','register','body','closet'].includes(screen)){
    person=find(state.characters,person?.id)
    $('menu').innerHTML=menu()
    $('update')?.remove()
    $('menu').insertAdjacentHTML('afterend',`<aside class="refresh" id="update">保存内容が更新されました。${action('reload','最新の内容を表示','turn','text-btn')}</aside>`)
  }else render()
}
async function task(label,fn){
  if(busy)return
  busy=true
  $('busy').querySelector('b').textContent=label
  $('busy').hidden=false
  try{await fn()}catch(err){toast(err.message||'通信を確認してください。',true)}
  finally{busy=false;$('busy').hidden=true}
}
function go(where='closet',id='',v='',ch=person?.id,replace=false){
  if(drawingSession?.dirty()&&!confirm('下絵がまだ保存されていません。この画面を離れますか？'))return
  if(changed&&!confirm('未保存の入力を破棄して移動しますか？'))return
  const hash='#'+[ch||'start',where,id,v].join('/').replace(/\/+$/,'')
  if(hash!==location.hash)history[replace?'replaceState':'pushState']({},'',hash)
  if(ch)localStorage.setItem('atelier-last',ch)
  window.scrollTo(0,0)
  render()
}
function menu(){
  const selectable=state.characters.some(c=>!c.archived)
  if(screen==='register' || !person){
    return `<div class="steps">${['キャラ登録','ボディの調整','新規衣装','衣装の調整'].map((name,i)=>
      `<span class="${i?'':'on'}"><b>${i+1}</b>${name}</span>`).join('<i></i>')}${state.characters.length?action('choose',selectable?'キャラ切替':'アーカイブ','user','text-btn'):''}</div>`
  }
  const count=person.jobs.filter(active).length
  return `<div class="nav-line">${action('choose',`<span class="initial">${esc([...person.name][0])}</span><span class="ell">${esc(person.name)}</span>${icon('down',14)}`,'','switcher')}
    <div class="tabs">${[['closet','衣装一覧','hanger'],['body','ボディの調整','body'],['new','新規衣装','plus'],['edit','衣装の調整','adjust'],['jobs','依頼履歴','clock']].map(([key,name,glyph])=>
     action(key,name+(key==='jobs'&&count?`<b class="count">${count}</b>`:''),glyph,'tab',screen===key||key==='jobs'&&screen==='job'||key==='edit'&&screen==='import'?'aria-current="page"':'')).join('')}</div></div>`
}
const baseList=()=>[...state.bundledBodies,...state.savedBases].filter(b=>b.stamp)
function showBaseMode(own){
  $('kit-choice').hidden=$('kit-choice').disabled=own
  $('own-choice').hidden=$('own-choice').disabled=!own
  for(const button of all('#base-tabs button')){
    const on=button.dataset.go===(own?'useOwn':'useKit')
    button.classList.toggle('chosen',on)
    button.setAttribute('aria-pressed',String(on))
  }
  $('base-hint').textContent=own?'このキャラだけに使います。':'キャラごとにコピーして使います。'
}
function drawBases(selected,own=false){
  const items=baseList()
  const choice=find(items,selected)||items[0]
  const remove=item=>action('forgetBase',icon('close',16),'','quiet',
    `data-id="${esc(item.id)}" title="一覧から外す" aria-label="${esc(item.label)}を一覧から外す"`)
  $('base-tabs').hidden=!items.length
  $('base-issues').innerHTML=(state.bundledBody?.error?note(esc(state.bundledBody.error),true):'')+
    tiles((state.savedBases||[]).filter(b=>b.error),b=>`<div class="note warm"><span>${esc(b.label)}　${esc(b.error)}</span>${remove(b)}</div>`)
  $('kit-choice').innerHTML=tiles(items,item=>{
    const label=item.id==='default'?item.name:baseLabel(item)
    const detail=(item.id==='default'?'':esc(item.name)+'　')+'<span class="base-size">'+size(item)+'</span>'
    const title=`<span><strong>${esc(label)}</strong><small>${detail}</small></span>`
    const value=`name="bundled" value="${esc(item.stamp)}"`
    const card=items.length===1?
      `<div class="master-file"><input type="hidden" ${value}><span class="file-icon">${icon('box',24)}</span>${title}</div>`:
      `<label class="master-file"><input type="radio" ${value} ${item===choice?'checked':''}>${title}</label>`
    return `<div class="base-entry">${card}${item.id.startsWith('base_')?remove(item):''}</div>`
  })
  showBaseMode(own||!choice)
  const selectedRow=$('kit-choice').querySelector(':checked')?.closest('.base-entry')
  if(selectedRow)$('kit-choice').scrollTop=selectedRow.offsetTop
}
const baseFileHint='テクスチャや頭部がなくても使えます。画像を使う場合はモデルに内蔵してください。'
function addBaseDialog(){
  modal('素体を追加',`<form id="add-base">
    ${field('表示名',input('label','例　長身タイプ','',48))}
    ${drop('model','素体ファイル',false,true)}
    <p class="sub">${baseFileHint}</p>
    ${note('この制作室に保存し、次のキャラ登録でも選べます。配布用ZIPには入りません。')}
    <p class="base-error" role="alert" hidden></p>
    <div class="end">${action('close','キャンセル','','quiet')}${submit('追加して選択','check')}</div>
  </form>`)
  const local=$('up-file')
  if(!local.disabled&&!$('own-choice').disabled&&local.files.length){
    $('up-model').files=local.files
    updateFiles($('up-model'))
  }
  $('add-base').elements.label.focus()
}
function register(){
  return `<div class="start-grid"><section class="panel starter">
    <div class="eyebrow">CHARACTER</div>
    <h1>キャラ登録</h1>
    <p>キャラクターの名前を入力し、使う素体を選んでください。</p>
    <form id="register">
      ${field('キャラクター名',input('name','例　スミレ','',64))}
      <div id="base-issues"></div>
      <div class="segment" id="base-tabs" role="group" aria-label="素体の選び方">
        ${action('useKit','素体一覧','body','chosen','aria-pressed="true" aria-controls="kit-choice"')}
        ${action('useOwn','今回だけ使う','fold','','aria-pressed="false" aria-controls="own-choice"')}
      </div>
      <fieldset id="kit-choice" aria-label="素体一覧"></fieldset>
      <fieldset id="own-choice">
        ${drop('file','素体ファイル',false,true)}
        <p class="sub">${baseFileHint}</p>
      </fieldset>
      <div class="row split base-tools"><p id="base-hint" class="sub" role="status"></p>
        ${action('addBase','素体を追加','plus','text-btn','aria-haspopup="dialog"')}</div>
      ${fold('キャラのメモを追加',memo('memo','体型や素材の扱いなど、衣装を作るときに残したいこと','',false,3,1600))}
      <label class="check"><input type="checkbox" name="scan" ${state.blender?'checked':'disabled'}>登録後にBlenderで3Dと体型の項目を読み込む</label>
      ${state.blender?'<p class="sub">信頼できる素体を使ってください。原本は残ります。</p>':note('Blenderが見つからないため、先にファイルだけ登録できます。',true)}
      <div class="end">${person?action('closet','戻る','back','quiet'):''}${submit('登録してボディの調整へ')}</div>
    </form>
   </section>
   <aside class="sample"><div class="sample-image"><div class="swatches"><i></i><i></i><i></i></div><div class="charms" aria-hidden="true"><i></i><i></i><i></i></div>
    <img src="/sample.webp" alt="金のラインを施した青緑のプリーツドレス"></div>
    <div class="sample-copy"><div class="eyebrow">SAMPLE</div><h2>マネキンで試す</h2>
    <p>素体がなくても、付属のマネキンとドレスで体型の調整や衣装の管理を試せます。</p>
    ${action('demo','サンプルを開く '+icon('arrow',17),'','outline wide')}</div>
   </aside></div>`
}
function drawingList(drawings,zoom=false){
  return `<div class="drawing-list">${['front','side'].map(key=>{
    const item=drawings[key]
    if(!item)return ''
    const {file,pose}=item
    const name=key==='front'?'正面':'側面'
    const image=`<img src="${media(file)}" class="${pose.flipped?'mirrored':''}" alt="${name}の下絵">`
    return `<figure>${zoom?action('zoom',image,'','',`data-src="${media(file)}" data-flip="${pose.flipped}"`):image}
      <figcaption>${name}　${pose.scale}%${pose.flipped?'・左右反転':''}</figcaption></figure>`
  }).join('')}</div>`
}
function comparisonPhotos(job){
  const parts=job.result.compare.parts
  if(!job.drawings)return photoList(parts.map(x=>x.file))
  return `<div class="drawing-list comparison-views">${tiles(parts,part=>`<figure>
    <button type="button" data-go="zoom" data-src="${media(part.file)}"><img src="${media(part.file)}" alt="${esc(part.name)}の比較を拡大"></button>
    <figcaption>${esc(part.name)}</figcaption></figure>`)}</div>`
}
function showMatchDialog(){
  drawingSession?.check()
  const body=find(person.bodies,$('body-request').dataset.id)
  const drawings=drawingSession?.drawings||body.drawings
  if(!drawings?.front&&!drawings?.side)throw Error('正面画像か側面画像を設定してください。')
  const manual=$('body-request').elements
  if(manual.refs.files.length)throw Error('文章での依頼に参考画像があります。そちらの依頼を作るか、参考画像を外してからお試しください。')
  const count=Object.keys(changes()).length
  if(count&&!$('shape').reportValidity())return
  const focus=[drawings.front&&'正面で体の幅',drawings.side&&'側面で厚み'].filter(Boolean).join('、')
  const revision=drawingSession?.revision??body.drawingRevision??0
  modal('下絵に合わせて自動調整を依頼',`
    <form id="match-drawings" data-id="${body.id}" data-revision="${revision}">
      <p><b>${esc(person.name)} · ${bodyName(body)}</b></p>
      ${drawingList(drawings)}
      <p>${focus}を合わせます。身長と顔・髪を保ち、見えない部分は今の形を優先します。</p>
      ${field('追加の希望',memo('note','例　肩幅は今のままにして、腰から脚を中心に調整して。',manual.note.value,false,3),true)}
      ${count?note(`スライダーの変更 ${count} 項目を新しい版に保存し、その版をもとに依頼します。`):''}
      <p class="sub">表示中の画像と配置を依頼に添えます。次の画面で依頼文をコピーして、CodexかClaude Codeに送ってください。仕上がりを見てから採用できます。</p>
      <div class="note warm" role="alert" hidden></div>
      <div class="end">${action('close','戻る','','quiet')}${submit(count?'調整版を保存して依頼を作る':'調整の依頼を作る')}</div>
    </form>`)
}
function drawingsUpdated({character,body,drawings,drawingRevision,rev}){
  // A poll may already have observed this save, or even a newer one.
  const version=find(find(state.characters,character)?.bodies,body)
  if(version&&(version.drawingRevision??0)<drawingRevision)Object.assign(version,{drawings,drawingRevision})
  if(state.rev+1===rev)state.rev=rev
}
function bodyView(){
  const b=find(person.bodies,detail)||find(person.bodies,person.body)
  const checked=b.id===person.body
  const keys=b.scan?.keys||[]
  const source=b.source
  const select=`<select id="body-versions" aria-label="ボディの履歴">${saved(recent(person.bodies),b.id,v=>bodyName(v)+(v.id===person.body?'（使用中）':''))}</select>`
  const adoption=checked?`<span class="badge accepted">${icon('check',14)} 使用中</span>`:action('selectBody','この体型を使う','check','primary',`data-id="${b.id}"`)
  const live=keys.filter(k=>k.live).length
  const changes=keys.length?`${sliderFields(keys)}
    <div class="row split">${action('loadSettings','設定を開く','fold','text-btn')}<input type="file" id="settings" accept=".txt" hidden>${action('saveSettings','設定を書き出す','download','text-btn')}${action('resetKeys','入力を戻す','turn','text-btn')}</div>
    <p id="pending" class="sub">${live===keys.length?'すべての項目を3Dに即時反映します。':live?`${live}項目を即時反映します。「保存時」の項目は保存後に表示します。`:'調整版の保存時に3Dを更新します。'}</p>
    <input type="text" name="label" maxlength="60" placeholder="この体型の名前（任意）" aria-label="体型の名前">
    <button id="apply" type="submit" class="primary wide" disabled>調整版を保存して確認 ${icon('arrow')}</button>`:''
  const render=b.scan?preview(b.scan.mesh.id,`${baseLabel(b.base)||'ボディ'} · v${b.no}`):`<div class="waiting">${icon('body',50)}<h3>ボディを確認する</h3><p>3D表示と調整できる項目を読み込みます。</p>${action('scan','Blenderで読み込む','box','outline',`data-id="${b.id}"`)}<small>信頼できるファイルで実行してください。</small></div>`
  return block('ボディの調整','使う体型を選んでから衣装を仕立てます。',row(select,adoption))+
    `<div class="two"><div class="pinned">${render}
    ${!b.scan&&(b.drawings?.front||b.drawings?.side)?`<div class="panel saved-drawings"><h3>この版の下絵</h3>${drawingList(b.drawings,true)}
      <p class="sub">3Dを読み込むと保存した位置に重なります。</p>
      ${action('matchDrawings','下絵に合わせて自動調整を依頼','gallery','outline wide','aria-haspopup="dialog"')}</div>`:''}
    ${b.scan&&!b.scan.schema&&keys.some(k=>!k.live)?note('以前のプレビューです。「再読込」で連動する項目も読み直せます。'):''}
    ${b.scan?.missingImages?note('参照先の画像が見つかりません。調整版を保存するには、画像を内蔵するか不要な画像参照を外して、素体を再登録してください。',true):''}
    ${b.scan?.visualOnly.length?note('毛髪や複製など、立体表示に含まれないパーツがあります。衣装の試着時に確認します。',true):''}
    ${row(download(source,source.downloadName),action('scan','再読込','turn','quiet',`data-id="${b.id}"`))}
    ${b.scan?action('portable','3DプレビューをHTMLで保存','download','text-btn',`data-id="${b.id}"`):''}
    </div><div class="stack">
    <section class="panel"><div class="split row"><h2>体型の調整</h2><span class="sub">v${b.no} から</span></div>
    ${keys.length?`<div class="segment">${action('keyTab','スライダー','adjust','chosen')}${action('bodyTab','文章で依頼','text','')}</div>
    <form id="shape" data-id="${b.id}">${changes}</form>`:note(b.scan?'この素体に変更できるスライダーはありません。文章で調整を依頼できます。':'体型は文章でも依頼できます。調整せずに衣装制作に進むこともできます。')}
    <form id="body-request" data-id="${b.id}" ${keys.length?'hidden':''}>
    ${field('調整したいこと',memo('note','例　腰の位置と身長を保ったまま、肩幅を少し狭くする。','',true,4))}
    ${drop('refs','参考画像',true,false,true)}
    <div class="end">${submit('調整の依頼を作る')}</div></form>
    </section>
    <section class="panel switch-next"><h3>${checked?'この体型で衣装を作る':'この版はまだ使用していません'}</h3><p>${checked?'登録時のままでも進められます。':'「この体型を使う」で制作に使うボディを切り替えます。'}</p>
    ${checked?action('new','新規衣装へ '+icon('arrow'),'','primary wide'):action('selectBody','この体型を使う','check','primary wide',`data-id="${b.id}"`)}</section></div></div>`
}

function poster(v,alt=''){
  const src=v?.shots?.length?media(v.shots[0].file):v?.demo?'/sample.webp':null
  return src?`<img class="poster" src="${src}" alt="${esc(alt)}">`:`<div class="empty-poster">${icon('hanger',56)}</div>`
}
function jobLink(j){
  return `<button type="button" class="job-line" data-go="job" data-id="${j.id}"><span class="chip-icon">${icon(({body:'body',edit:'adjust',image:'gallery',text:'text'})[j.kind])}</span>
    <span class="stretch"><small>${kinds[j.kind]}　·　${date(j.created)}</small><strong>${esc(j.name)}</strong></span>${status(j)}${icon('next',16)}</button>`
}
function closet(){
  const jobs=recent(person.jobs).filter(active)
  const b=find(person.bodies,person.body)
  return block('衣装一覧',person.name+'　·　ボディ v'+b.no+' を使用中',row(action('import','手持ちの衣装を登録','fold'),action('new','新規衣装','plus','primary')))+
    (jobs.length?`<section class="panel job-list">${tiles(jobs,jobLink)}</section>`:'')+
    (person.looks.length?`<div class="gallery">${tiles(recent(person.looks),l=>{
      const v=find(l.versions,l.current)
      return `<button data-go="edit" data-id="${l.id}" class="look">${poster(v,l.name)}<div class="look-info"><small>衣装 v${v.no}　·　ボディ v${find(person.bodies,v.body).no}</small><strong>${esc(l.name)} ${icon('next',16)}</strong>
      ${v.body!==person.body?'<span class="badge warm">以前の体型で制作</span>':''}</div></button>`
    })}</div>`:
    `<section class="panel empty">${icon('hanger',48)}<h2>最初の衣装を登録しましょう</h2><p>文章や画像をもとに新しい衣装を作るか、手持ちの衣装を追加できます。</p>
    ${row(action('new','テキストから','text','outline'),action('new','画像から','gallery','outline','data-id="image"'))}</section>`)
}
function figureSet(ver,comparison=null){
  if(!ver.shots?.length)return `<div class="gallery-holder">${poster(ver)}</div>`
  const v=ver.shots
  const old=comparison?.shots||[]
  return `<div class="shots" id="shots">
    <div class="photos">${old.length?`<figure id="prev-pic" hidden><figcaption>調整前</figcaption><img src="${media(old[0].file)}" alt="調整前" data-go="zoom"></figure>`:''}
    <figure><figcaption id="cur-label" hidden>調整後</figcaption><img id="cur-pic" src="${media(v[0].file)}" alt="着用見本" data-go="zoom"></figure></div>
    <div class="shot-toolbar">${v.map((s,i)=>{
      const prior=old.find(t=>t.angle===s.angle)?.file
      return action('angle',angles[s.angle]||'拡大','','view-button',`data-src="${media(s.file)}" data-old="${prior?media(prior):''}" aria-pressed="${i===0}"`)
    }).join('')}${old.length?action('compare','変更前と比較','','view-button','id="compare" aria-pressed="false"'):''}
    ${action('zoom',icon('enlarge',16),'','quiet','aria-label="画像を拡大"')}</div>
  </div>`
}
function photoList(files=[]){
  return files.length?`<div class="thumbs">${tiles(files,f=>`<button type="button" data-go="zoom" data-src="${media(f)}"><img src="${media(f)}" alt="${esc(f.name)}"></button>`)}</div>`:''
}
const refInput=()=>drop('refs','参考画像',true,false,true)
const reuseInput=()=>fold('流用する衣装を追加',drop('extra','既存の衣装',false,false,true)+'<p class="sub">残したいパーツを依頼内容に書き添えてください。</p>')
function bringIn(){
  return block('手持ちの衣装を登録','登録すると、その衣装をもとに調整を依頼できます。')+
    `<div class="two reverse"><form class="panel" id="import">
      ${field('衣装名',input('name','例　春のショートコート'))}
      ${drop('file','衣装モデル',false,true)}
      <label class="check"><input type="checkbox" name="worn">素体を含む着用版</label>
      ${field('対応するボディ',`<select name="body">${saved(recent(person.bodies),person.body,bodyName)}</select>`)}
    ${drop('refs','見本画像（正面・左・背面・右・細部の順）',true,false,true)}
      ${field('メモ',memo('note','衣装の特徴、留め具の位置など','',false,3),true)}
      <div class="end">${action('closet','戻る','','quiet')}${submit('衣装を登録')}</div>
    </form>${profileCard()}</div>`
}
function profileCard(){
  const b=find(person.bodies,person.body)
  return `<aside class="stack pinned"><section class="panel body-card">
    <div class="eyebrow">FITTING</div>
    <h2>${esc(person.name)}</h2>
    <p>${bodyName(b)}</p>
    ${b.scan?preview(b.scan.mesh.id,'現在のボディ'):`<div class="name-card">${icon('box',30)}<b>${esc(b.source.name)}</b></div>`}
    ${person.memo?`<p class="lines">${esc(person.memo)}</p>`:''}
    ${action('body','ボディの調整へ','adjust','text-btn')}
  </section>
  ${note('頭が付いている場合は、今の髪や飾りを保ち、襟・肩・フードとの干渉を試着で確認します。')}</aside>`
}
function createLook(){
  const im=detail==='image'
  return block('新規衣装','作りたい衣装を伝え、CodexかClaude Codeに渡す依頼を作成します。')+
  `<div class="two reverse"><form class="panel" id="new" data-body="${person.body}">
    <div class="segment large" role="group" aria-label="デザインの指定方法">
    ${action('fromText','テキストから','text',im?'':'chosen')}${action('fromImage','画像から','gallery',im?'chosen':'')}</div>
    ${field('衣装名',input('name','例　夜空のワンピース'))}
    <div id="image-area" ${im?'':'hidden'}>${drop('refs','衣装の参考画像',true,im,false,false)}</div>
    <label class="field"><span id="design-label">${im?'画像への補足<small>任意</small>':'どんな衣装にしますか？'}</span>
    ${memo('note',im?'例　丈は1枚目、背中のリボンは2枚目を参考に。':'例　濃紺のベルベットのワンピース。星を刺繍した白い襟と、膝下でやわらかく広がるスカート。','',!im,5)}</label>
    ${reuseInput()}
    <p class="sub">衣装単体と着用版、正面・左右・背面の画像と試着結果を受け取ります。</p>
    <div class="end">${submit('依頼を作成')}</div>
  </form>${profileCard()}</div>`
}
function editLook(){
  if(!person.looks.length){
    return block('衣装の調整','まずは調整のもとになる衣装を選びます。')+
      `<section class="panel empty">${icon('hanger',42)}<h2>登録された衣装がありません</h2>${row(action('import','手持ちの衣装を登録','fold','outline'),action('new','新規衣装','plus','primary'))}</section>`
  }
  const l=find(person.looks,detail)||person.looks.at(-1)
  const v=find(l.versions,version||l.current)||find(l.versions,l.current)
  const b=find(person.bodies,v.body)
  const current=find(person.bodies,person.body)
  const prev=find(l.versions,v.parent)
  const choose=row(`<select aria-label="調整する衣装" id="looks">${saved(recent(person.looks),l.id,x=>esc(x.name))}</select>
    <select aria-label="衣装の履歴" id="versions">${saved(recent(l.versions),v.id,x=>'衣装 v'+x.no+(x.id===l.current?'（使用中）':''))}</select>`)
  return block('衣装の調整','選んだ版を残して、新しい版を作ります。',choose)+
    `<div class="two"><div class="pinned">
    ${figureSet(v,prev)}
    <div class="row split edit-title"><h2>${esc(l.name)}</h2>${v.id!==l.current?action('selectLook','この版を使う','check','outline',`data-id="${l.id}" data-version="${v.id}"`):''}</div>
    <p>衣装 v${v.no}　·　ボディ v${b.no}　·　${date(v.created)}</p><p class="lines">${esc(v.note)}</p>
    ${row(download(v.wear,'着用版'),download(v.outfit,'衣装単体'),v.job?linked(v.job,'制作時の依頼','job'):'')}
    </div>
    <form class="panel" id="edit" data-look="${l.id}" data-version="${v.id}">
    <h2>変更したいところ</h2>
    ${v.body!==current.id?note('この衣装の制作後に体型が変わっています。どちらに合わせるか選べます。',true):''}
    ${field('合わせるボディ',`<select name="body">${saved(recent(person.bodies),v.body,x=>bodyName(x)+(x.id===current.id?'（使用中）':x.id===v.body?'（衣装の元）':''))}</select>`)}
    ${field('調整内容',memo('note','例　色と袖丈はそのままで、襟が髪に当たるので背中側を少し下げて。','',true,5))}
    ${refInput()}
    <div class="end">${submit('調整の依頼を作る')}</div>
    </form></div>`
}

function jobs(){
  return block('依頼履歴','キャラごとに制作の進み具合と過去の結果を確認できます。')+(person.jobs.length?
    `<section class="panel job-list">${tiles(recent(person.jobs),jobLink)}</section>`:
    `<section class="panel empty">${icon('clock',42)}<h2>依頼はまだありません</h2><p>衣装を作成したら、ここから進捗を確認できます。</p>${action('new','新規衣装','plus','primary')}</section>`)
}
function jobView(){
  const j=find(person.jobs,detail)
  if(!j)return jobs()
  const b=find(person.bodies,j.body)
  const v=find(find(person.looks,j.look)?.versions,j.version)
  const old=find(person.jobs,j.redo)?.result||v||b
  const result=j.result
  const title=block(j.name,`${kinds[j.kind]}　·　${person.name}　·　ボディ v${b.no}　·　${date(j.created)}`,row(status(j),action('jobs','依頼履歴','clock')))
  const progress=`<ol class="progress">${state.phases[j.kind].map((s,i)=>{
    const done=i+1<j.step||result,cur=!done&&i+1===j.step
    return `<li class="${done?'done':cur?'now':''}"><i>${done?icon('check',14):i+1}</i>${s}</li>`}).join('')}</ol>`
  const latest=j.log.at(-1)
  const original=find(person.jobs,j.redo)
  const brief=`<section class="panel brief"><div class="row split"><h2>依頼内容</h2>${linked(b.id,'ボディ v'+b.no,'body')}</div>
    ${v?`<p>衣装 v${v.no} から調整</p>`:''}
    ${original?linked(original.id,'前の依頼を見る','job'):''}
    <p class="lines">${esc(j.note||'添付画像を参考に制作')}</p>${j.drawings?drawingList(j.drawings,true)+photoList(j.refs.slice(Object.keys(j.drawings).length)):photoList(j.refs)}${download(j.extra,'流用する衣装')}
    ${j.log.length?fold('作業記録',`<ul class="log">${j.log.map(x=>`<li><small>${date(x.time)}</small>${esc(x.line)}</li>`).join('')}</ul>`):''}
    </section>`
  const ticket=`このプロジェクトの${j.drawings?'下絵に合わせたボディの調整':'衣装制作'}を進めてください。AGENTS.md を確認し、次の依頼を開いてください。\nnode atelier.mjs begin ${j.id}`
  if(!result){
    const waiting=['queued','working'].includes(j.status)
    return title+`<div class="two"><section class="panel">
    ${waiting?`<div class="eyebrow">CODEX / CLAUDE CODE</div><h2>${j.status==='working'?'制作中です':'AIに依頼する'}</h2>
      <p>${j.status==='working'?'進捗はこの画面に自動で反映されます。':'依頼文をコピーし、このフォルダーを開いたCodexかClaude Codeのチャットに送ります。'}</p>
      ${progress}
      ${latest?`<p class="now-line"><span class="spinner"></span>${esc(latest.line)}</p>`:''}
      <textarea id="ticket" readonly rows="4" aria-label="AIへの依頼文">${ticket}</textarea>
      <div class="row split">${action('cancel','依頼を中止','','quiet')}${action('copy',j.status==='working'?'再開用の依頼文をコピー':'依頼文をコピー','copy','primary')}</div>
      <p class="sub">${j.status==='working'?'中断したセッションを再開するときだけ、同じ依頼文を送ります。':'送信後はこの画面を閉じても、依頼履歴から続きを開けます。'}</p>`:
      `<h2>${statuses[j.status]}</h2><p class="lines">${esc(latest?.line)}</p>${action('retry','もう一度依頼','turn','primary')}`}
    </section>${brief}</div>`
  }
  const review=j.status==='review'
  return title+`<div class="two"><div class="pinned">${figureSet(result,old)}
  <div class="downloads">${download(result.body,'調整したボディ')+download(result.wear,'着用版')+download(result.outfit,'衣装単体')+download(result.fit,'試着レポート')+download(result.relief,'凹凸の絵の記録')+(result.faces?.look.length?download(result.topology,'面の作りの記録'):'')+download(result.layers,'服どうしの重なりの記録')}</div>
  </div><div class="stack"><section class="panel">
   <h2>${review?'仕上がりを確認':'制作結果'}</h2>
   <p class="lines">${esc(j.noteFromAgent)}</p>
   ${result.fit?note(`交差した三角形の組数　<b>${result.contacts}</b>${result.visual.length?'　画像での確認が必要な部品 '+result.visual.length+' 点':''}`,result.contacts>0||result.visual.length>0):''}
   ${result.surface?note(`凹凸の絵　<b>${result.surface.pictures}</b> 素材　なしと記録 ${result.surface.smooth} 素材${result.surface.look.length?'　画像での確認が必要な素材 '+result.surface.look.length+' 点':''}`,result.surface.look.length>0):''}
   ${result.faces?.look.length?note(`面の作り　理由を記録してそのまま残した部品 <b>${result.faces.look.length}</b> 点`,true):''}
   ${result.overlap?note(`服どうしの重なり　確認が必要な組 <b>${result.overlap.look}</b>　つなぎ目と記録 ${result.overlap.joined} 組`,result.overlap.look>0):''}
   ${result.compare?.reason?note((j.drawings?'下絵':'設定画')+'との見比べなし　'+esc(result.compare.reason),true):''}
   ${result.compare?.parts.length?`<div class="sheet-compare"><h3>${j.drawings?'下絵':'設定画'}との見比べ</h3><p class="sub">上が${j.drawings?'依頼時の下絵':'設定画'}、中が仕上がり、下が重ねた輪郭です。</p>${comparisonPhotos(j)}</div>`:''}
   ${person.body!==j.body&&review?note('依頼した時点から使用中のボディが変わっています。',true):''}
   ${review?`<div class="end">${action('reject','見送る','','quiet')}${action('accept',j.kind==='body'?'採用してボディを切替':'採用して衣装に追加','check','primary')}</div>
   ${fold('採用前にもう一度直す',`<form id="revise">${field('追加の修正',memo('note','例　形を保って青を少し深くして。','',true,3))}${refInput()}${submit('修正を依頼')}</form>`)}`:
   j.status==='accepted'?action('accepted','採用した版を開く','arrow','outline'):j.status==='rejected'?action('retry','同じ内容で再依頼','turn','outline'):status(j)}
  </section>${brief}</div></div>`
}
function render(){
  if($('dialog').open&&$('match-drawings'))$('dialog').close()
  controller?.abort()
  controller=new AbortController()
  $('update')?.remove()
  for(const url of objectUrls)URL.revokeObjectURL(url)
  objectUrls=[]
  const [id,where,arg,ver]=location.hash.slice(1).split('/')
  person=find(state.characters,id||localStorage.getItem('atelier-last'))
  if(!person||person.archived)person=recent(state.characters).find(c=>!c.archived)
  screen=!person?'register':where||'closet'
  detail=arg;version=ver
  const screens={register,body:bodyView,closet,new:createLook,edit:editLook,import:bringIn,job:jobView,jobs}
  if(!Object.hasOwn(screens,screen))screen='closet'
  $('menu').innerHTML=menu()
  $('app').innerHTML=screens[screen]()
  if(screen==='register')drawBases()
  const shape=$('shape')
  const viewed=screen==='body'?find(person.bodies,$('body-request').dataset.id):null
  drawingSession=viewed?.scan?drawingStore({character:person.id,body:viewed,post,url:media,
    upload:file=>send(file,true),updated:drawingsUpdated}):null
  controls=shape?wireSliders(shape,find(person.bodies,shape.dataset.id).scan.keys,changeCount):null
  document.title=$('app').querySelector('h1')?.textContent+' · Outfit Atelier'
  if($('mesh')){
    const canvas=$('mesh'),signal=controller.signal
    mount(canvas,canvas.dataset.id,signal,drawingSession).then(()=>{
      if(!signal.aborted && $('loading')){
        $('loading').hidden=true
        if($('apply')&&!$('apply').disabled)changeCount()
      }
    }).catch(e=>{if(!signal.aborted && $('loading'))$('loading').textContent=e.message})
  }
  changed=false
}
function modal(title,html,large=false) {
  const d=$('dialog')
  d.className=large?'large':''
  d.innerHTML=`<div class="dialog-head"><h2 id="dialog-title">${esc(title)}</h2>${action('close',icon('close',20),'','quiet','aria-label="閉じる"')}</div><div class="dialog-body">${html}</div>`
  if(!d.open)d.showModal()
}
function choose(){
  const chars=state.characters.filter(c=>!c.archived)
  const archive=state.characters.filter(c=>c.archived)
  modal('キャラクター',tiles(chars,c=>`<div class="person">${action('person',`<span class="initial">${esc([...c.name][0])}</span><span>${esc(c.name)}<small>衣装 ${c.looks.length} 着　·　依頼 ${c.jobs.filter(active).length} 件</small></span>`,'','person-item','data-id="'+c.id+'"')}
    ${action('profile','編集','','quiet','data-id="'+c.id+'"')}</div>`)+
    action('register','キャラ登録','plus','outline wide')+
    (archive.length?fold('アーカイブしたキャラ',tiles(archive,c=>`<div class="person"><b>${esc(c.name)}</b>${action('restore','戻す','turn','quiet',`data-id="${c.id}"`)}</div>`)):''))
}
function help(){
  modal('制作の進め方',`<ol class="steps-help">
    <li><strong>キャラを登録</strong><p>名前を決め、使う素体を選びます。「素体を追加」で手持ちのモデルに名前を付けると、次回も一覧から選べます。「今回だけ使う」では一覧に残りません。</p></li>
    <li><strong>ボディを調整</strong><p>「正面画像」「側面画像」で下絵を重ねられます。ドラッグと「大きさ」で位置を合わせ、体型を調整して別の版に保存します。画像と配置はこの制作室にボディの版ごとに自動保存されます。「下絵に合わせて自動調整を依頼」で、そのままAIへの依頼を作れます。</p></li>
    <li><strong>新規衣装を作成</strong><p>テキストか画像を選び、「依頼を作成」を押します。表示された依頼文をコピーして、このフォルダーを開いたCodexかClaude Codeのチャットに送ります。</p></li>
    <li><strong>仕上がりを確認</strong><p>前後左右を見て、採用か再調整を選びます。「衣装の調整」では手持ちの服や過去の版を選ぶこともできます。</p></li>
  </ol>${note('次回も同じフォルダーをCodexかClaude Codeで開き「衣装制作を始めて」と伝えます。個人データは atelier-data に残ります。配布や共有の対象から外してください。')}`)
}
function example(){
  modal('制作事例　プリーツドレス',`<p>青緑の生地に金の縁取りを加えた、マネキン用のドレスです。キャラ登録画面の「サンプルを開く」から、体型を変えてドレスを合わせ直せます。</p>
    <img class="detail-photo" data-go="zoom" src="/sample.webp" alt="青緑のプリーツドレスを着せたマネキン">`)
}

function updateFiles(el){
  const input=el.closest('.upload')
  const list=Array.from(el.files)
  if(el.id==='up-model'){
    delete el.dataset.upload
    $('add-base').querySelector('.base-error').hidden=true
  }
  const invalid=list.some(f=>!el.accept.split(',').includes('.'+f.name.split('.').at(-1).toLowerCase()))
  if((el.multiple&&list.length>6)||invalid){
    el.value=''
    toast(invalid?'対応している形式を選んでください。':'参考画像は6枚まで選べます。',true)
    input.querySelector('.files').innerHTML=''
    return
  }
  input.querySelector('.files').innerHTML=tiles(list,(f,i)=>{
    const image=el.multiple?URL.createObjectURL(f):null
    if(image)objectUrls.push(image)
    return `<div class="file">${image?`<img src="${image}" alt="">`:icon('box')}
    <span>${esc(f.name)}</span><small>${size(f)}</small>${action('remove',icon('close',15),'','quiet',`aria-label="ファイルを外す" data-id="${i}"`)}</div>`
  })
}
async function send(file,background=false){
  if(!file||!file.name)return
  if(!file.size)throw Error('空のファイルは登録できません。')
  if(!background)$('busy').querySelector('b').textContent=file.name+' を保存中'
  return (await api('upload',file,{'x-filename':encodeURIComponent(file.name)})).id
}
async function revise(form,fields){
  const j=find(person.jobs,detail)
  const refs=[]
  for(const f of fields.getAll('refs'))if(f.name)refs.push(await send(f))
  return post('queue',{kind:j.kind,name:j.name,body:j.body,look:j.look,version:j.version,redo:j.id,note:fields.get('note'),refs})
}
function changes(){
  return controls?.changes()||{}
}
function changeCount(){
  const values=changes()
  const body=find(person.bodies,$('shape').dataset.id)
  const count=Object.keys(values).length
  const waiting=body.scan.keys.filter(k=>Object.hasOwn(values,k.id)&&!k.live).length
  $('mesh')?.dispatchEvent(new CustomEvent('adjust',{detail:values}))
  $('apply').disabled=!count
  $('pending').textContent=count?`${count}項目を変更中。`+(waiting?`うち${waiting}項目は保存後に3Dに反映します。`:'3Dで確認して、別の版に保存できます。'):'変更した値は別の版に保存できます。'
  changed=!!count
}
async function importSettings(f){
  if(!f||!controls)return
  const count=await controls.load(f)
  toast(count?`名前と範囲が合う ${count} 項目を読み込みました。`:'一致する項目がありません。項目名と数値をタブで区切った設定を選んでください。',!count)
}
async function doSubmit(form){
  const f=new FormData(form)
  const data=Object.fromEntries(f)
  const id=form.id
  let res
  if(id==='match-drawings'){
    drawingSession?.check()
    const opts={body:form.dataset.id,drawingRevision:Number(form.dataset.revision),matchDrawings:true,note:data.note}
    const values=changes()
    const button=form.querySelector('[type=submit]')
    button.disabled=true
    button.textContent='依頼を作成中…'
    try{
      res=Object.keys(values).length
        ?await post('shape',{...opts,label:$('shape').elements.label.value,changes:values})
        :await post('queue',{...opts,kind:'body'})
      $('dialog').close()
    }finally{
      button.disabled=false
      button.textContent='もう一度試す'
    }
  }else if(id==='add-base'){
    const button=form.querySelector('[type=submit]'),label=button.innerHTML
    const model=form.elements.model
    const name=data.label.trim()
    if(!name)throw Error('表示名を入力してください。')
    if((state.savedBases||[]).some(b=>b.label.normalize('NFKC').toLowerCase()===name.normalize('NFKC').toLowerCase()))
      throw Error('同じ名前の素体があります。別の表示名を入力してください。')
    form.querySelector('.base-error').hidden=true
    button.textContent='追加中…'
    const controls=all('input,button',$('dialog'))
    for(const el of controls)el.disabled=true
    try{
      const upload=model.dataset.upload||await send(data.model)
      model.dataset.upload=upload
      const base=await post('addBase',{name,file:upload})
      await fetchState()
      $('dialog').close()
      drawBases(base.id)
      $('base-hint').textContent='追加した素体を選択しました。'
    }finally{
      for(const el of controls)el.disabled=false
      button.innerHTML=label
    }
    return
  }else if(id==='profile'){
    await post('profile',data)
    $('dialog').close()
    await fetchState();changed=false;render();return
  }else if(id==='register'){
    const source=data.bundled?{bundled:data.bundled}:{file:await send(data.file)}
    res=await post('register',{...source,name:data.name,memo:data.memo})
    if(data.scan){
      $('busy').querySelector('b').textContent='体型の項目と3Dを読み込み中'
      try{await post('scan',res)}
      catch(e){toast('登録しました。'+e.message,true)}
    }
  }else if(id==='shape'){
    drawingSession?.check()
    const opts={body:form.dataset.id,label:data.label,changes:changes(),drawingRevision:drawingSession?.revision}
    if(!Object.keys(opts.changes).length)throw Error('変更する値を選んでください。')
    res=await post('shape',opts)
    toast('調整版を保存しました。確認後に「この体型を使う」を押してください。')
  }else if(id==='revise')res=await revise(form,f)
  else{
    const image=id==='new'&&!$('image-area').hidden
    const kind=id==='new'?(image?'image':'text'):id==='edit'?'edit':'body'
    const refs=[]
    if(id!=='new'||image)for(const file of f.getAll('refs'))if(file.name)refs.push(await send(file))
    if(id==='import'){
      res=await post('import',{name:data.name,body:data.body,worn:!!data.worn,note:data.note,file:await send(data.file),refs})
    }else{
      res=await post('queue',{kind,name:data.name,note:data.note,refs,extra:await send(data.extra),
        body:form.dataset.body||form.dataset.id||data.body,look:form.dataset.look,version:form.dataset.version})
    }
  }
  await fetchState()
  changed=false
  if(res.job)go('job',res.job,'',res.character)
  else if(res.look)go('edit',res.look,'',res.character)
  else go('body',res.body,'',res.character)
}

async function onAction(button) {
  const key=button.dataset.go,id=button.dataset.id
  const d=$('dialog')
  const j=screen==='job'?find(person.jobs,detail):null
  switch(key){
    case 'home':go(person?'closet':'register');return
    case 'close':d.close();return
    case 'help':help();return
    case 'example':example();return
    case 'choose':choose();return
    case 'person':d.close();go('closet','','',id);return
    case 'register':await fetchState();d.close();go('register');return
    case 'useKit':case 'useOwn':showBaseMode(key==='useOwn');return
    case 'addBase':addBaseDialog();return
    case 'forgetBase':{
      const item=find(state.savedBases,id)
      if(!item||!confirm('「'+item.label+'」を素体一覧から外しますか？ 登録済みのキャラと元ファイルは残ります。'))return
      const stamp=new FormData($('register')).get('bundled')
      const keep=baseList().find(b=>b.stamp===stamp)
      const own=$('kit-choice').disabled
      await task('一覧を更新中',async()=>{
        await post('forgetBase',{id})
        await fetchState()
        drawBases(keep?.id,own)
        $('base-hint').textContent='素体一覧から外しました。'
      })
      return
    }
    case 'profile':{
      const c=find(state.characters,id)
      modal('キャラの編集',`<form id="profile"><input type="hidden" name="character" value="${id}">
       ${field('キャラクター名',input('name','名前',c.name,64))}${field('キャラのメモ',memo('memo','素材や体型の注意など',c.memo,false,4,1600),true)}
       <div class="end">${action('archive','アーカイブ','tray','quiet','data-id="'+id+'"')}${submit('保存')}</div></form>`)
      return
    }
    case 'reload':location.reload();return
    case 'fromText':case 'fromImage':{
      const im=key==='fromImage'
      $('image-area').hidden=!im
      history.replaceState({},'','#'+person.id+'/new'+(im?'/image':''))
      $('up-refs').required=im
      const note=$('new').elements.note
      note.required=!im
      note.placeholder=im?'例　形は正面図、金具は拡大図を優先して。':'例　紺色のワンピース。白い襟に金の星を刺繍して。'
      $('design-label').innerHTML=im?'画像への補足<small>任意</small>':'どんな衣装にしますか？'
      for(const b of all('.segment button'))b.classList.toggle('chosen',b===button)
      return
    }
    case 'matchDrawings':showMatchDialog();return
    case 'bodyTab':case 'keyTab':
      $('body-request').hidden=key==='keyTab'
      $('shape').hidden=key==='bodyTab'
      for(const b of all('.segment button'))b.classList.toggle('chosen',b===button)
      return
    case 'remove':{
      const inp=button.closest('.upload').querySelector('input')
      const dt=new DataTransfer()
      Array.from(inp.files).forEach((f,i)=>{if(i!==+id)dt.items.add(f)})
      inp.files=dt.files
      updateFiles(inp);if(!inp.closest('dialog'))changed=true;return
    }
    case 'loadSettings':$('settings').click();return
    case 'saveSettings':{
      const form=$('shape')
      if(!form.reportValidity())return
      const b=find(person.bodies,form.dataset.id)
      const values=changes()
      downloadSettings(b.scan.keys,values,`Body-settings${baseSuffix(b.base)}.txt`)
      return
    }
    case 'resetKeys':controls.reset();return
    case 'portable':{
      if($('shape')&&!$('shape').reportValidity())return
      return task('3Dプレビューを書き出し中',async()=>{
        const response=await fetch('/api/portable',{method:'POST',headers:{'x-atelier':t(),'Content-Type':'application/json'},
          body:JSON.stringify({character:person.id,body:id,changes:changes()})})
        if(!response.ok)throw Error((await response.json()).error||'プレビューを作成できませんでした。')
        const a=document.createElement('a')
        a.href=URL.createObjectURL(await response.blob())
        a.download='Body-preview'+baseSuffix(find(person.bodies,id).base)+'.html'
        a.click()
        setTimeout(()=>URL.revokeObjectURL(a.href),60000)
        toast('HTMLに3Dの形状と設定を含めました。')
      })
    }
    case 'angle':{
      $('cur-pic').src=button.dataset.src
      for(const b of all('.shot-toolbar [data-go=angle]'))b.setAttribute('aria-pressed',b===button)
      if($('prev-pic')){
        if(button.dataset.old)$('prev-pic').querySelector('img').src=button.dataset.old
        else if(!$('prev-pic').hidden)$('compare').click()
        $('compare').disabled=!button.dataset.old
      }
      return
    }
    case 'compare':
      $('prev-pic').hidden=!$('prev-pic').hidden
      $('cur-label').hidden=$('prev-pic').hidden
      button.setAttribute('aria-pressed',!$('prev-pic').hidden)
      return
    case 'zoom':{
      const src=button.dataset.src||button.getAttribute('src')||$('cur-pic').getAttribute('src')
      modal('画像を確認',`<img src="${esc(src)}" alt="拡大画像" class="detail-photo${button.dataset.flip==='true'?' mirrored':''}">`,true)
      return
    }
    case 'copy':{
      const el=$('ticket')
      try{await navigator.clipboard.writeText(el.value);toast('コピーしました。CodexかClaude Codeのチャットに貼り付けてください。')}
      catch{el.select();toast('依頼文を選択しました。コピーして、CodexかClaude Codeに貼り付けてください。')}
      return
    }
    case 'accepted':
      if(j.kind==='body')go('body',j.approved)
      else go('edit',j.approvedLook,j.approved)
      return
    case 'archive':case 'restore':
    case 'accept':case 'reject':case 'cancel':case 'retry':
    case 'selectBody':case 'selectLook':case 'scan':case 'demo':break
    default:go(key,id||'');return
  }
  const confirmText={archive:'このキャラを一覧から外しますか？　アーカイブから戻せます。',cancel:'依頼を中止しますか？　ここまでの記録は残ります。',reject:'この結果を見送りますか？　履歴から確認できます。'}
  drawingSession?.check()
  if(confirmText[key]&&!confirm(confirmText[key]))return
  if(changed&&!confirm('入力中の内容を破棄して続けますか？'))return
  if(d.open)d.close()
  await task(key==='demo'?'マネキンとドレスを準備中':key==='scan'?'Blenderで3Dを読み込み中':'保存中',async()=>{
    let res
    if(['archive','restore'].includes(key))res=await post('archive',{character:id,archived:key==='archive'})
    else if(key==='selectLook')res=await post(key,{look:id,version:button.dataset.version})
    else if(['selectBody','scan'].includes(key))res=await post(key,{body:id})
    else if(key==='demo'){
      const sample=state.characters.find(c=>!c.archived&&c.demo)
      res=sample?{character:sample.id,body:sample.body}:await post('demo')
    }
    else res=await post(key,{job:j.id})
    await fetchState()
    changed=false
    if(key==='archive')go('closet','','',state.characters.find(c=>!c.archived)?.id||null)
    else if(key==='restore')go('closet','','',id)
    else if(key==='selectLook')go('edit',id)
    else if(key==='selectBody')go('body',id)
    else if(key==='demo'||key==='scan')go('body',res.body,'',res.character)
    else if(key==='accept'){
      const approved=find(find(state.characters,res.character).jobs,res.job)
      if(approved.approvedLook)go('edit',approved.approvedLook,approved.approved)
      else go('body',approved.approved)
      toast('採用した版を保存しました。')
    }
    else go('job',res.job)
  })
}

document.addEventListener('click',e=>{
  const b=e.target.closest('[data-go]')
  if(b&&!busy)onAction(b).catch(err=>toast(err.message,true))
})
$('dialog').addEventListener('close',()=>{if(!$('dialog').open&&$('match-drawings'))$('dialog').replaceChildren()})
$('dialog').addEventListener('cancel',e=>{if(busy)e.preventDefault()})
$('dialog').addEventListener('click',e=>{
  if(busy||e.target!==$('dialog'))return
  const r=e.target.getBoundingClientRect()
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)e.target.close()
})
document.addEventListener('submit',e=>{
  e.preventDefault()
  const form=e.target
  task(form.id==='shape'?'Blenderで調整版を作成中':'データを保存中',()=>doSubmit(form))
})
document.addEventListener('input',e=>{
  const el=e.target
  if(!el.closest('#shape')&&el.closest('#app form')&&el.id!=='settings')changed=true
})
document.addEventListener('change',e=>{
  const el=e.target
  if(el.name==='bundled')$('base-hint').textContent='キャラごとにコピーして使います。'
  if(el.id==='body-versions'){
    go('body',el.value)
    if(el.isConnected)el.value=$('body-request').dataset.id
  }
  else if(el.id==='looks')go('edit',el.value)
  else if(el.id==='versions')go('edit',$('looks').value,el.value)
  else if(el.id==='settings'){
    importSettings(el.files[0]).catch(e=>toast(e.message,true))
    el.value=''
  }else if(el.type==='file'&&el.closest('.upload'))updateFiles(el)
})
for(const event of ['dragover','dragleave','drop']){
  document.addEventListener(event,e=>{
    if(!e.dataTransfer.types.includes('Files'))return
    e.preventDefault()
    const zone=e.target.closest('.drop')
    if(!zone||busy)return
    zone.classList.toggle('over',event==='dragover')
    if(event!=='drop')return
    const input=zone.querySelector('input')
    if(!input.multiple&&e.dataTransfer.files.length!==1){toast('ファイルを1つ選んでください。',true);return}
    input.files=e.dataTransfer.files
    updateFiles(input);if(!input.closest('dialog'))changed=true
  })
}
window.addEventListener('beforeunload',e=>{if(changed||busy||drawingSession?.dirty()){e.preventDefault();e.returnValue=''}})
window.addEventListener('popstate',()=>{if(state)render()})
$('help').innerHTML=icon('help')+'使い方'
$('example').innerHTML=icon('gallery')+'制作事例'
let polling=false
async function refresh(){
  if(busy||polling||drawingSession?.dirty()||document.hidden)return
  polling=true
  try{
    const initial=!state
    await fetchState(!initial)
    if(initial)render()
  }catch(e){
    $('connection').textContent='再接続待ち'
    $('connection').classList.add('lost')
    if(!state)$('app').innerHTML=note('起動中の制作室を確認して、画面を再読み込みしてください。',true)
    else if(!$('update'))$('menu').insertAdjacentHTML('afterend',`<aside class="refresh" id="update">接続できません。起動状況を確認してください。${action('reload','再読み込み','turn','text-btn')}</aside>`)
    console.error(e)
  }finally{polling=false}
}
document.addEventListener('visibilitychange',refresh)
refresh()
setInterval(refresh,2400)
