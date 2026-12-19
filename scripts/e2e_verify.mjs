import { openBrowser, root } from './build_pdf.mjs'
import { join, resolve } from 'node:path'
import { execFileSync } from 'node:child_process'
import { mkdirSync, existsSync } from 'node:fs'
import { randomUUID } from 'node:crypto'
import assert from 'node:assert/strict'

const port=process.env.E2E_PORT||'8735'
assert(['8735','8736'].includes(port),'仅允许使用本机隔离测试端口 8735 或 8736')
const base='http://127.0.0.1:'+port
const api=base+'/api/v1'
const output=join(root,'deliverables/screenshots')
const write=process.env.VERIFY_ONLY!=='1'
const dataDir=process.env.CAPSULE_DATA_DIR
assert(dataDir && resolve(dataDir)!==join(root,'data'),'请将 CAPSULE_DATA_DIR 设为 '+port+' 服务的隔离数据库目录')
const db=resolve(dataDir,'capsules.db')
assert(existsSync(db),'请先启动隔离服务')
const python=process.env.PYTHON||['.venv','backend/.venv'].map(dir=>join(root,dir,'bin/python')).find(existsSync)||'python3'
const count=()=>Number(execFileSync(python,['-B','-c',
  'import sqlite3,sys,pathlib; print(sqlite3.connect(pathlib.Path(sys.argv[1]).as_uri()+"?mode=ro",uri=True).execute("SELECT count(*) FROM capsules").fetchone()[0])',db]))
const browser=await openBrowser()
const shots=new Set()
if (write) mkdirSync(output,{recursive:true})

