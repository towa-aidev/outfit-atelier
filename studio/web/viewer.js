// A read-only preview of the geometry evaluated by Blender, Z-up in world space.
import {decodeGeometry} from './morphs.mjs'
import {mountReferences} from './references.mjs'

function normals(p,f,n) {
  n.fill(0)
  for(let t=0; t<f.length; t+=3){
    const i=f[t]*3, j=f[t+1]*3, k=f[t+2]*3
    const x=p[j]-p[i], y=p[j+1]-p[i+1], z=p[j+2]-p[i+2]
    const a=p[k]-p[i], b=p[k+1]-p[i+1], c=p[k+2]-p[i+2]
    const u=y*c-z*b, v=z*a-x*c, w=x*b-y*a
    n[i]+=u;n[i+1]+=v;n[i+2]+=w
    n[j]+=u;n[j+1]+=v;n[j+2]+=w
    n[k]+=u;n[k+1]+=v;n[k+2]+=w
  }
  for(let i=0;i<n.length;i+=3){
    const r=1/(Math.sqrt(n[i]*n[i]+n[i+1]*n[i+1]+n[i+2]*n[i+2])||1)
    n[i]*=r;n[i+1]*=r;n[i+2]*=r
  }
  return n
}
export async function mount(canvas,id,signal,drawings){
  let raw=id
  if(!(raw instanceof ArrayBuffer)){
    const response=await fetch('/media/'+id,{signal})
    if(!response.ok)throw Error('表示データを読み取れませんでした。')
    raw=await response.arrayBuffer()
  }
  if(signal.aborted)return
  const {base:p,faces:f,deform,dynamic}=decodeGeometry(raw)
  const normalBuffer=new Float32Array(p.length)
  const gl=canvas.getContext('webgl2',{antialias:true,alpha:true})
  if(!gl)throw Error('この環境では3D表示を利用できません。WebGL 2を使えるブラウザーで開いてください。')
  const lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x)
  for(let i=0;i<p.length;i++){
    lo[i%3]=Math.min(lo[i%3],p[i])
    hi[i%3]=Math.max(hi[i%3],p[i])
  }
  const center=lo.map((v,i)=>(v+hi[i])*.5), size=hi.map((v,i)=>v-lo[i])
  const depth=Math.hypot(...size)||1
  const program=gl.createProgram()
  function shader(type,source){
    const sh=gl.createShader(type)
    gl.shaderSource(sh,source)
    gl.compileShader(sh)
    if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS)){
      console.error(gl.getShaderInfoLog(sh))
      throw Error('3D表示を準備できませんでした。')
    }
    gl.attachShader(program,sh);gl.deleteShader(sh)
  }
  shader(gl.VERTEX_SHADER,`#version 300 es
    layout(location=0) in vec3 point;
    layout(location=1) in vec3 normal;
    uniform vec3 center, scale;
    uniform vec2 pan;
    uniform mat3 turn;
    out vec3 N;
    void main(){
      vec3 x=(turn*(point-center))*scale;
      gl_Position=vec4(x.xy+pan,x.z,1.);
      N=turn*normal;
    }`)
  shader(gl.FRAGMENT_SHADER,`#version 300 es
    precision highp float;
    in vec3 N;
    out vec4 color;
    void main(){
      vec3 n=normalize(N);
      n.z=-n.z;
      if(!gl_FrontFacing)n=-n;
      float k=clamp(dot(n,normalize(vec3(-.52,.72, .87)))*.53+.47,0.,1.);
      float rim=pow(1.-max(0.,n.z),3.);
      float r=.20*pow(max(0.,dot(n,normalize(vec3(.8,.27,-.18)))),3.);
      vec3 shade=mix(vec3(.36,.25,.45),vec3(1.,.962,.965),pow(k,1.25));
      color=vec4(shade+vec3(1.,.62,.82)*r-vec3(.03,.09,.05)*rim,1.);
    }`)
  gl.linkProgram(program)
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error('3D表示の準備に失敗しました。')
  gl.useProgram(program)
  const buffers=[]
  for(const [i,arr] of [p,normals(p,f,normalBuffer),f].entries()){
    const buffer=gl.createBuffer()
    buffers.push(buffer)
    const target=i===2?gl.ELEMENT_ARRAY_BUFFER:gl.ARRAY_BUFFER
    gl.bindBuffer(target,buffer);gl.bufferData(target,arr,i!==2&&dynamic?gl.DYNAMIC_DRAW:gl.STATIC_DRAW)
    if(i!==2){gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,3,gl.FLOAT,false,0,0)}
  }
  const u=Object.fromEntries(['pan','turn','center','scale'].map(k=>[k,gl.getUniformLocation(program,k)]))
  gl.enable(gl.DEPTH_TEST)
  let yaw=-.33, pitch=.04, zoom=1, pan=[0,0],drag=null,gesture=null,frame
  let region='full',original=false,latest={}
  let pending=null
  function applyKeys(values){
    if(!dynamic)return
    const vertices=deform(values)
    for(const [index,array] of [vertices,normals(vertices,f,normalBuffer)].entries()){
      gl.bindBuffer(gl.ARRAY_BUFFER,buffers[index])
      gl.bufferSubData(gl.ARRAY_BUFFER,0,array)
    }
  }
  function draw(){
    frame=0
    if(signal.aborted)return
    if(pending){applyKeys(pending);pending=null}
    const ratio=Math.min(2,window.devicePixelRatio||1)
    // Use fractional CSS pixels for both projections. Round only the GPU backing store.
    const box=canvas.getBoundingClientRect()
    const w=Math.max(1,box.width),h=Math.max(1,box.height)
    const pixelsX=Math.round(w*ratio),pixelsY=Math.round(h*ratio)
    if(canvas.width!==pixelsX||canvas.height!==pixelsY){canvas.width=pixelsX;canvas.height=pixelsY}
    gl.viewport(0,0,pixelsX,pixelsY)
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
    const ca=Math.cos(yaw),sa=Math.sin(yaw),cp=Math.cos(pitch),sp=Math.sin(pitch)
    const upper=region==='upper'
    const fit=(upper?Math.min(w/(depth*.45),h/(size[2]||depth)*1.92):
      Math.min(w/(Math.hypot(size[0],size[1])||depth),h/(size[2]||depth)))*.87*zoom
    const centerZ=center[2]+(upper?size[2]*.245:0)
    gl.uniform3f(u.center,center[0],center[1],centerZ)
    gl.uniformMatrix3fv(u.turn,false,[ca,sa*sp,sa*cp,-sa,ca*sp,ca*cp,0,cp,-sp])
    gl.uniform3f(u.scale,fit*2/w,fit*2/h,1/depth)
    gl.uniform2fv(u.pan,pan)
    gl.drawElements(gl.TRIANGLES,f.length,gl.UNSIGNED_INT,0)
    references?.draw({fit,w,h,pan,centerZ})
  }
  const schedule=()=>{if(!frame)frame=requestAnimationFrame(draw)}
  const views=canvas.parentNode.querySelectorAll('[data-camera]')
  const regions=canvas.parentNode.querySelectorAll('[data-region]')
  const compare=canvas.parentNode.querySelector('[data-compare]')
  function showInput(before){
    original=before
    pending=original?{}:latest
    if(compare){
      compare.setAttribute('aria-pressed',String(before))
      compare.textContent=before?'調整後に戻る':'変更前を見る'
      compare.disabled=!Object.keys(latest).length
    }
    schedule()
  }
  canvas.addEventListener('adjust',e=>{latest=e.detail;showInput(false)},{signal})
  compare?.addEventListener('click',()=>showInput(!original),{signal})
  function focus(value){
    region=value;zoom=1;pan=[0,0]
    for(const b of regions)b.setAttribute('aria-pressed',String(b.dataset.region===value))
    schedule()
  }
  for(const b of regions)b.addEventListener('click',()=>focus(b.dataset.region),{signal})
  const opts={signal,passive:false}
  const zoomTo=value=>{zoom=Math.min(10,Math.max(.35,value));schedule()}
  let camera
  function markCamera(value){
    if(camera===value)return
    camera=value
    for(const b of views)b.setAttribute('aria-pressed',String(b.dataset.camera===value))
    references?.setView(value)
  }
  function selectCamera(value){
    if(value==='reset'){
      yaw=-.33;pitch=.04;focus('full')
      markCamera(null)
    }else{
      yaw=Number(value)*Math.PI/180;pitch=0
      markCamera(value)
    }
    schedule()
  }
  const panel=canvas.closest('.model,.viewport')?.querySelector('.references')
  const references=panel&&mountReferences({panel,canvas,signal,center,height:size[2]||depth,selectCamera,schedule,drawings})
  canvas.addEventListener('pointerdown',e=>{
    if(!e.isPrimary)return
    canvas.setPointerCapture(e.pointerId); drag=[e.clientX,e.clientY]
  },opts)
  canvas.addEventListener('pointermove',e=>{
    if(!drag||!e.isPrimary)return
    const dx=e.clientX-drag[0],dy=e.clientY-drag[1]
    if(!dx&&!dy)return
    drag=[e.clientX,e.clientY]
    if(e.shiftKey){
      const box=canvas.getBoundingClientRect()
      pan[0]+=2*dx/box.width;pan[1]-=2*dy/box.height
    }
    else if(!references?.move(dx,dy)){
      yaw+=dx*.01;pitch=Math.min(1.48,Math.max(-1.48,pitch+dy*.01))
      markCamera(null)
    }
    schedule()
  },opts)
  function endDrag(){
    drag=null
    references?.endMove()
  }
  for(const type of ['pointerup','lostpointercapture','pointercancel'])canvas.addEventListener(type,endDrag,opts)
  // On a touch screen a second finger always moves the camera, never the drawing.
  let pinch=null
  function touchPair([a,b]){
    const box=canvas.getBoundingClientRect()
    return {x:(a.clientX+b.clientX-2*box.left)/box.width-1,
      y:1-(a.clientY+b.clientY-2*box.top)/box.height,
      distance:Math.max(1,Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY))}
  }
  canvas.addEventListener('touchstart',e=>{
    if(e.targetTouches.length!==2)return
    e.preventDefault();endDrag()
    pinch={...touchPair(e.targetTouches),zoom,pan}
  },opts)
  canvas.addEventListener('touchmove',e=>{
    if(!pinch||e.targetTouches.length!==2)return
    e.preventDefault()
    const {x,y,distance}=touchPair(e.targetTouches)
    zoomTo(pinch.zoom*distance/pinch.distance)
    pan=[x+(pinch.pan[0]-pinch.x)*zoom/pinch.zoom,y+(pinch.pan[1]-pinch.y)*zoom/pinch.zoom]
  },opts)
  for(const type of ['touchend','touchcancel'])canvas.addEventListener(type,()=>pinch=null,opts)
  canvas.addEventListener('wheel',e=>{e.preventDefault();if(gesture===null)zoomTo(zoom*Math.exp(-e.deltaY*(e.ctrlKey?.008:.0017)))},opts)
  canvas.addEventListener('gesturestart',e=>{e.preventDefault();gesture=zoom;endDrag()},opts)
  canvas.addEventListener('gesturechange',e=>{e.preventDefault();if(gesture&&!pinch)zoomTo(gesture*e.scale)},opts)
  canvas.addEventListener('gestureend',e=>{e.preventDefault();gesture=null},opts)
  canvas.addEventListener('keydown',e=>{
    if(e.key==='0')selectCamera('reset')
    if(e.key==='+'||e.key==='=')zoomTo(zoom*1.2)
    if(e.key==='-')zoomTo(zoom/1.2)
    const step=e.shiftKey?10:1
    const dx=e.key==='ArrowLeft'?-step:e.key==='ArrowRight'?step:0
    const dy=e.key==='ArrowUp'?-step:e.key==='ArrowDown'?step:0
    if((dx||dy)&&references?.move(dx,dy)){
      e.preventDefault();references.endMove();schedule()
    }else if(dx){
      e.preventDefault();yaw+=Math.sign(dx)*.16;markCamera(null);schedule()
    }
  },opts)
  for(const b of views)b.addEventListener('click',()=>selectCamera(b.dataset.camera),opts)
  const observer=new ResizeObserver(schedule)
  observer.observe(canvas)
  signal.addEventListener('abort',()=>{
    observer.disconnect()
    cancelAnimationFrame(frame)
    for(const b of buffers)gl.deleteBuffer(b)
    gl.deleteProgram(program)
    gl.getExtension('WEBGL_lose_context')?.loseContext()
  },{once:true})
  draw()
}
