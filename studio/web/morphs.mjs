// Browser and portable viewer share this pure geometry evaluator. No Blender expression is executed.
const fail=()=>{throw Error('体型データの再読込が必要です。')}
const check=condition=>{if(!condition)fail()}
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v))
const unary={neg:a=>-a,abs:Math.abs,sqrt:Math.sqrt,exp:Math.exp,floor:Math.floor,ceil:Math.ceil,
  sin:Math.sin,cos:Math.cos,tan:Math.tan}
const binary={'+':(a,b)=>a+b,'-':(a,b)=>a-b,'*':(a,b)=>a*b,'/':(a,b)=>a/b,pow:Math.pow}

// Compile only the finite arithmetic vocabulary emitted by morphs.py.
function operator(expr,depth=0){
  if(Number.isFinite(expr))return ()=>expr
  check(Array.isArray(expr)&&depth<48&&expr.length<=65)
  const [op,...parts]=expr
  check(typeof op==='string')
  if(op==='key'){
    const id=parts[0]
    check(Number.isSafeInteger(id)&&id>=0)
    return weights=>weights[id]
  }
  const args=parts.map(n=>operator(n,depth+1))
  const [a,b,c]=args
  if(Object.hasOwn(unary,op)&&args.length===1){
    const fn=unary[op]
    return w=>fn(a(w))
  }
  if(Object.hasOwn(binary,op)&&args.length===2){
    const fn=binary[op]
    return w=>fn(a(w),b(w))
  }
  if(op==='clamp'&&(args.length===1||args.length===3))return w=>clamp(a(w),b?b(w):0,c?c(w):1)
  check(['min','max','sum','average'].includes(op)&&args.length)
  if(args.length===1)return a
  const fn=op==='min'?Math.min:op==='max'?Math.max:binary['+']
  const divisor=op==='average'?args.length:1
  return w=>{
    let n=a(w)
    for(let i=1;i<args.length;++i)n=fn(n,args[i](w))
    return n/divisor
  }
}

const bezier=(a,b,c,d,t)=>{
  const u=1-t
  return u*u*(u*a+3*t*b)+t*t*(3*u*c+t*d)
}
function curveMap(curve){
  if(!curve)return x=>x
  const points=curve.points
  check(Array.isArray(points)&&points.length>0&&points.length<=4096)
  for(let i=0;i<points.length;i++){
    const row=points[i]
    check(row.length===7&&row.slice(0,6).every(Number.isFinite)&&(!i||row[0]>points[i-1][0]))
    check(['BEZIER','LINEAR','CONSTANT'].includes(row[6]))
  }
  const last=points.length-1
  function outside(x,right){
    const p=points[right?last:0]
    if(!curve.linear||p[6]==='CONSTANT')return p[1]
    const q=points[right?last-1:1]
    const [a,b]=p[6]==='LINEAR'?(q||p):right?[p[4],p[5]]:[p[2],p[3]]
    return a===p[0]?p[1]:p[1]+(x-p[0])*(b-p[1])/(a-p[0])
  }
  return x=>{
    if(x<=points[0][0])return outside(x,false)
    if(x>=points[last][0])return outside(x,true)
    let lo=0,hi=last
    while(hi-lo>1){
      const mid=(hi+lo)>>1
      if(x>=points[mid][0])lo=mid
      else hi=mid
    }
    const left=points[lo],right=points[hi]
    if(x===left[0]||left[6]==='CONSTANT')return left[1]
    const span=right[0]-left[0]
    if(left[6]==='LINEAR')return left[1]+(right[1]-left[1])*((x-left[0])/span)
    // Solve cubic time as well as value. A normalized frame fraction alone is wrong for free handles.
    let ax=left[4],ay=left[5],bx=right[2],by=right[3]
    const widths=Math.abs(ax-left[0])+Math.abs(right[0]-bx)
    if(widths>span){
      const ratio=span/widths
      ax=left[0]+(ax-left[0])*ratio;ay=left[1]+(ay-left[1])*ratio
      bx=right[0]+(bx-right[0])*ratio;by=right[1]+(by-right[1])*ratio
    }
    let a=0,b=1
    for(let i=0;i<28;i++){
      const t=(a+b)*.5
      if(bezier(left[0],ax,bx,right[0],t)<x)a=t
      else b=t
    }
    return bezier(left[1],ay,by,right[1],(a+b)*.5)
  }
}

function weightsFor(plan){
  const defaults=plan.values
  const rules=plan.rules.map(node=>{
    const {id,inputs,low,high}=node
    check(Number.isSafeInteger(id)&&id>=0&&Number.isFinite(defaults[id])&&Number.isFinite(low)&&Number.isFinite(high))
    check(Array.isArray(inputs)&&inputs.every(i=>Number.isSafeInteger(i)&&Number.isFinite(defaults[i])))
    return {id,inputs,low,high,calc:operator(node.expr),map:curveMap(node.curve)}
  })
  return values=>{
    const weights=Object.assign(Object.create(null),defaults,values)
    for(const {id,inputs,low,high,calc,map} of rules){
      // Preserve exact evaluated weights for untouched paths, also after saving a non-neutral pose.
      if(inputs.every(i=>weights[i]===defaults[i]))continue
      const result=map(Math.fround(calc(weights)))
      weights[id]=Math.fround(clamp(Number.isFinite(result)?result:0,low,high))
    }
    return weights
  }
}

export function decodeGeometry(raw){
  check(raw instanceof ArrayBuffer&&raw.byteLength>=12)
  const head=new DataView(raw)
  const version=head.getUint32(0),count=head.getUint32(4,true),tris=head.getUint32(8,true)
  let offset=12+count*12+tris*12
  check([0x424f5631,0x424f5632,0x424f5633].includes(version)&&offset<=raw.byteLength&&count&&tris)
  const base=new Float32Array(raw,12,count*3),faces=new Uint32Array(raw,12+base.byteLength,tris*3)
  let evaluate=values=>values
  if(version===0x424f5633){
    const bytes=head.getUint32(offset,true)
    offset+=4
    check(bytes%4===0&&offset+bytes<=raw.byteLength)
    const plan=JSON.parse(new TextDecoder().decode(new Uint8Array(raw,offset,bytes)))
    evaluate=weightsFor(plan)
    offset+=bytes
  }
  const blocks=[]
  while(version!==0x424f5631&&offset+12<=raw.byteLength){
    const key=head.getUint32(offset,true),n=head.getUint32(offset+4,true),initial=head.getFloat32(offset+8,true)
    offset+=12
    check(offset+16*n<=raw.byteLength&&n<=count&&Number.isFinite(initial))
    const ids=new Uint32Array(raw,offset,n)
    const delta=new Float32Array(raw,offset+4*n,3*n)
    for(let i=0;i<n;i++)check(ids[i]<count)
    blocks.push({key,initial,ids,delta})
    offset+=16*n
  }
  check(offset===raw.byteLength)
  const sums=blocks.length?new Float64Array(base.length):null
  const positions=blocks.length?base.slice():base
  function deform(values){
    if(!sums)return base
    const weights=evaluate(values)
    sums.set(base)
    for(const {key,initial,ids,delta} of blocks){
      const value=weights[key]
      if(!Number.isFinite(value)||value===initial)continue
      const k=value-initial
      for(let i=0,j=0;i<ids.length;i++,j+=3){
        const v=ids[i]*3
        sums[v]+=k*delta[j]
        sums[v+1]+=k*delta[j+1]
        sums[v+2]+=k*delta[j+2]
      }
    }
    positions.set(sums)
    return positions
  }
  return {base,faces,deform,dynamic:!!sums}
}
