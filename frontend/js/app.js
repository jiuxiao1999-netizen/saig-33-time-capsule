import { $, el, button, api, report, icon, notify, poster, rememberCapsule } from './api.js'
import { workspace } from './nfc.js'

// A paper-cut lakeside, drawn locally in layers.
const now = new Date()
const year = now.getFullYear()
const date = [now.getMonth()+1, now.getDate()].map(n=>String(n).padStart(2,'0')).join('.')
$('#today').textContent = year+'.'+date
$('#tomorrow').textContent = (year+10)+'.'+date
const repeat = (n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
$('#landscape').innerHTML = `<svg viewBox="0 0 560 405" preserveAspectRatio="xMidYMid slice" role="img" aria-label="暮色里的山、湖与一艘帆船">
 <defs>
 <linearGradient id="sky" x2="0" y2="1"><stop stop-color="var(--sky)"/><stop offset=".55" stop-color="var(--haze)"/><stop offset="1" stop-color="var(--glow)"/></linearGradient>
 <linearGradient id="lake" x2="0" y2="1"><stop stop-color="var(--glow)"/><stop offset="1" stop-color="var(--sea)"/></linearGradient>
 <filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".58" numOctaves="3" stitchTiles="stitch"/></filter>
 <path id="fir" d="M0 0 -3 14 -1 13 -6 22 -3 21 -9 32 -6 30 -12 42 12 42 6 30 9 32 3 21 6 22 1 13 3 14Z"/>
 </defs>
 <path fill="url(#sky)" d="M0 0h560v260H0Z"/>
 <g fill="#fff7ce">${repeat(49,i=>`<circle cx="${(i*109)%557}" cy="${(i*i*7)%134}" r="${i%3*.45+.4}"/>`)}
 <circle cx="348" cy="171" r="52"/></g>
 <path fill="var(--haze)" opacity=".85" d="M0 116l79 5 34 7 57 3-170 5M560 145l-80 9-33-2-61 12h174M73 83l79 1 35 4-67 1"/>
 <path fill="var(--far)" d="M0 212 71 170 115 185 151 171 202 202 241 190 299 220 364 189 387 198 419 176 446 181 503 152 560 198V270H0Z"/>
 <path fill="var(--mid)" d="M0 136 54 167 86 175 124 208 174 214 213 229 257 222 325 242 378 235 413 218 444 219 478 206 518 202 560 176V268H0Z"/>
 <path fill="url(#lake)" d="M0 249h560v156H0Z"/>
 <g fill="#ffe9af">${repeat(60,i=>`<rect x="${348+Math.sin(i*42)*i*.9-i*.6}" y="${249+i*2.5}" width="${10+i%7*5}" height="${i%3+1}"/>`)}</g>
 <g fill="var(--near)"><path d="M0 180Q86 208 110 228T247 254H0ZM560 214Q492 218 462 241L386 254H560Z"/>
 ${repeat(72,i=>`<use href="#fir" transform="translate(${i*2} ${164+i*.81+9*Math.sin(i)}) scale(.79)"/>`)}
 <g class="boat"><path d="M252 324h49l-8 7h-34Z"/><path fill="#fff5d1" d="M278 263v57h-29ZM281 279l16 41h-16Z"/></g>
 <path d="M0 303Q109 323 214 405H0ZM560 286Q530 306 502 336T369 405H560Z"/>
 ${repeat(30,i=>`<use href="#fir" transform="translate(${i*6} ${219+i*6+24*Math.sin(i*5)}) scale(${2.9-i*.06})"/>`)}
 ${repeat(26,i=>`<use href="#fir" transform="translate(${560-i*6} ${199+i*7+20*Math.sin(i*4)}) scale(${2.8-i*.06})"/>`)}</g>
 <path class="birds" d="M149 100q16 1 21 11 3-11 18-15M210 77q9 0 14 6 3-8 12-9M202 130q7-1 12 6 2-6 10-9" fill="none" stroke="var(--near)" stroke-width="2.5"/>
 <rect width="100%" height="100%" filter="url(#grain)" opacity=".36" style="mix-blend-mode:multiply"/>
 <g class="mark" transform="translate(480 74) rotate(12)" fill="none" stroke="#fff5d9" stroke-width="2">
 <circle r="48"/><circle r="43" stroke-dasharray="2 3"/><path d="M-33 -10H33M-33 11H33"/>
 ${repeat(4,i=>`<path d="M-44 ${i*7-10}q-16-8-36 0t-38 0"/>`)}
 <g fill="#fff5d9" stroke="none" text-anchor="middle" font-family="Georgia"><text y="-18" font-size="14">Mark</text><text y="6" font-size="16">${date}</text><text y="29" font-size="15">${year+10}</text></g></g>
 </svg>`
const quotes = []
let session, sessionId, start, clock, busy=false, draft, mood='sunset', photo=null, processing=false
const answer = $('#answer')
const chat = $('#dialogue')
const maxTurns = 12
const organizeButton = $('#early')
const welcomeHint = $('#hint').textContent
$('#voice').innerHTML = icon('mic')
$('#send').insertAdjacentHTML('beforeend',icon('plane'))
function page(id) {
  document.querySelectorAll('main > section').forEach(node=>node.hidden=node.id!==id)
  window.scrollTo(0,0)
}
function enable() {
  const full = quotes.length>=maxTurns
  const recommended = quotes.length>=4
  $('#send').disabled = busy || !session || !answer.value.trim() || full
  organizeButton.hidden = quotes.length<2
  organizeButton.disabled = busy
  organizeButton.classList.toggle('primary',recommended)
  const hint = busy ? '正在整理思绪…' : full ? '十二轮心里话都在这里了，现在可以整理成信啦。'
    : recommended ? '已经聊了不少心里话啦，点这里整理成信，或继续聊' : welcomeHint
  if ($('#hint').textContent!==hint) $('#hint').textContent=hint
  answer.disabled = busy || full
  $('#voice').disabled = answer.disabled
  $('#length').textContent = answer.value.length+' / 800'
  $('#suggestions').inert = busy
}
function tick() {
  const left = Math.max(0,180-Math.floor((Date.now()-start)/1000))
  $('#timer').textContent = [Math.floor(left/60),left%60].map(n=>String(n).padStart(2,'0')).join(':')
  $('progress').value=left
  if (!left) {
    clearInterval(clock)
    if (!$('#studio').hidden && quotes.length<maxTurns) notify('三分钟到了，你可以继续慢慢聊。')
  }
}
function display(d) {
  report(d)
  const bubble=el('div',null,'bubble')
  bubble.innerHTML=icon('mail')
  bubble.append(el('span',d.assistant_message))
  chat.append(bubble)
  chat.scrollTop=chat.scrollHeight
  $('#suggestions').replaceChildren(...(quotes.length>=maxTurns?[]:d.quick_prompts||[]).map(prompt=>button(prompt,()=>{
    answer.value=prompt
    answer.focus()
    enable()
  })))
}
async function init() {
  try {
    const d=await api('/sessions',{})
    sessionId=d.session_id
    session='/sessions/'+encodeURIComponent(sessionId)
    start=Date.now()
    clock=setInterval(tick,500)
    display(d)
  } catch(e) {
    chat.replaceChildren(el('p',e.message),button('重新开始',()=>{chat.replaceChildren();init()}))
  }
  enable()
}
init()
answer.oninput=enable
answer.onkeydown=e=>{
  if (e.key==='Enter' && !e.shiftKey && !e.isComposing && !$('#send').disabled) {
    e.preventDefault()
    $('#composer').requestSubmit()
  }
}
$('#composer').onsubmit=async e=>{
  e.preventDefault()
  if ($('#send').disabled) return
  const content=answer.value.trim()
  busy=true
  enable()
  try {
    const d=await api(session+'/message',{content})
    quotes.push(content)
    chat.append(el('div',content,'mine'))
    answer.value=''
    display(d)
  } catch(error) {notify(error.message)}
  finally {busy=false;enable()}
  if (quotes.length>=maxTurns) organizeButton.focus()
  else answer.focus()
}
let recognition
$('#voice').onclick=async ()=>{
  const Recognition=window.SpeechRecognition || window.webkitSpeechRecognition
  if (recognition) return recognition.stop()
  if (!Recognition || !('processLocally' in Recognition.prototype)) return notify('此浏览器不支持本地语音识别，请使用键盘输入。')
  try {
    recognition=new Recognition()
    recognition.lang='zh-CN'
    recognition.processLocally=true
    recognition.onresult=e=>{answer.value=(answer.value+e.results[0][0].transcript).slice(0,800);enable()}
    recognition.onerror=()=>notify('本地语音不可用，请检查权限和中文语音包。')
    recognition.onend=()=>{recognition=null;$('#voice').classList.remove('active')}
    recognition.start()
    $('#voice').classList.add('active')
  } catch {recognition=null;notify('请使用键盘输入。')}
}
organizeButton.onclick=()=>organize('letter')
$('#backChat').onclick=()=>{page('studio');chat.scrollTop=chat.scrollHeight}
const edited=()=>draft && ($('#title').value!==draft.suggested_title || $('#content').value!==draft.draft_text)
async function organize(style) {
  if (busy || (edited() && !window.confirm('重新整理会替换你改过的标题和正文。继续吗？'))) return
  busy=true
  enable()
  $('#review').inert=true
  try {
    const d=await api(session+'/draft',{style,recipient_years:10})
    if (d.saved!==false) throw Error('草稿状态异常，已暂停。')
    // The separate editable signature is the only byline on the finished card.
    if (style==='letter') d.draft_text=d.draft_text.replace(/\n\n—— 此刻的我$/,'')
    draft=d
    mood=d.mood_theme
    report(d)
    $('#title').value=d.suggested_title
    $('#content').value=d.draft_text
    $('#score').textContent='原话忠实度 '+d.fidelity_score+'%'
    const list=$('#matches')
    list.replaceChildren()
    for (const source of d.source_mappings) {
      const row=el('section')
      const select=button(source.draft_sentence,()=>{
        for (const other of list.children) other.classList.toggle('active',other===row)
      })
      row.append(select,el('blockquote',source.user_original))
      list.append(row)
    }
    list.querySelector('button')?.click()
    for (const b of $('#styles').children) b.ariaPressed=String(b.dataset.style===style)
    $('#sources').open=innerWidth>760
    page('review')
  } catch(e) {notify(e.message)}
  finally {busy=false;enable();$('#review').inert=false}
}
for (const b of $('#styles').children) b.onclick=()=>organize(b.dataset.style)
$('#edits').onsubmit=e=>{
  e.preventDefault()
  if (['#author','#title','#content'].some(k=>!$(k).value.trim())) return notify('请填写标题、正文和落款。')
  $('#confirm').checked=false
  choose(mood)
  page('custom')
}
$('#backEdit').onclick=()=>page('review')
function ready() {
  $('#submitSeal').disabled=processing || !$('#confirm').checked || $('#pass').value.trim().length<4
}
function choose(theme) {
  mood=theme
  for (const b of $('#themes').children) b.ariaPressed=String(b.dataset.theme===theme)
  ready()
}
const scenes={
  sunset:'<circle cx="66" cy="40" r="19"/><path d="M0 56 30 39 63 63 100 48V100H0Z" fill="#93483b"/><path d="M28 22q7-1 9 4 2-7 10-6M51 80h20m-14 5h8" fill="none" stroke="currentColor"/>',
  starlight:'<g fill="none" stroke="currentColor" transform="rotate(-28 50 50)"><ellipse cx="49" cy="40" rx="44" ry="24"/><ellipse cx="49" cy="40" rx="55" ry="32"/></g><circle cx="49" cy="40" r="11"/><circle cx="84" cy="14" r="3"/><path d="M0 77 33 65 63 76 100 53V100H0Z" fill="#151934"/>',
  film:'<path fill="#46372b" d="M0 0H100V13H0ZM0 87H100V100H0Z"/><path stroke="currentColor" stroke-width="5" stroke-dasharray="7 5" d="M0 6H100M0 94H100"/><circle cx="49" cy="50" r="26"/><path d="M28 62 50 38 72 62Z" fill="#805334"/>',
  ginkgo:'<g transform="rotate(-18 50 50)"><path d="M50 64 10 38Q22 11 46 16L50 32 54 16Q83 14 90 38ZM49 61Q53 79 69 95L65 95Q48 77 49 61"/></g>',
  celadon:'<circle cx="33" cy="31" r="17"/><path fill="#709895" d="M0 56Q11 37 37 53T100 25V100H0Z"/><path fill="#395e63" d="M0 40Q35 45 55 66T100 62V100H0Z"/><path d="M14 70H69M33 76H94" stroke="currentColor"/>',
  gold:'<path fill="none" stroke="currentColor" d="M8 8H92V92H8ZM50 16 80 50 50 84 20 50Z"/><path d="M50 26Q52 48 69 50 52 52 50 74 48 52 31 50 48 48 50 26"/>'
}
for (const [key,name] of Object.entries({sunset:'江城晚霞',starlight:'暗夜星轨',film:'胶片时光',ginkgo:'银杏秋笺',celadon:'晨雾青瓷',gold:'烫金纪念'})) {
  const b=button(name,()=>choose(key))
  b.dataset.theme=key
  b.insertAdjacentHTML('afterbegin','<svg viewBox="0 0 100 100" fill="currentColor" aria-hidden="true">'+scenes[key]+'</svg>')
  $('#themes').append(b)
}
$('#seal').oninput=ready
function discard() {
  photo=null
  $('#photo').value=''
  $('#preview').hidden=$('#discard').hidden=true
  $('#preview').removeAttribute('src')
}
$('#discard').onclick=discard
$('#photo').onchange=async e=>{
  const file=e.target.files[0]
  discard()
  if (!file) return
  processing=true
  $('#photo').disabled=true
  ready()
  try {
    if (!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>15*1024*1024) throw Error()
    const bmp=await createImageBitmap(file)
    const ratio=Math.min(1,1600/Math.max(bmp.width,bmp.height))
    const canvas=el('canvas')
    canvas.width=bmp.width*ratio
    canvas.height=bmp.height*ratio
    canvas.getContext('2d').drawImage(bmp,0,0,canvas.width,canvas.height)
    bmp.close()
    const url=canvas.toDataURL('image/jpeg',.8)
    if (url.length>2*1024*1024) throw Error()
    photo=url.split(',')[1]
    $('#preview').src=url
    $('#preview').hidden=$('#discard').hidden=false
  } catch {notify('请选择较小的 JPG、PNG 或 WebP 照片。')}
  finally {processing=false;$('#photo').disabled=false;ready()}
}
$('#seal').onsubmit=async e=>{
  e.preventDefault()
  if (busy || $('#submitSeal').disabled) return
  busy=true
  $('#custom').inert=true
  let d
  try {
    d=await api('/capsules',{session_id:sessionId,user_confirmed:true,title:$('#title').value.trim(),
      content:$('#content').value.trim(),author_name:$('#author').value.trim(),original_quotes:quotes,
      mood_theme:mood,custom_image_base64:photo,passcode:$('#pass').value,visibility:'private',unlock_years:10})
  } catch(e) {notify(e.message);return}
  finally {busy=false;$('#custom').inert=false}
  clearInterval(clock)
  rememberCapsule(d)
  $('#pass').value=''
  discard()
  const dest='capsule.html?id='+encodeURIComponent(d.capsule_id)
  const link=button('前往专属卡片页',()=>{
    location.replace(dest+'#k='+encodeURIComponent(d.access_token))
  },'primary')
  const left=el('div',null,'stack')
  left.append(el('h1','已封存，仅你可见'),link)
  const group=el('div',null,'pair')
  group.append(left,workspace(d,d.access_token))
  $('#done').append(group)
  page('done')
  try {left.prepend(await poster(d.capsule_id,d.access_token))}
  catch {notify('配图加载失败，请进入专属卡片页重试。')}
}
