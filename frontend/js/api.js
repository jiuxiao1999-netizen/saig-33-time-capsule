export const $ = sel => document.querySelector(sel)
export function el(tag, text, cls) {
  const node = document.createElement(tag)
  if (text != null) node.textContent = text
  if (cls) node.className = cls
  return node
}
export function button(text, action, cls) {
  const node = el('button', text, cls)
  node.type = 'button'
  node.onclick = action
  return node
}
const paths = {
  moon:'M21 14a9 9 0 0 1-11-11A9.3 9.3 0 1 0 21 14Z',
  sun:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
  mic:'M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0ZM5 11v1a7 7 0 0 0 14 0v-1M12 19v3',
  plane:'M2 10 22 3l-7 19-4-8-9-4ZM11 14 22 3',
  lock:'M5 11h14v10H5ZM8 11V7a4 4 0 0 1 8 0v4m-4 4v2',
  wave:'M3 9a5 5 0 0 1 0 6M8 6a9 9 0 0 1 0 12M13 4a13 13 0 0 1 0 16M18 2a17 17 0 0 1 0 20',
  mail:'M2 5h20v14H2ZM2 5l10 8L22 5'
}
export const icon = key => `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`
const gallery = location.pathname.endsWith('gallery.html')
const mine = location.pathname.endsWith('mine.html')
$('header').innerHTML = `<nav><a href="./" class="brand"><b>印</b>Mark <span>时间胶囊</span></a>
  <a href="./" ${!gallery && !mine && !location.pathname.endsWith('capsule.html')?'aria-current="page"':''}>创作台</a>
  <a href="mine.html" ${mine?'aria-current="page"':''}>我的胶囊</a>
  <a href="gallery.html" ${gallery?'aria-current="page"':''}>公开时光墙</a>
  <small id="engine">正在连接</small><button id="mode" class="round"></button></nav>`
const mode = $('#mode')
function theme() {
  const dark = document.documentElement.dataset.mode === 'dark'
  mode.innerHTML = icon(dark ? 'sun':'moon')
  mode.ariaLabel = mode.title = dark ? '切换至纸墨暖昼 Light':'切换至暗夜星尘 Dark'
}
theme()
mode.onclick = () => {
  const root = document.documentElement
  root.dataset.mode = root.dataset.mode === 'dark' ? 'light':'dark'
  theme()
  try { localStorage.setItem('paper',root.dataset.mode) } catch {}
}
let timeout
export function notify(message) {
  const box = $('#notice')
  box.textContent = message
  box.hidden = false
  clearTimeout(timeout)
  timeout = setTimeout(()=>box.hidden=true, 4800)
}
export function engine(data) {
  const cloud = data.ai_provider ? data.ai_provider === 'deepseek' : data.llm_configured
  const model = data.ai_model || data.llm_model
  $('#engine').textContent = cloud ? (!model || /^deepseek-(flash|v4\.1-flash-1214)$/i.test(model) ? 'DeepSeek-V4.1-Flash-1214' : model) : '本地离线引擎'
}
export const resource = id => '/capsules/' + encodeURIComponent(id)
export async function api(path, body, token, binary=false) {
  const headers = {}
  if (token) headers['X-Capsule-Token'] = token
  if (body) headers['Content-Type'] = 'application/json'
  let response
  try {
    response = await fetch('/api/v1'+path, {
      method:body?'POST':'GET', body:body && JSON.stringify(body), headers,
      cache:'no-store', redirect:'error', signal:AbortSignal.timeout(45000)
    })
  } catch { throw Error('暂时连接不上，请稍后重试。') }
  if (!response.ok) {
    const detail = (await response.json().catch(()=>({}))).detail
    const error = Error(response.status===403?'403 仅本人可见，口令或访问令牌无效': typeof detail==='string'?detail:'请求失败，请检查内容后再试。')
    error.status = response.status
    throw error
  }
  return binary ? response.blob() : response.json()
}
let responded = false
export function report(data) { responded = true; engine(data) }
api('/health').then(d=>{if (!responded) engine(d)}).catch(()=>{if (!responded) $('#engine').textContent='服务未连接'})
export async function poster(id, token) {
  const image = el('img', null, 'poster')
  image.alt = 'Mark 印纪念明信片'
  image.src = URL.createObjectURL(await api(resource(id)+'/poster.png',null,token,true))
  await image.decode()
  return image
}
export function download(url, file) {
  const a = el('a')
  a.download=file
  a.href=url
  a.click()
}
export const visibilityLabel = d => d.is_demo?'系统虚拟示范':d.visibility==='private'?'仅本人可见':'本人已授权公开'
export const themeNames = {sunset:'江城晚霞',starlight:'暗夜星轨',film:'胶片时光',ginkgo:'银杏秋笺',celadon:'晨雾青瓷',gold:'烫金纪念'}
const MY_KEY = 'mark_my_capsules_v1'
export function readMyCapsules() {
  try {
    const raw = JSON.parse(localStorage.getItem(MY_KEY) || '[]')
    return Array.isArray(raw) ? raw.filter(x => x && typeof x.id === 'string') : []
  } catch { return [] }
}
export function rememberCapsule(d) {
  if (!d || !d.capsule_id || d.is_demo) return
  // Only store non-secret local index metadata (never store passcode, access_token, or letter body)
  const item = {
    id: d.capsule_id,
    title: d.title || '未命名时间胶囊',
    mood_theme: d.mood_theme || 'sunset',
    created_at: d.created_at || new Date().toISOString(),
    unlock_date: d.unlock_date || '',
    visibility: d.visibility || 'private'
  }
  try {
    const list = [item, ...readMyCapsules().filter(x => x.id !== item.id)].slice(0, 30)
    localStorage.setItem(MY_KEY, JSON.stringify(list))
  } catch {}
}
export function forgetCapsule(id) {
  try {
    localStorage.setItem(MY_KEY, JSON.stringify(readMyCapsules().filter(x => x.id !== id)))
  } catch {}
}
export function clearMyCapsules() {
  try { localStorage.removeItem(MY_KEY) } catch {}
}