async function run(mobile) {
  const viewport=mobile?{width:390,height:844}:{width:1440,height:900}
  const context=await browser.newContext({viewport,deviceScaleFactor:2,isMobile:mobile,hasTouch:mobile,locale:'zh-CN',serviceWorkers:'block'})
  const external=[],errors=[]
  await context.route('**/*',route=>{
    if (new URL(route.request().url()).origin===base) return route.continue()
    external.push(new URL(route.request().url()).origin)
    return route.abort()
  })
  context.on('weberror',e=>errors.push(e.error().message))
  context.on('console',msg=>{if(msg.type()==='error') errors.push(msg.text())})
  const page=await context.newPage()
  page.setDefaultTimeout(48000)
  const loc=sel=>page.locator(sel)
  const see=sel=>loc(sel).first().waitFor({state:'visible'})
  const click=sel=>loc(sel).first().click()
  async function audit(name) {
    const issues=await page.evaluate(async mobile=>{
      await document.fonts.ready
      const issues=[]
      if (document.documentElement.scrollWidth>document.documentElement.clientWidth) issues.push('横向溢出')
      for(const img of document.images) {
        if(!img.hasAttribute('src')) continue
        try {await img.decode()} catch {issues.push('图片损坏 '+img.alt)}
        if(!img.naturalWidth) issues.push('图片尺寸异常')
      }
      if (mobile) for (const el of document.querySelectorAll('button,a,summary,select,input,textarea,[role=button],[role=switch]')) {
        const {width,height}=el.getBoundingClientRect()
        if((width||height) && (width<44||height<44)) issues.push([el.id||el.outerHTML.slice(0,50),width,height])
      }
      return issues
    },mobile)
    assert.deepEqual(issues,[])
    if (name) {
      await page.evaluate(()=>window.scrollTo(0,0))
      const png=await page.screenshot({fullPage:true,animations:'disabled',path:write?join(output,name+'.png'):undefined})
      assert(png.length>10000)
      shots.add(name)
    }
  }
  const publicList=async()=> (await context.request.get(api+'/public/capsules')).text()
  const initial=count()
  await page.goto(base)
  await see('#suggestions button')
  await audit(mobile?'06-mobile-studio':'01-studio')
  await click('#mode')
  assert.equal(await loc('html').getAttribute('data-mode'),'dark')
  await audit(!mobile && '02-night')
  await click('#mode')
  await click('#suggestions button')
  const lines=[await loc('#answer').inputValue(),'最牵挂奶奶，她总记得给我留一碗汤。','希望十年后，我还能陪她看江边的夕阳。']
  // Keep the short desktop flow and exercise continued conversation on mobile.
  if (mobile) lines.push('那天风很轻。','我们沿着江边走了很久。','路灯一盏盏亮起来。',
    '她指给我看远处的轮渡。','小时候我最爱坐那班船。','以前总盼着快点长大。',
    '现在只想把脚步放慢。','想再听她讲讲从前的事。','记得常回家吃饭。')
  let draftRequests=0
  page.on('request',r=>{if (r.url().endsWith('/draft')) draftRequests++})
  assert(lines[0])
  for (const [i,line] of lines.entries()) {
    await loc('#answer').fill(line)
    await click('#send')
    await see(`.mine:nth-of-type(${2*i+2})`)
    const turns=i+1
    assert.equal(draftRequests,0,'未经点击自动整理')
    assert(await loc('#review').isHidden())
    assert.equal(await loc('#answer').isEnabled(),turns<12)
    assert.equal(await loc('#early').isVisible(),turns>=2)
    if (turns>=2) {
      assert.equal(await loc('#early').innerText(),'帮我整理成信')
      assert(await loc('#early').isEnabled())
      assert.equal(await loc('#early.primary').count(),turns>=4?1:0)
    }
    await audit()
  }
  const organize=async (sel,style)=>{
    const pending=page.waitForResponse(r=>r.url().endsWith('/draft'))
    await click(sel)
    const d=await (await pending).json()
    assert.equal(d.style,style)
    assert.equal(d.saved,false)
    assert.equal(count(),initial,'草稿写入正式表')
    await see('#review:not([inert])')
    assert.equal(await loc('#styles [aria-pressed=true]').getAttribute('data-style'),style)
    const text=d.style==='letter'?d.draft_text.replace(/\n\n—— 此刻的我$/,''):d.draft_text
    assert.equal(await loc('#content').inputValue(),text)
    return d.source_mappings
  }
  await organize('#early','letter')
  assert.equal(await loc('#review .badge').innerText(),'草稿暂存于当前会话 · 本人勾选确认后才正式封存胶囊')
  await organize('[data-style=faithful]','faithful')
  await organize('[data-style=note]','note')
  const mappings=await organize('[data-style=letter]','letter')
  if(mobile) await click('#sources summary')
  // A long conversation has a selection of excerpts, indexed by original turn.
  assert(mappings.length>=2 && mappings.length<=6)
  const cards=loc('#matches section')
  assert.equal(await cards.count(),mappings.length)
  for (const [index,source] of mappings.entries()) {
    const row=cards.nth(index)
    assert(Number.isInteger(source.turn_index) && source.turn_index>=1 && source.turn_index<=lines.length)
    const original=lines[source.turn_index-1]
    assert.equal(source.user_original,original)
    assert.equal(await row.locator('button').innerText(),source.draft_sentence)
    await row.locator('button').click()
    assert.equal(await loc('#matches .active').count(),1)
    assert.equal(await loc('#matches .active blockquote').innerText(),original)
  }
  await cards.nth(1).locator('button').click()
  await audit(!mobile && '03-sources')
  const title='记得江边的夕阳', author='纸船上的我'
  await loc('#title').fill(title)
  await loc('#author').fill(author)
  await click('#edits .primary')
  await click('[data-theme=sunset]')
  const pass=randomUUID().slice(0,10)
  await loc('#pass').fill(pass)
  assert(await loc('#submitSeal').isDisabled())
  await audit()
  await loc('#confirm').check()
  const creating=page.waitForResponse(r=>r.url()===api+'/capsules')
  await click('#submitSeal')
  const response=await creating
  assert.equal(response.status(),201)
  const d=await response.json()
  assert.equal(d.visibility,'private')
  assert.equal(count(),initial+1)
  await see('#done .poster')
  await audit()
  await click('#done button:has-text("前往专属卡片页")')
  await see('#change')
  await see('aside .poster')
  await audit()
  const path=api+'/capsules/'+d.capsule_id
  const safe=base+'/capsule.html?id='+d.capsule_id
  const clean=text=>{
    for(const secret of [title,author,...lines,d.access_token,pass]) assert(!text.includes(secret),'私密信息出现在未授权响应中')
  }
  clean(await (await context.request.get(path+'/meta')).text())
  for(const suffix of ['','/poster.png','/ndef']) {
    const locked=await context.request.get(path+suffix)
    assert.equal(locked.status(),403)
    clean(await locked.text())
  }
  const wrong=await context.request.post(path+'/unlock',{data:{passcode:randomUUID().slice(0,12)}})
  assert.equal(wrong.status(),403)
  clean(await wrong.text())
  assert(!(await publicList()).includes(d.capsule_id))
  await page.goto(safe)
  await see('#unlock')
  clean(await page.content())
  await audit(!mobile && '05-locked')
  await loc('#passcode').fill(pass)
  await click('#unlock')
  await see('aside .poster')
  assert.equal(await loc('article h1').innerText(),title)
  assert.deepEqual(await loc('aside img').evaluate(i=>[i.naturalWidth,i.naturalHeight]),[1200,1600])
  assert.equal(await loc('.nfc option').count(),2)
  assert((await loc('.nfc').innerText()).includes('二维码与模拟碰卡打开卡片地址；写卡与 .ndef 文件另含编号及启封日期，不含口令或管理令牌'))
  const file=page.waitForEvent('download')
  await click('.nfc button:has-text(".ndef")')
  const payload=await file
  assert.match(payload.suggestedFilename(),/\.ndef$/)
  const chunks=[]
  for await (const chunk of await payload.createReadStream()) chunks.push(chunk)
  const bytes=Buffer.concat(chunks)
  assert.equal(bytes.length,d.ndef_byte_length)
  assert(bytes.includes(d.capsule_id) && !bytes.includes(d.access_token))
  const newTab=context.waitForEvent('page')
  await click('.nfc button:has-text("模拟手机")')
  const tap=await newTab
  await tap.waitForSelector('#unlock')
  clean(await tap.content())
  await tap.close()
  await click('#mode')
  await audit(mobile?'07-mobile-nfc':'04-postcard-nfc')
  assert.equal(await page.evaluate(()=>localStorage.getItem('paper')),'dark')
  await click('#mode')
  await click('#change')
  await see('#permission')
  assert(await loc('#approve').isDisabled())
  await audit()
  await loc('#ack').check()
  await click('#approve')
  await see('#change:has-text("撤回")')
  const wall=await publicList()
  assert(wall.includes(d.capsule_id) && !wall.includes(d.access_token))
  await audit()
  await click('#change')
  await see('#change:has-text("申请")')
  assert(!(await publicList()).includes(d.capsule_id))
  assert.equal((await context.request.get(path)).status(),403)
  assert(await loc('.audit p').count()>=3)
  await page.goto(base+'/gallery.html')
  await see('#wall img')
  assert(await loc('#wall .badge:has-text("系统虚拟示范")').count()>=3)
  clean(await page.content())
  await audit(!mobile && '08-gallery')
  await click('#wall a')
  await see('aside img')
  assert.equal(await loc('#change').count(),0)
  await audit()
  assert.deepEqual(external,[])
  assert.deepEqual(errors,[])
  console.log(viewport,'PASS · 0 external / console errors / broken images / layout failures')
  await context.close()
}
try {
  await run(false)
  await run(true)
  assert.equal(shots.size,8)
  console.log('8 PNGs',write?'exported':'verified in memory')
} finally {await browser.close()}
