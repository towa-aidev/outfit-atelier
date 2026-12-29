// Keep every upload and published revision inside this project.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { randomUUID } from 'node:crypto'
import { pipeline } from 'node:stream/promises'
import { Transform } from 'node:stream'

export const root = fileURLToPath(new URL('../', import.meta.url))
export const data = path.join(root, 'atelier-data')
export const runFile = path.join(data, 'session.json')
export const models = ['blend', 'glb', 'gltf', 'fbx']
export const pictures = ['png', 'jpg', 'jpeg', 'webp']
export const mime = {png:'image/png', jpg:'image/jpeg', jpeg:'image/jpeg', webp:'image/webp'}
export const makeId = tag => tag + '_' + randomUUID().replaceAll('-', '').slice(0, 20)
export const timestamp = () => new Date().toISOString()
export const read = file => JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''))
export class Problem extends Error {
  constructor(message, code = 400) { super(message); this.code = code }
}
export function expect(ok, message, code) {
  if (!ok) throw new Problem(message, code)
}
export function text(value, limit = 6000, required = false) {
  const s = typeof value === 'string' ? value.trim() : ''
  expect(!required || s.length, '必須の入力が不足しています。')
  expect(s.length <= limit, `${limit}文字以内で入力してください。`)
  return s
}
export function directory() {
  fs.mkdirSync(data, {recursive:true, mode:0o700})
  expect(!fs.lstatSync(data).isSymbolicLink(), '保存場所にはこのプロジェクトの通常のフォルダーを使ってください。')
}
export function write(file, value) {
  const fresh = file + '.' + makeId('new')
  fs.writeFileSync(fresh, JSON.stringify(value, null, 2) + '\n', {flag:'wx', mode:0o600, flush:true})
  fs.renameSync(fresh, file)
}
export function folder(...parts) {
  let dir = data
  for (const name of parts) {
    expect(/^[a-z0-9_-]+$/i.test(name), '保存先を確認してください。')
    dir = path.join(dir, name)
    if (!fs.existsSync(dir)) fs.mkdirSync(dir, {mode:0o700})
    const st = fs.lstatSync(dir)
    expect(st.isDirectory() && !st.isSymbolicLink(), 'リンクされたフォルダーには保存できません。')
  }
  return dir
}
export const local = file => path.relative(root, file).split(path.sep).join('/')
export function regular(file) {
  const target = path.resolve(root, file)
  const rel = path.relative(data, target)
  expect(rel && !rel.startsWith('..') && !path.isAbsolute(rel), 'プロジェクト外のファイルは対象にできません。')
  let p = data
  for (const part of rel.split(path.sep)) {
    p = path.join(p, part)
    expect(fs.existsSync(p) && !fs.lstatSync(p).isSymbolicLink(), 'ファイルを確認できません。' + path.basename(target))
  }
  const stat = fs.statSync(target)
  expect(stat.isFile() && stat.nlink === 1 && stat.size > 0, '空のファイルやリンクは使用できません。' + path.basename(target))
  return target
}
function fileHead(file, n = 32) {
  const fd = fs.openSync(file, 'r')
  try {
    const h = Buffer.alloc(n)
    return h.subarray(0, fs.readSync(fd, h, 0, n, 0))
  } finally { fs.closeSync(fd) }
}
const extOf = name => path.extname(name).toLowerCase().slice(1)
export function validateFile(file) {
  regular(file)
  return validateContents(file)
}
// The caller has checked the source directory, links and file type.
export function validateContents(file) {
  const ext = extOf(file), head = fileHead(file), hex = head.toString('hex')
  const starts = (...s) => s.some(x => hex.startsWith(x))
  if (ext === 'blend') expect(starts('424c454e444552','28b52ffd','1f8b'), 'Blendファイルを確認してください。' + path.basename(file))
  if (ext === 'png') expect(starts('89504e470d0a1a0a0000000d49484452') && head.length>=24 && head.readUInt32BE(16)>0 && head.readUInt32BE(20)>0, 'PNG画像を確認してください。' + path.basename(file))
  if (ext === 'jpg' || ext === 'jpeg') expect(starts('ffd8ff'), 'JPEG画像を確認してください。')
  if (ext === 'webp') expect(starts('52494646') && hex.slice(16,24)==='57454250', 'WebP画像を確認してください。')
  if (ext === 'glb' || ext === 'gltf') {
    let json
    try {
      if (ext === 'glb') {
        const len = head.readUInt32LE(12)
        expect(starts('676c5446') && len < 96*1024*1024 && hex.slice(32,40)==='4a534f4e', 'GLBの形式を確認してください。')
        json = JSON.parse(fileHead(file, len+20).subarray(20).toString())
      } else {
        expect(fs.statSync(file).size <= 128*1024*1024, '大きなglTFはGLBにまとめてください。')
        json = read(file)
      }
    } catch (e) {
      if (e instanceof Problem) throw e
      throw new Problem('glTFの構造を確認してください。')
    }
    expect(json?.asset?.version && [...(json.buffers||[]), ...(json.images||[])].every(v=>!v.uri || /^data:/i.test(v.uri)),
      '外部ファイルを参照しています。画像とデータを内蔵したGLBかBlendを選んでください。')
  }
  return ext
}
export function asset(file, label = path.basename(file)) {
  const ext = validateFile(file)
  return {id:makeId('f'), path:local(file), name:label, ext, size:fs.statSync(file).size}
}
// Incoming names are labels. Only generated IDs and extensions ever reach the filesystem.
export async function upload(stream, name, length) {
  const clean = text(name, 240, true)
  expect(!/[\\/\x00-\x1f]/.test(clean), 'ファイル名を確認してください。')
  const ext = extOf(clean)
  expect([...models,...pictures].includes(ext), '対応するファイルを選んでください。')
  const max = (pictures.includes(ext) ? 32 : 1024) * 1024 * 1024
  expect(length>0 && length<=max, `ファイルは ${max/1024/1024} MB までです。`)
  const id = makeId('in')
  const dest = folder('imports', id)
  const file = path.join(dest, 'source.'+ext)
  let sent=0
  await pipeline(stream, new Transform({transform(chunk, _, cb) {
    sent+=chunk.length
    cb(sent>max ? new Problem('ファイルが大きすぎます。') : null, chunk)
  }}), fs.createWriteStream(file, {flags:'wx',mode:0o600}))
  expect(sent===length, '受け取ったデータのサイズが一致しません。')
  const info = asset(file, clean)
  write(path.join(dest, 'file.json'), info)
  return {id, name:clean}
}
export function imported(id, types) {
  expect(/^in_[a-f0-9]{20}$/.test(id), '先にファイルを選んでください。')
  const info = read(regular(path.join(data,'imports',id,'file.json')))
  expect(types.includes(info.ext) && info.path===local(path.join(data,'imports',id,'source.'+info.ext)), 'ファイルの種類を確認してください。')
  regular(info.path)
  return info
}
export function fileIndex(value, map = new Map()) {
  if (value && typeof value==='object') {
    if (value.path && value.ext && /^f_[a-f0-9]{20}$/.test(value.id)) map.set(value.id, value)
    else for (const next of Object.values(value)) fileIndex(next, map)
  }
  return map
}
