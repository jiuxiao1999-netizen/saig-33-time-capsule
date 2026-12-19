import { $, api, el, resource, visibilityLabel } from './api.js'

async function gallery() {
  const wall=$('#wall')
  try {
    const data=await api('/public/capsules')
    const entries=(data.items||data.capsules||data).filter(d=>d.visibility==='public')
    wall.replaceChildren()
    for (const d of entries) {
      const link=el('a',null,'sheet stack')
      link.href='capsule.html?id='+encodeURIComponent(d.capsule_id)
      const img=el('img',null,'poster')
      img.alt='公开纪念明信片'
      img.src='/api/v1'+resource(d.capsule_id)+'/poster.png'
      img.onerror=()=>img.replaceWith(el('p','这张配图已不可用'))
      link.append(img,el('small',visibilityLabel(d),'badge'),el('h2',d.title),el('span',d.author_name))
      wall.append(link)
    }
    if (!entries.length) wall.textContent='还没有公开的信。'
  } catch(e) {wall.textContent=e.message}
}
gallery()
window.onpageshow=e=>{if(e.persisted) gallery()}
