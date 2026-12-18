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
    const directory=process.env.PHASE5_SHOTS;
    if(directory)fs.mkdirSync(directory,{recursive:true});
    const shot=async name=>{if(directory)await page.screenshot({path:path.join(directory,name+'.png'),animations:'disabled',fullPage:true});};
    await page.goto(origin+'/app/unlock');
    await page.locator('input[name=token]').fill('synthetic-owner-only');
    await Promise.all([
      page.waitForURL(url=>url.pathname==='/app/'),
      page.getByRole('button',{name:'Entrar'}).click(),
    ]);
    await page.locator('#view h1').waitFor();
    await selectPrivacy(page,'visible');
    for(const route of ['dashboard','open-finance']){
      await page.goto(origin+'/app/#'+route);
      await page.locator(route==='dashboard'?'.pilot-kpis':'#of-panel-overview .of-kpi').first().waitFor();
      if(route==='dashboard'){
        for(let i=0;i<2;i++){
          await page.click('[data-month="-1"]');
          await page.locator('.pilot-kpis').waitFor();
        }
        assert.match(await page.locator('.pilot-kpis').innerText(),/26.000,00/);
        assert.match(await page.locator('.pilot-kpis').innerText(),/14.000,00/);
        await selectPrivacy(page,'full');
        await page.locator('.pilot-kpis').waitFor();
        assert.doesNotMatch(await page.locator('#view').ariaSnapshot(),/26.000,00|14.000,00/);
        await selectPrivacy(page,'visible');
        await page.locator('.pilot-bars').waitFor();
      }
      for(const theme of ['light','dark']){
        await page.selectOption('#pilot-theme',theme);
        for(const width of [1440,1280,1024,768,390,375]){
          await page.setViewportSize({width,height:width<768?844:950});
          const name=route+'-'+theme+'-'+width;
          await shot(name);
          if(directory)await page.screenshot({path:path.join(directory,name+'-top.png')});
          const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
          assert.equal(overflow,0,name+' overflow '+overflow);
        }
      }
      if(route==='open-finance'){
        await page.click('.pilot-filter-toggle');
        await page.locator('.of-dashboard-filters select[name=connection_id]').waitFor();
        await page.click('.pilot-filter-toggle');
      }
      await page.reload();
      await page.locator('#pilot-theme').waitFor();
      assert.equal(await page.inputValue('#pilot-theme'),'dark');
      await page.setViewportSize({width:1440,height:950});
    }
    const layouts=process.env.LAYOUT_SHOTS;
    if(layouts)fs.mkdirSync(layouts,{recursive:true});
    const issues=[];
    async function checkLayout(name){
      for(const width of [1440,768,375]){
        await page.setViewportSize({width,height:900});
        for(const theme of ['dark','light']){
          await page.selectOption('#pilot-theme',theme);
          const state=await page.evaluate(()=>({
            overflow:Math.max(document.documentElement.scrollWidth-innerWidth,
              ...Array.from(document.querySelectorAll('dialog[open]'),d=>d.scrollWidth-d.clientWidth)),
            scheme:getComputedStyle(document.body).colorScheme,
            dock:document.querySelector('#pilot-dock').offsetHeight
          }));
          if(state.overflow>0||state.scheme!==theme||Boolean(state.dock)!==(width<761))
            issues.push({name,width,theme,...state});
          if(layouts&&width!==768)await page.screenshot({animations:'disabled',path:path.join(layouts,name+'-'+theme+'-'+width+'.png')});
        }
      }
    }
    for(const tab of ['flow','cards','assets','credit','adjusted','diagnostics','connections']){
      await page.click('#of-tab-'+tab);
      await page.locator('#of-panel-'+tab).waitFor();
      await page.waitForLoadState('networkidle');
      await checkLayout('of-'+tab);
    }
    for(const route of ['expenses','revenues','cards','invoices','recurring','installments','catalogs','financial-institutions']){
      await page.goto(origin+'/app/#'+route);
      await page.locator('nav a.active[href="#'+route+'"]').waitFor({state:'attached'});
      await page.waitForLoadState('networkidle');
      await page.locator('#view h1').first().waitFor();
      await checkLayout(route);
    }
    for(const route of ['expenses-new','cards-new','revenue-new','installments-new','recurring-new','revenue-series-new']){
      await page.goto(origin+'/app/#'+route);
      await page.waitForLoadState('networkidle');
      await page.locator('#view form, dialog[open] form').first().waitFor();
      await checkLayout(route);
      if(await page.locator('dialog[open]').count()){
        await page.keyboard.press('Escape');
        await page.locator('dialog[open]').waitFor({state:'detached'});
      }
    }
    assert.deepEqual(issues,[]);
    await page.setViewportSize({width:1440,height:950});
    await page.locator('nav a[href="#open-finance?view=sankey"]').click();
    await page.locator('nav a.active[href="#open-finance?view=sankey"]').waitFor();
    assert.deepEqual(errors,[]);
    console.log('PASS: pilot views');
  }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
