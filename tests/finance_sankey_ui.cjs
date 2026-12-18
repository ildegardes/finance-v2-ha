const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || path.join(process.env.USERPROFILE||'', '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const evidence=process.env.FINANCE_SANKEY_SHOTS;
const [base,token]=process.argv.slice(2);
const scope='&start=2026-11-01&end=2026-11-30&a_start=2026-10-01&a_end=2026-10-31&currency=BRL';
const dashboard=base+'/app/#open-finance?view=sankey';
const cases=[
  ['economic','01-fluxo-economico','Fluxo Econômico'],['cash','02-fluxo-caixa','Fluxo de Caixa'],
  ['categories','03-categorias','Categorias e Subcategorias'],['details','04-lancamentos','Lançamentos'],
  ['comparison','05-comparacao','Comparação entre Períodos'],['quality','06-qualidade','Qualidade Financeira'],
];

async function ready(page,title){
  try{
    await page.getByRole('heading',{name:title,exact:true}).waitFor();
  }catch(error){
    throw new Error(`${error.message}
URL ${new URL(page.url()).hash}
Status ${await page.locator('body').innerText()}`);
  }
  await page.locator('[data-sk-result][aria-busy=false]').waitFor();
  assert.equal(await page.locator('[data-sk-result] [role=alert]').count(),0,await page.locator('[data-sk-result]').innerText());
}

(async()=>{
  const browser=await chromium.launch({
    executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless:true,
  });
  try{
    const ctx=await browser.newContext({viewport:{width:1440,height:900},acceptDownloads:true});
    const page=await ctx.newPage(), errors=[], writes=[];
    page.on('pageerror',error=>{errors.push(error.message);console.error('Browser:',error.stack)});
    page.on('console',message=>{if(message.type()==='error')console.error('Console:',message.text())});
    page.on('request',request=>{
      if(request.url().startsWith(base+'/api/v2/') && request.method()!=='GET')writes.push(request.method());
    });
    await page.addInitScript(()=>localStorage.setItem('finance-v17:money-visible','visible'));
    await page.goto(base+'/app/unlock');
    await page.locator('input[name=token]').fill(token);
    await Promise.all([
      page.waitForURL(url=>url.pathname==='/app/'),
      page.getByRole('button',{name:'Entrar'}).click(),
    ]);
    await page.waitForFunction(()=>typeof window.financeCompetenceRange==='function');
    await page.goto(dashboard+scope);
    await ready(page,'Fluxo Econômico');
    assert.ok(await page.locator('.sk-svg [data-from]').count()>0);
    await page.locator('.sk-svg [data-node="consumption"]').focus();
    await page.keyboard.press('Enter');
    await ready(page,'Categorias e Subcategorias');
    await page.locator('.sk-svg [role=button]').filter({hasText:'Alimentação'}).click();
    await ready(page,'Categorias e Subcategorias');
    assert.match(await page.locator('.sk-panels').innerText(),/Mercado/);
    await page.getByRole('button',{name:'Ver lançamentos',exact:true}).click();
    await ready(page,'Lançamentos');
    assert.match(await page.locator('.sk-breadcrumb').innerText(),/Alimentação/);
    assert.ok(await page.locator('.sk-context .sk-svg [data-from]').count()>0);
    assert.match(await page.locator('table').last().innerText(),/Sem vínculo/);
    const csvPromise=page.waitForEvent('download');
    await page.getByRole('button',{name:'Exportar CSV',exact:true}).click();
    const csv=await csvPromise;
    assert.equal(csv.suggestedFilename(),'finance-sankey.csv');
    assert.match(fs.readFileSync(await csv.path(),'utf8'),/Alimentação/);
    await page.evaluate(()=>document.dispatchEvent(new CustomEvent('finance-privacy-request',{detail:'full'})));
    assert.equal(await page.locator('.sk-svg').count(),0);
    assert.equal(await page.locator('[data-sk-svg]').isVisible(),false);
    await page.evaluate(()=>document.dispatchEvent(new CustomEvent('finance-privacy-request',{detail:'visible'})));
    await page.getByRole('button',{name:'Voltar ao fluxo'}).click();
    await ready(page,'Categorias e Subcategorias');
    await page.goBack();
    await ready(page,'Lançamentos');
    await page.reload();
    await ready(page,'Lançamentos');
    assert.match(await page.locator('.sk-breadcrumb').innerText(),/Alimentação/);
    await page.getByRole('button',{name:'Fluxo de Caixa',exact:true}).click();
    await ready(page,'Fluxo de Caixa');
    const pngPromise=page.waitForEvent('download');
    await page.getByRole('button',{name:'Exportar PNG',exact:true}).click();
    assert.equal((await pngPromise).suggestedFilename(),'finance-sankey.png');
    const svgPromise=page.waitForEvent('download');
    await page.getByRole('button',{name:'Exportar SVG',exact:true}).click();
    assert.match(fs.readFileSync(await (await svgPromise).path(),'utf8'),/Cobertura|Parcial|comprovada/);
    await page.locator('.sk-svg [data-node="adjusted_outgoing"]').click();
    await ready(page,'Lançamentos');
    assert.match(await page.locator('.sk-breadcrumb').innerText(),/Saídas/);
    await page.getByRole('button',{name:'Voltar ao fluxo'}).click();
    await ready(page,'Fluxo de Caixa');
    await page.getByRole('button',{name:'Comparação entre Períodos',exact:true}).click();
    await ready(page,'Comparação entre Períodos');
    const comparisonFilters=page.locator('.sk-filter');
    assert.equal(await comparisonFilters.evaluate(el=>el.open),false);
    await comparisonFilters.locator('summary').click();
    assert.equal(await comparisonFilters.locator('input[name=a_start]').isVisible(),true);
    await comparisonFilters.locator('summary').click();
    await page.locator('.sk-svg[data-chart="first"] [data-node="family_contribution"]').click();
    await ready(page,'Lançamentos');
    assert.match(await page.locator('.sk-breadcrumb').innerText(),/Contribuição familiar/);
    assert.match(await page.locator('.sk-page').innerText(),/Contribuição familiar — Exemplo/);
    assert.doesNotMatch(await page.locator('.sk-page').innerText(),/UNSPECIFIED/);
    await page.getByRole('button',{name:'Voltar ao fluxo'}).click();
    await ready(page,'Comparação entre Períodos');
    await page.locator('.sk-svg[data-chart="first"] [data-node="salary"]').click();
    await ready(page,'Lançamentos');
    assert.match(await page.locator('.sk-head p').innerText(),/01\/10\/2026/);
    await page.getByRole('button',{name:'Voltar ao fluxo'}).click();
    await ready(page,'Comparação entre Períodos');
    assert.match(await page.locator('.sk-head p').innerText(),/01\/11\/2026/);
    const revenue=page.locator('details.sk-data').filter({has:page.locator('summary').filter({hasText:'Salários'})}).last();
    await revenue.locator('summary').click();
    await revenue.locator('[data-sk-revenue]').first().click();
    await ready(page,'Lançamentos');
    assert.match(await page.locator('.sk-breadcrumb').innerText(),/Salários/);
    await page.getByRole('button',{name:'Qualidade Financeira',exact:true}).click();
    await ready(page,'Qualidade Financeira');
    await page.getByRole('button',{name:'Buscar candidatos no recorte',exact:true}).click();
    await page.waitForFunction(()=>document.querySelector('[data-sk-audit-result]')?.textContent.includes('Disponíveis para prévia'));
    const widths=[[1440,900],[1920,1080],[768,1024],[390,844]];
    if(evidence)fs.mkdirSync(evidence,{recursive:true});
    for(const [width,height] of widths){
      await page.setViewportSize({width,height});
      for(const [mode,file,title] of cases){
        await page.goto(dashboard+scope+'&mode='+mode,{waitUntil:'domcontentloaded'});
        await ready(page,title);
        if(mode==='categories'||mode==='details'){
          if(mode==='details'){
            await page.getByRole('button',{name:'Categorias e Subcategorias',exact:true}).click();
            await ready(page,'Categorias e Subcategorias');
          }
          await page.locator('.sk-svg [role=button]').filter({hasText:'Alimentação'}).click();
          await ready(page,'Categorias e Subcategorias');
          if(mode==='details'){
            await page.getByRole('button',{name:'Ver lançamentos',exact:true}).click();
            await ready(page,title);
          }
        }
        const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth);
        assert.equal(overflow,false,`${file} largura ${width}`);
        if(evidence){
          await page.evaluate(async ()=>{
            document.activeElement?.blur();
            for(const track of document.querySelectorAll('.sk-nav,.sk-graph-scroll,.sk-table-scroll'))track.scrollLeft=0;
            window.scrollTo({top:0,left:0,behavior:'instant'});
            await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
          });
          assert.equal(await page.evaluate(()=>window.scrollY),0,`${file} deve iniciar no topo`);
          await page.screenshot({path:path.join(evidence,`${file}-${width}x${height}.png`),animations:'disabled'});
          await page.screenshot({path:path.join(evidence,`${file}-${width}x${height}-completa.png`),fullPage:true,animations:'disabled'});
        }
      }
      await page.goto(base+'/app/#dashboard',{waitUntil:'domcontentloaded'});
      await page.getByRole('heading',{name:'Visão geral',exact:true}).waitFor();
      const dashboardScope=page.locator('[data-dashboard-scope]');
      await dashboardScope.waitFor();
      assert.match(await dashboardScope.innerText(),/controle local/);
      assert.equal(await dashboardScope.getByRole('link').getAttribute('href'),'#dashboard?view=adjusted');
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth),false,`dashboard ${width}`);
      if(evidence)await page.screenshot({path:path.join(evidence,`07-visao-geral-${width}x${height}.png`),
        fullPage:true,animations:'disabled'});
    }
    await page.goto(base+'/app/#open-finance?view=flow');
    await page.getByRole('button',{name:'Central de classificação',exact:true}).click();
    await page.getByRole('button',{name:'Associar instrumentos',exact:true}).click();
    await page.getByRole('heading',{name:'Evidências de instrumentos',exact:true}).waitFor();
    await page.getByText('Histórico de evidências',{exact:true}).click();
    await page.getByRole('button',{name:'Consultar histórico',exact:true}).click();
    await page.getByText('Sem evidências registradas.',{exact:true}).waitFor();
    assert.deepEqual(errors,[]);
    assert.deepEqual(writes,[]);
  }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
