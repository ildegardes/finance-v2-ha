const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const {selectPrivacy}=require('./privacy-menu.cjs');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  try{
    const origin=process.argv[2];
    const page=await browser.newPage({viewport:{width:1440,height:950}});
    page.setDefaultTimeout(16000);
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
    const directory=process.env.OF_PHASE3_SHOTS;
    if(directory)fs.mkdirSync(directory,{recursive:true});
    const shot=async name=>{if(directory)await page.screenshot({path:path.join(directory,name+'.png'),animations:'disabled',fullPage:true});};
    await page.goto(origin+'/app/unlock');
    await page.locator('input[name=token]').fill('synthetic-owner-only');
    await Promise.all([
      page.waitForURL(url=>url.pathname==='/app/'),
      page.getByRole('button',{name:'Entrar'}).click(),
    ]);
    await page.goto(origin+'/app/#dashboard');
    const legacy=page.getByRole('link',{name:'Financeira ajustada',exact:true});
    await legacy.click();
    const base=page.locator('#view');
    await base.getByRole('heading',{name:'Painel · Financeira ajustada',exact:true}).waitFor();
    await base.locator('input[name=month]').fill('2026-10');
    await base.getByRole('button',{name:'Consultar',exact:true}).click();
    await base.locator('.of-adjusted-result').waitFor();
    await selectPrivacy(page,'visible');
    assert.match(await base.locator('.of-adjusted-result').innerText(),/4.000,00/);
    await shot('painel-ajustado');
    await page.goto(origin+'/app/#open-finance');
    const overview=page.getByRole('tab',{name:'Visão geral',exact:true});
    await overview.waitFor();
    assert.equal(await overview.getAttribute('aria-selected'),'true');
    await page.getByRole('tab',{name:'Financeira ajustada',exact:true}).click();
    const adjusted=page.locator('#of-panel-adjusted');
    await adjusted.locator('select[name=period]').selectOption('month');
    await adjusted.locator('input[name=month]').fill('2026-10');
    await adjusted.getByRole('button',{name:'Consultar',exact:true}).click();
    await adjusted.locator('.of-adjusted-result').waitFor();
    assert.match(await adjusted.locator('.of-adjusted-result').innerText(),/4.000,00/);
    await adjusted.locator('select[name=period]').selectOption('year');
    await adjusted.locator('input[name=year]').fill('2026');
    await adjusted.getByRole('button',{name:'Consultar',exact:true}).click();
    await adjusted.getByText(/01\/01\/2026 a 31\/12\/2026/).waitFor();
    await adjusted.locator('.of-adjusted-chart').waitFor();
    await shot('open-finance-ajustado-anual');
    await page.getByRole('tab',{name:'Diagnóstico',exact:true}).click();
    const diag=page.locator('#of-panel-diagnostics');
    await diag.getByRole('heading',{name:'Cobertura das faturas',exact:true}).waitFor();
    assert.match(await diag.locator('[aria-label="Composição da diferença BRL"]').first().innerText(),/Exclusão de movimento bancário/);
    assert.match(await diag.locator('[aria-label="Faturas observadas"]').innerText(),/Totais coincidem, base não comprovada/);
    assert.match(await diag.getByText(/Sem explicação/).first().innerText(),/0,00/);
    await shot('diagnostico-e-cobertura');
    await selectPrivacy(page,'full');
    assert.doesNotMatch(await diag.ariaSnapshot(),/R\$\s*\d/);
    assert.equal(await adjusted.locator('.of-adjusted-chart:visible').count(),0);
    await selectPrivacy(page,'visible');
    await diag.getByRole('button',{name:'Ver visão bancária'}).click();
    await page.locator('#of-panel-overview').getByLabel('Visão do fluxo').waitFor();
    assert.equal(await overview.getAttribute('aria-selected'),'true');
    assert.equal(await page.locator('#of-panel-overview').getByLabel('Visão do fluxo').inputValue(),'gross');
    assert.deepEqual(errors,[]);
    process.stdout.write('PASS: dashboard, alternância, mês, ano, rastreabilidade e privacidade\n');
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
