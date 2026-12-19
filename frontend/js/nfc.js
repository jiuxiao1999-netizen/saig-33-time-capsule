import {api, button, el, resource, icon, download, notify} from './api.js'

export function workspace(data, token) {
  const box=el('section',null,'sheet stack nfc')
  const url=data.nfc_url_passcode_only
  const endpoint=resource(data.capsule_id)
  const bytes=data.ndef_byte_length
  const log=mode=>token && api(endpoint+'/nfc-log',{mode},token).catch(()=>notify('操作完成，但记录未同步。'))
  const badge=el('small',bytes+' / 144 Bytes · '+(bytes+3<=144?'适配 NTAG213':'需更大容量标签'),'badge')
  const qr=el('img',null,'qr')
  qr.alt='扫描打开专属卡片'
  qr.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(data.qr_svg)
  const write=button('一键写入 NFC 卡（Web NFC）',async ()=>{
    if (!window.isSecureContext || !window.NDEFReader) return notify('此设备不支持 Web NFC，请下载 .ndef 文件或复制链接。')
    write.disabled=true
    write.textContent='请靠近 NFC 卡…'
    try {
      await new NDEFReader().write({records:[
        {recordType:'url',data:url},
        {recordType:'text',lang:'zh',data:data.capsule_id+' 启封 '+data.unlock_date}
      ]},{signal:AbortSignal.timeout(30000)})
      notify('写入成功，请移开卡片。')
      log('web_nfc')
    } catch {notify('写入未完成，请检查权限、容量和卡片距离。')}
    finally { write.disabled=false; write.textContent='一键写入 NFC 卡（Web NFC）' }
  },'primary')
  const file=button('下载标准 .ndef 文件',async ()=>{
    try {
      const blob=await api(endpoint+'/ndef',null,token,true)
      if (blob.size!==bytes) throw Error('载荷长度不符，下载已取消。')
      const link=URL.createObjectURL(blob)
      download(link,'Mark-'+data.capsule_id+'.ndef')
      setTimeout(()=>URL.revokeObjectURL(link),30000)
      log('ndef_download')
    } catch(e) {notify(e.message)}
  })
  const heading=el('h2','Mark 印 NFC 写卡台')
  heading.insertAdjacentHTML('afterbegin',icon('wave'))
  const group=el('div',null,'stack')
  group.append(badge,write,file)
  const flex=el('div',null,'scanner')
  flex.append(qr,group)
  box.append(heading,flex,el('small','二维码与模拟碰卡打开卡片地址；写卡与 .ndef 文件另含编号及启封日期，不含口令或管理令牌'))
  const select=el('select')
  select.ariaLabel='复制链接的访问权限'
  select.add(new Option('仅 ID · 私密时需口令','id'))
  const warning=el('strong','含令牌链接授予完整管理权限，包括公开和撤回。仅限本人保管。')
  warning.hidden=true
  if (token && data.nfc_url_private) {
    select.add(new Option('含私密令牌 · 限本人','key'))
    select.onchange=()=>{warning.hidden=select.value!=='key'}
    box.append(select,warning)
  }
  const copy=button('复制 NFC 写入链接',async ()=>{
    const secret=select.value==='key'
    const text=secret?data.nfc_url_private:url
    try {
      await navigator.clipboard.writeText(text)
      notify(secret?'已复制私密链接，请勿转发。':'已复制卡片地址。')
      log('qr_copy')
    } catch {window.prompt('请手动复制并妥善保管',text)}
    select.value='id'
    warning.hidden=true
  })
  const tap=button('模拟手机一碰 NFC 卡',()=>{
    window.open('capsule.html?id='+encodeURIComponent(data.capsule_id),'_blank','noopener,noreferrer')
    log('simulated_tap')
  })
  box.append(copy,tap)
  return box
}
