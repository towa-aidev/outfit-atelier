// Run in a new output directory. No external avatar or service required.
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
import {findBlender,runBlender} from '../studio/blender.mjs'
import {decodeGeometry} from '../studio/web/morphs.mjs'
import {readSettings,writeSettings,sliderFields,baseSuffix} from '../studio/web/sliders.mjs'

const arg=process.argv[2]
assert(arg,'Use node tests/drivers.mjs <new-directory>')
const dest=path.resolve(arg)
assert(!fs.existsSync(dest),'Choose an unused output directory')
fs.mkdirSync(dest,{recursive:true})
await runBlender(findBlender(),fileURLToPath(new URL('./drivers.py',import.meta.url)),[dest],dest)
const {scan,cases}=JSON.parse(fs.readFileSync(path.join(dest,'expected.json'),'utf8'))
const buf=fs.readFileSync(path.join(dest,'view.bin'))
assert.equal(buf.toString('ascii',0,4),'BOV3')
const raw=buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.length)
const {base,deform,dynamic}=decodeGeometry(raw)
assert(dynamic)
assert.equal(scan.driverCount,3)
assert.equal(scan.keys.length,4)
assert.deepEqual(scan.keys.map(k=>!!k.live),[true,true,true,false])
assert.deepEqual(scan.keys.map(k=>!!k.linked),[true,true,false,false])
let max=0
for(const [edits,expected] of cases){
  const preview=deform(edits)
  assert.equal(preview.length,expected.length)
  for(let i=0;i<expected.length;i+=3){
    max=Math.max(max,Math.hypot(...[i,i+1,i+2].map(j=>preview[j]-expected[j])))
  }
}
assert(max<.001,'Driver mismatch in mm: '+max)
assert.deepEqual(deform({'3':.9}),base)
assert.deepEqual(deform({}),base)
assert.throws(()=>decodeGeometry(raw.slice(0,-1)))
const hostile=Buffer.from(buf)
const ix=hostile.indexOf('"max"')
assert(ix>0)
hostile.write('"xyz"',ix)
assert.throws(()=>decodeGeometry(hostile.buffer.slice(hostile.byteOffset,hostile.byteOffset+hostile.length)))
const manual=scan.keys.map(k=>({...k,name:k.name+'｜Hint',part:'Left'}))
const keys=[...manual,{...manual[2],part:'Right',id:'4'}]
const edits={'0':.83,'1':-.7,'2':-.5,'3':1,'4':.3}
assert.deepEqual(readSettings(keys,writeSettings(keys,edits)),edits)
assert.deepEqual(readSettings(keys,'01 Width\t0.8\n02 Tilt\t2\n03 Height\t.4\n'),{'0':.8})
assert(!sliderFields([{...manual[0],name:'<img src=bad>'}]).includes('<img'))
assert.equal(baseSuffix({id:'female',version:'V22'}),'-female')
assert.equal(baseSuffix({id:'female',version:'V23'}),'-female')
assert.equal(baseSuffix({id:'male',version:'V1'}),'-male')
assert.equal(baseSuffix({id:'male'}),'-male')
assert.equal(baseSuffix(undefined),'')
const mixed=['01 One','02 Two','Old key','03 Three'].map((name,i)=>({...manual[0],name,id:String(i)}))
const fields=sliderFields(mixed)
assert.match(fields,/基本\s+3/)
assert.match(fields,/その他\s+1/)
assert.deepEqual([...fields.matchAll(/type="range".*?data-key="(\d+)"/g)].map(m=>m[1]),['0','1','3','2'])
assert.deepEqual(mixed.map(k=>k.id),['0','1','2','3'])
// Siroino's mask side suffix and size L have different meanings. UI labels
// may change, but settings must still use the exact Blender names and IDs.
for(const part of ['SiroinoSotai_PC','SiroinoSotai_Mobile']){
  const names=['Shoulder_OFF','Shoulder_OFF_L','All_Slim','Heels','All_M','UppreArm_M','All_L','Nail_Off']
  const body=names.map((name,i)=>({id:String(i),part,name,min:0,max:1,value:0,live:true}))
  const panel=sliderFields(body)
  assert.match(panel,/基本\s+4/)
  assert.match(panel,/細身・靴\s+2/)
  assert.match(panel,/隠す\s+2/)
  assert.match(panel,/左肩を隠す/)
  assert.match(panel,/全身 L/)
  assert.match(panel,/二の腕 M/)
  assert.deepEqual([...panel.matchAll(/type="range".*?data-key="(\d+)"/g)].map(m=>m[1]),['4','5','6','7','2','3','0','1'])
  const settings=writeSettings(body,{'1':.2,'5':.6})
  assert(settings.includes('UppreArm_M\t0.6'))
  assert.equal(readSettings(body,settings)['1'],.2)
  assert.deepEqual(body.map(k=>k.name),names)
  assert(!sliderFields(body.map(k=>({...k,part:'Other'}))).includes('細身・靴'))
}
console.log('OK  Blender vs browser,',cases.length,'cases, maximum deviation',max,'mm; settings, fallbacks and invalid packets')
