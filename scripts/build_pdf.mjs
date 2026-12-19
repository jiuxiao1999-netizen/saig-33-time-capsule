import { createRequire } from 'node:module'
import { homedir } from 'node:os'
import { existsSync, mkdirSync, writeFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import assert from 'node:assert/strict'

const require=createRequire(import.meta.url)
export const root=resolve(dirname(fileURLToPath(import.meta.url)),'..')
export async function openBrowser() {
  const paths=[process.env.PLAYWRIGHT_PATH,'playwright-core','playwright',
    join(root,'frontend/node_modules/playwright-core'),
    join(homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright-core'),
    join(dirname(process.execPath),'../lib/node_modules/playwright-core')]
  try { paths.push(join(execFileSync('npm',['root','-g'],{encoding:'utf8'}).trim(),'playwright-core')) } catch {}
  let chromium
  for (let candidate of paths.filter(Boolean)) {
    if (candidate.startsWith('.')) candidate=resolve(candidate)
    try { chromium=require(candidate).chromium } catch {continue}
    if (chromium) break
  }
  assert(chromium,'请设置 PLAYWRIGHT_PATH 指向 playwright-core')
  const executablePath=[process.env.CHROME_PATH,chromium.executablePath(),
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome','/usr/bin/chromium'].find(p=>p && existsSync(p))
  return chromium.launch({headless:true,executablePath})
}

async function build() {
  const browser=await openBrowser()
  try {
    const page=await browser.newPage()
    await page.goto(pathToFileURL(join(root,'docs/DELIVERY_ONEPAGER.html')).href)
    await page.emulateMedia({media:'print'})
    await page.evaluate(()=>document.fonts.ready)
    const bytes=await page.pdf({format:'A4',preferCSSPageSize:true,printBackground:true})
    const source=bytes.toString('latin1')
    const pages=source.match(/\/Type\s*\/Page\b/g)?.length || 0
    console.log('PDF pages =',pages)
    assert.equal(pages,1,'交付说明必须严格为一页')
    const box=source.match(/\/MediaBox\s*\[0\s+0\s+([\d.]+)\s+([\d.]+)/)
    assert(box && Math.abs(Number(box[1])-595)<2 && Math.abs(Number(box[2])-842)<2,'PDF 纸型应为 A4')
    if (process.env.VERIFY_ONLY!=='1') {
      const target=join(root,'deliverables')
      mkdirSync(target,{recursive:true})
      writeFileSync(join(target,'SAIG_33_一页交付说明.pdf'),bytes)
    }
  } finally {await browser.close()}
}
if (process.argv[1] && resolve(process.argv[1])===fileURLToPath(import.meta.url)) await build()
