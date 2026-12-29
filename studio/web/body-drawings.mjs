// Read the previous browser-only data without creating a DB or moving it into
// the project until its owner explicitly chooses the destination body version.
async function previousDrawings(character){
  // The store keeps the name of earlier versions. Renaming it would lose those drawings.
  const name='blender-outfit-references'
  if(indexedDB.databases&&!(await indexedDB.databases()).some(db=>db.name===name))return {}
  const db=await new Promise((resolve,reject)=>{
    const open=indexedDB.open(name)
    open.onupgradeneeded=()=>open.transaction.abort()
    open.onerror=()=>reject(open.error)
    open.onsuccess=()=>resolve(open.result)
  })
  try{
    const tx=db.transaction('drawings','readonly')
    const store=tx.objectStore('drawings')
    const reads=['0','-90'].map(angle=>{
      const key=character+':'+angle
      return [store.get(key),store.get(key+':pose')]
    })
    await new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onabort=reject})
    const items={}
    reads.forEach(([file,pose],i)=>{
      if(file.result instanceof File&&pose.result)items[i?'side':'front']={file:file.result,pose:pose.result}
    })
    return items
  }finally{db.close()}
}

// Serialize the two directions together. While a write is pending, keep only
// the newest placement per direction. A nudge never uploads the image again.
export function drawingStore({character,body,upload,post,updated,url}){
  const initial=body.drawings||{}
  const pending=new Map(),uploaded=new WeakMap(),missing=new Set()
  const currentFiles={front:initial.front?.file,side:initial.side?.file}
  let drawings=initial,revision=body.drawingRevision??0,reading=0,saving=false,error
  let status,request,retry,legacy,remove,problem
  const dirty=()=>!!(saving||reading||pending.size)
  function display(){
    if(!status)return
    const has=!!(drawings.front||drawings.side)
    status.textContent=error?'未保存':reading?'下絵を読み込み中…':dirty()?'下絵を保存中…':missing.size?'下絵を読み込めません':
      has?'ボディ v'+body.no+' に保存済み':'画像と配置をこの版に自動保存'
    status.dataset.saved=String(has&&!dirty()&&!missing.size)
    request.disabled=!has||dirty()||!!missing.size
    retry.hidden=!error
    retry.textContent=error?.status===409?'最新の内容を表示':'保存を再試行'
    remove.hidden=!missing.size
    if(missing.size)remove.textContent=(missing.has('front')?'正面':'側面')+'を外す'
    problem.hidden=!error
    problem.textContent=error?'下絵を保存できませんでした。'+error.message:''
    if(dirty()||has||revision)legacy.hidden=true
  }
  async function drain(){
    if(saving)return
    saving=true
    error=null
    display()
    try{
      while(pending.size){
        const [direction,item]=pending.entries().next().value
        const {file,pose}=item
        const change={character,body:body.id,direction,pose,drawingRevision:revision}
        if(!file)change.file=null
        else if(file!==currentFiles[direction]){
          if(!uploaded.has(file))uploaded.set(file,await upload(file))
          change.file=uploaded.get(file)
        }
        const result=await post('saveDrawing',change)
        currentFiles[direction]=file
        revision=result.drawingRevision
        drawings=result.drawings
        if(pending.get(direction)===item)pending.delete(direction)
        updated(result)
      }
    }catch(e){error=e}
    finally{saving=false;display()}
  }
  function save(direction,file,pose){
    missing.delete(direction)
    pending.set(direction,{file,pose:pose&&{...pose}})
    drain()
  }
  function bind(panel,restore,signal){
    panel.insertAdjacentHTML('beforeend',`
      <div class="ref-save">
        <span role="status"></span>
        <button type="button" data-retry hidden>保存を再試行</button>
        <button type="button" data-missing hidden></button>
        <button type="button" data-go="matchDrawings" aria-haspopup="dialog" disabled>下絵に合わせて自動調整を依頼</button>
      </div>
      <div class="ref-error" role="alert" data-problem hidden></div>
      <button type="button" class="ref-legacy" hidden>以前の下絵を引き継ぐ</button>`)
    const get=selector=>panel.querySelector(selector)
    status=get('.ref-save span')
    request=get('[data-go="matchDrawings"]')
    problem=get('[data-problem]')
    retry=get('[data-retry]')
    // beforeunload also protects slider edits if the user chooses to reload.
    retry.onclick=()=>error?.status===409?location.reload():drain()
    remove=get('[data-missing]')
    remove.onclick=()=>save(missing.has('front')?'front':'side',null,null)
    legacy=get('.ref-legacy')
    display()
    if(!body.drawings)previousDrawings(character).then(items=>{
      if(signal.aborted||dirty()||revision||!Object.keys(items).length)return
      legacy.hidden=false
      legacy.onclick=()=>{
        if(dirty()||revision)return
        const names=[items.front&&'正面',items.side&&'側面'].filter(Boolean).join('・')
        if(!confirm('このブラウザーに残る'+names+'の下絵と配置を、制作室のボディ v'+body.no+' に保存しますか？'))return
        legacy.hidden=true
        restore(items)
      }
    }).catch(()=>{}) // The studio also works when browser storage is disabled.
  }
  return {initial,url,save,bind,dirty,
    get revision(){return revision},
    get drawings(){return drawings},
    reading(delta){reading+=delta;display()},
    unavailable(key){missing.add(key);display()},
    check(){
      if(error)throw Error('下絵が未保存です。'+error.message)
      if(dirty())throw Error('下絵の保存が終わるまでお待ちください。')
    }
  }
}
