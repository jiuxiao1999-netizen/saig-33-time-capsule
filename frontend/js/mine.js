import {$, api, el, button, notify, readMyCapsules, forgetCapsule, clearMyCapsules, themeNames} from './api.js'

const listBox = $('#myList')
const clearBtn = $('#clearAll')
const input = $('#capsuleInput')

function parseId(raw) {
  const s = (raw || '').trim()
  if (!s) return ''
  try {
    if (s.includes('://') || s.includes('id=')) {
      const u = new URL(s.includes('://') ? s : 'https://x/' + s.replace(/^\/+/, ''))
      const id = u.searchParams.get('id')
      if (id) return id.trim()
    }
  } catch {}
  return s.replace(/[^A-Za-z0-9_-]/g, '')
}

$('#lookup').onsubmit = async e => {
  e.preventDefault()
  const cid = parseId(input.value)
  if (!cid) { notify('请输入有效的胶囊编号或链接'); return }
  $('#goLookup').disabled = true
  try {
    await api('/capsules/' + encodeURIComponent(cid) + '/meta')
    location.href = 'capsule.html?id=' + encodeURIComponent(cid)
  } catch (err) {
    notify(err.status === 404 ? '未找到该编号对应的胶囊，请核对编号。' : err.message)
    $('#goLookup').disabled = false
  }
}

clearBtn.onclick = () => {
  if (!window.confirm('仅清除本机浏览器列表记录，不会删除服务器上的已封存胶囊。确认清空吗？')) return
  clearMyCapsules()
  draw()
  notify('已清空本机胶囊记录')
}

function draw() {
  const items = readMyCapsules()
  clearBtn.hidden = items.length === 0
  if (!items.length) {
    const empty = el('div', null, 'sheet stack empty-box')
    empty.append(
      el('h2', '本机还没有封存记录'),
      el('p', '在当前浏览器封存或用口令解锁过你的胶囊后，会自动收录在这里，方便随时回头看。你也可以直接在上方输入胶囊编号直达。'),
      button('去写一封给十年后的信', () => { location.href = './' }, 'primary')
    )
    listBox.replaceChildren(empty)
    return
  }
  const nodes = items.map(item => {
    const card = el('article', null, 'sheet stack my-card')
    const head = el('div', null, 'row spread')
    head.append(
      el('strong', item.visibility === 'public' ? '本人已授权公开' : '仅本人可见', 'badge'),
      el('small', themeNames[item.mood_theme] || '时间胶囊')
    )
    const meta = el('small', `编号：${item.id} · 启封：${item.unlock_date || '十年后'}`)
    const actions = el('div', null, 'row spread')
    const openBtn = el('a', item.visibility === 'public' ? '打开胶囊' : '输入口令打开', 'primary')
    openBtn.href = 'capsule.html?id=' + encodeURIComponent(item.id)
    const removeBtn = button('移除本机记录', () => {
      forgetCapsule(item.id)
      draw()
      notify('已从本机列表移除（服务器胶囊仍保留）')
    })
    actions.append(openBtn, removeBtn)
    card.append(head, el('h2', item.title), meta, actions)
    return card
  })
  listBox.replaceChildren(...nodes)
}

draw()
