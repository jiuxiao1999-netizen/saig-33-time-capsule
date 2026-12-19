import {$, api, el, button, resource, icon, poster, download, notify, visibilityLabel, rememberCapsule} from './api.js'
import {workspace} from './nfc.js'

const id=new URLSearchParams(location.search).get('id')
const path=resource(id)
const card=$('#card')
const modal=$('#permission')
const ack=$('#ack')
let token, interval
for (const close of document.querySelectorAll('[data-close]')) {
  close.onclick=()=>close.closest('dialog').close()
}
function lock(message='') {
  const form=el('form',null,'sheet stack locked')
  form.innerHTML=`<div class="stamp">${icon('lock')}</div>
    <h1>十年封存</h1><strong>私密胶囊 · 仅本人可见</strong>
    <p>输入封存时设置的口令，开启你的明信片。</p>
    <input type="password" id="passcode" aria-label="开启口令" placeholder="本人开启口令" required maxlength="32" autocomplete="off">
    <button class="primary" id="unlock">解锁这封信</button><small role="alert"></small>`
  card.replaceChildren(form)
  const warning=$('[role=alert]')
  warning.textContent=message
  form.onsubmit=async e=>{
    e.preventDefault()
    $('#unlock').disabled=true
    const passcode=$('#passcode').value
    try {await unlock({passcode})}
    catch(e) {warning.textContent=e.message;$('#unlock').disabled=false}
  }
}
async function unlock(input) {
  const result=await api(path+'/unlock',input)
  if (result.unlocked!==true || !result.access_token) throw Error('403 仅本人可见')
  token=result.access_token
  rememberCapsule(result.capsule)
  render(result.capsule)
}
function control(data) {
  const owner=el('section',null,'sheet stack')
  const state=el('strong',visibilityLabel(data),'badge')
  const privateNow=data.visibility==='private'
  const change=button(privateNow?'申请公开至时光墙':'撤回为仅本人可见',()=>{
    if (!privateNow) return visibility(false,change)
    ack.checked=false
    $('#approve').disabled=true
    modal.showModal()
  })
  change.id='change'
  const audit=el('div',null,'audit')
  const labels={sealed_private:'本人确认封存',made_public:'同意公开',published:'同意公开',revoked:'撤回公开',reverted_private:'撤回公开'}
  for (const entry of data.audit_trail||[]) {
    const time=entry.created_at || entry.timestamp || entry.at
    audit.append(el('p',(time?new Date(time).toLocaleString('zh-CN')+'　':'')+(labels[entry.action]||entry.action)))
  }
  owner.append(el('h2','隐私与授权'),state,change,el('strong','隐私审计记录'),audit)
  return owner
}
ack.onchange=()=>$('#approve').disabled=!ack.checked
$('#publish').onsubmit=e=>{
  e.preventDefault()
  if(ack.checked) visibility(true,$('#approve'))
}
async function visibility(publish,trigger) {
  if (!token || trigger.disabled) return
  trigger.disabled=true
  modal.inert=true
  try {
    const payload=publish?{visibility:'public',consent_acknowledged:true,consent_statement:$('#publish span').textContent}:{visibility:'private'}
    await api(path+'/visibility',payload,token)
    modal.close()
    try {
      const data=await api(path,null,token)
      rememberCapsule(data)
      $('#change').parentElement.replaceWith(control(data))
      $('#state').textContent=visibilityLabel(data)
      notify(publish?'已公开至时光墙':'已撤回，仅本人可见')
    } catch {card.replaceChildren(el('p','授权已更新，请刷新后重新解锁以查看记录。'))}
  } catch(e) {modal.close();notify(e.message)}
  finally {modal.inert=false;trigger.disabled=false}
}
function render(d) {
  const pair=el('div',null,'pair')
  const left=el('aside',null,'stack')
  const right=el('div',null,'stack')
  const letter=el('article',null,'sheet stack')
  const badge=el('strong',visibilityLabel(d),'badge')
  badge.id='state'
  letter.append(badge,el('h1',d.title),el('div',d.content,'body'),el('div',d.author_name,'signature'))
  const quotes=el('details')
  quotes.append(el('summary','创作时的原话记录'))
  for(const q of d.original_quotes||[]) quotes.append(el('blockquote',q))
  letter.append(quotes)
  const time=el('time')
  const tick=()=>{
    const left=Math.max(0,Math.floor((Date.parse(d.unlock_date+'T00:00:00')-Date.now())/1000))
    time.textContent=left?`${Math.floor(left/86400)} 天 ${Math.floor(left/3600)%24} 时 ${Math.floor(left/60)%60} 分 ${left%60} 秒`:'今天，可以启封了'
  }
  clearInterval(interval)
  tick()
  interval=setInterval(tick,1000)
  const date=d.unlock_date.slice(0,4)
  const ritual=button('体验 '+date+' 启封仪式',()=>{
    $('#arrival').textContent=d.unlock_date.replaceAll('-',' . ')
    $('#ritual').showModal()
  },'primary')
  $('#ritual').onclose=()=>{letter.scrollIntoView({block:'center'});letter.classList.add('reveal')}
  left.append(el('small','距离 '+d.unlock_date+' 启封'),time,ritual)
  poster(id,token).then(image=>{
    left.prepend(image)
    left.append(button('下载高清明信片 PNG',()=>download(image.src,'Mark-'+id+'.png')))
  }).catch(()=>left.prepend(el('p','配图暂时无法加载')))
  right.append(letter,workspace(d,token))
  if (token) right.append(control(d))
  else if(!d.is_demo) right.append(button('我是作者，输入口令管理',()=>lock()))
  pair.append(left,right)
  card.replaceChildren(pair)
}
async function open() {
  const key=new URLSearchParams(location.hash.slice(1)).get('k')
  if (location.hash) history.replaceState(null,'',location.pathname+location.search)
  if(!id) {card.textContent='缺少卡片编号，请使用完整链接。';return}
  try {
    const meta=await api(path+'/meta')
    if(key) {
      try {await unlock({access_token:key});return}
      catch(e) {if(meta.visibility!=='public') return lock(e.message)}
    }
    if(meta.visibility!=='public') return lock()
    render(await api(path))
  } catch(e) {card.textContent=e.status===404?'没有找到这张卡片。':e.message}
}
open()
window.onpageshow=e=>{if(e.persisted) location.reload()}
