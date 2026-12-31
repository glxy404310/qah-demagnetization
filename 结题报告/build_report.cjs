// Build directly from Markdown. Run with Node.js after the checks in README.md.
const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const {pathToFileURL} = require('node:url')
const {chromium} = require('playwright-core')
const katex = require('katex')
const md = require('markdown-it')()
const repo = 'https://github.com/glxy404310/qah-demagnetization'
const source = fs.readdirSync(__dirname).find(f => f.endsWith('_结题报告.md'))
const text = fs.readFileSync(path.join(__dirname, source), 'utf8').trim()
const pages = text.split(/\s*<!-- page -->\s*/)
const asset = file => pathToFileURL(path.resolve(__dirname, file)).href
const math = (s, displayMode=false) => katex.renderToString(s, {displayMode, output:'html'})
md.inline.ruler.before('escape','tex',(state,silent)=>{
  const p=state.pos
  if(state.src[p]!=='$') return false
  const end=state.src.indexOf('$',p+1)
  if(end<0) throw Error('Unclosed formula')
  if(!silent) state.push('html_inline','',0).content=math(state.src.slice(p+1,end))
  state.pos=end+1
  return true
})
md.renderer.rules.link_open = (tokens,i,opts,env,self)=>{
  const t=tokens[i], href=t.attrGet('href')
  if (href.startsWith('../')) t.attrSet('href',repo+'/blob/main/'+href.slice(3))
  return self.renderToken(tokens,i,opts)
}
function section(s,i) {
  let blocks=s.split(/\n\s*\n/), html=''
  if(!i) {
    const [title, subtitle, course, date]=blocks.splice(0,4)
    html='<header>'+course+'　'+date+md.render(title)+subtitle+'</header>'
  }
  for(const b of blocks) {
    const image=b.match(/^!\[(.*?)\]\((.+)\)$/s)
    if(image) {
      html+='<figure><img src="'+asset(image[2])+'"><figcaption>'+md.renderInline(image[1])+'</figcaption></figure>'
    } else if(b.startsWith('$$') && b.endsWith('$$')) html+=math(b.slice(2,-2),true)
    else if(b.startsWith('**表')) html+='<div class="caption">'+md.renderInline(b.slice(2,-2))+'</div>'
    else if(/^\[\d+\]/.test(b)) html+='<div class="ref">'+md.renderInline(b)+'</div>'
    else if(b.startsWith('〔')) html+='<div class="index">'+md.renderInline(b)+'</div>'
    else html+=md.render(b)
  }
  return '<section id="p'+(i+1)+'">'+html+'</section>'
}
const styles=String.raw`
@page{size:A4;margin:19mm 23mm}
*{box-sizing:border-box}
body{margin:0;color:#151515;font:12pt/1.62 "Times New Roman","Noto Serif SC","Noto Serif CJK SC","SimSun",serif;font-kerning:normal}
section{display:flow-root;break-before:page}
section:first-of-type{break-before:auto}
header{text-align:center;font-size:11pt;line-height:1.45;margin-bottom:15pt}
h1,h2,h3{font-family:"Noto Sans SC","Noto Sans CJK SC","Microsoft YaHei",sans-serif;color:#111;line-height:1.4;font-weight:600}
h1{font-size:17pt;margin:11pt 0 5pt}
h2{font-size:15pt;margin:14pt 0 9pt}
h3{font-size:13pt;margin:13pt 0 7pt}
section>:first-child{margin-top:0}
p{margin:0 0 7pt;text-align:justify;text-indent:2em;line-break:strict}
section>:last-child{margin-bottom:0}
.katex{font-size:1.015em;line-height:normal;white-space:nowrap}
.katex-display{font-size:11.2pt;margin:13pt auto}
figure{margin:14pt auto;break-inside:avoid;text-align:center}
img{display:block;width:100%;margin:auto}
figcaption,.caption{text-align:center;font-size:10.5pt;line-height:1.5}
figcaption{margin-top:7pt}
.caption{margin:11pt 0 5pt}
table{width:100%;border-collapse:collapse;font-size:10.6pt;border-top:1.25pt solid black;border-bottom:1.25pt solid black;margin:0 0 12pt}
thead{border-bottom:.65pt solid black}
th,td{padding:3pt 4pt;line-height:1.4;font-weight:normal;white-space:nowrap}
th{text-align:right}
td:first-child,th:first-child{text-align:left}
a{color:inherit;text-decoration:underline;text-decoration-color:#888;text-underline-offset:2px}
.ref,.index{font-size:10.5pt;line-height:1.42;margin-bottom:4pt}
.ref{padding-left:1.45em;text-indent:-1.45em}
.ref a{text-decoration:none}
#p1 img{width:99%}
#p2 img{width:90%}
#p4 img{width:94%}
#p4 figure{margin:10pt auto}
#p3 img{width:96%}
#p3 figure{margin:9pt auto}
#p5 td:nth-child(4),#p5 th:nth-child(4){padding-left:18pt}
#p9 .ref,#p9 .index{font-size:11pt;line-height:1.5;margin-bottom:6pt}
#p7 img{width:88%}
#p8 table{font-size:10pt}
`
async function main(){
  const css=pathToFileURL(path.join(path.dirname(require.resolve('katex')), 'katex.min.css')).href
  const title=source.replace('_结题报告.md','')
  const html='<!doctype html><meta charset="utf-8"><title>'+title+'</title><link rel="stylesheet" href="'+css+'"><style>'+styles+'</style>'+pages.map(section).join('')
  const temp=fs.mkdtempSync(path.join(os.tmpdir(),'qah-report-'))
  const file=path.join(temp,'index.html')
  fs.writeFileSync(file,html)
  const browser=await chromium.launch({channel:process.env.REPORT_BROWSER || 'chrome'})
  try{
    const page=await browser.newPage()
    await page.emulateMedia({media:'print'})
    await page.goto(pathToFileURL(file).href)
    const metrics=await page.evaluate(async()=>{
      document.body.style.width='164mm'
      document.body.offsetWidth
      await document.fonts.ready
      if(![...document.images].every(img=>img.naturalWidth)) throw Error('Missing picture')
      const mm=96/25.4
      return [...document.querySelectorAll('section')].map(s=>({
        page:s.id, height:(s.offsetHeight/mm).toFixed(1), width:(s.scrollWidth/mm).toFixed(1),
        words:(s.innerText.match(/[\p{Script=Han}]|[a-zA-Z0-9]+(?:[.,][0-9]+)*|[^\s\x00-\x7F\p{Script=Han}]/gu)||[]).length
      }))
    })
    console.table(metrics)
    const count=metrics.reduce((s,m)=>s+m.words,0)
    console.log('Estimated count including Chinese punctuation:',count)
    if(count>=4000) throw Error('Report reaches 4,000 words.')
    if(metrics.some(m=>m.height>258 || m.width>165)) throw Error('Layout overflow, adjust the Markdown page breaks.')
    await page.pdf({path:path.join(__dirname,source.replace(/\.md$/,'.pdf')),preferCSSPageSize:true,
                    printBackground:true,displayHeaderFooter:false,outline:true,tagged:true})
  } finally {
    await browser.close()
    fs.unlinkSync(file)
    fs.rmdirSync(temp)
  }
}
main().catch(e=>{console.error(e);process.exitCode=1})
