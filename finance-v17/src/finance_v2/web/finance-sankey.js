import {createQueryGeneration} from './query-generation.js';
import {privacyMode} from './privacy.js';
import {bindGraph} from './finance-sankey-graph.js';
import {currencyValue,detailColumns,detailRow,name,period,renderView,views} from './finance-sankey-view.js';

const route='#open-finance?view=sankey';
const endpoint='/open-finance/sankey';
const publicKeys=['mode','start','end','a_start','a_end','currency','selection','child','expanded','page','group'];
const documentKeys=['search','classification','reconciliation','order','reason','disposition','direction','expected_snapshot','account_id',
  'card_id','connection_id','institution','category_id','subcategory_id','history','from','return_start','return_end'];
const selectorOptions={month:'Mês',quarter:'Trimestre',year:'Ano',previous:'Mês anterior',
  previous_year:'Mesmo mês do ano anterior',custom:'Personalizado'};

function range(today,preset){
  const [y,m]=today.split('-').map(Number), quarter=Math.floor((m-1)/3)*3;
  const date=(year,month,day)=>new Date(Date.UTC(year,month,day)).toISOString().slice(0,10);
  switch(preset){
    case 'quarter':return [date(y,quarter,1),date(y,quarter+3,0)];
    case 'year':return [date(y,0,1),date(y+1,0,0)];
    case 'previous':return [date(y,m-2,1),date(y,m-1,0)];
    case 'previous_year':return [date(y-1,m-1,1),date(y-1,m,0)];
    default:return [date(y,m-1,1),date(y,m,0)];
  }
}

function csvCell(value){
  let text=String(value??'');
  if(/^[\s\uFEFF]*[=+@\-]|^[\t\r\n]/u.test(text))text="'"+text;
  return '"'+text.replaceAll('"','""')+'"';
}

function download(blob,filename){
  const url=URL.createObjectURL(blob), link=document.createElement('a');
  link.href=url; link.download=filename;
  document.body.append(link); link.click(); link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

export async function mountSankey({api,view,esc,navigation,today}){
  const [start,end]=range(today,'month'), [a_start,a_end]=range(today,'previous');
  const defaults={mode:'economic',start,end,a_start,a_end,currency:'BRL'};
  const query=new URLSearchParams(location.hash.split('?')[1]||'');
  const saved=history.state?.financeSankey||{};
  let state={...defaults};
  for(const key of publicKeys)if(query.has(key))state[key]=query.get(key);
  for(const key of documentKeys)if(typeof saved[key]==='string')state[key]=saved[key];
  if(!Object.hasOwn(views,state.mode))state.mode='economic';
  for(const key of ['start','end','a_start','a_end'])if(!/^\d{4}-\d{2}-\d{2}$/.test(state[key]))state[key]=defaults[key];
  if(!/^[A-Z]{3}$/.test(state.currency))state.currency=defaults.currency;
  const catalog=await api('/open-finance/catalogs');
  navigation.check();
  const host=document.createElement('section');
  host.className='sk-page';
  host.dataset.financePrivacyHost='';
  view.replaceChildren(host);
  const e=value=>esc(String(value??''));
  const option=(key,label,selected)=>`<option value="${e(key)}" ${key===selected?'selected':''}>${e(label)}</option>`;
  const options=(items,selected)=>Object.entries(items).map(([key,label])=>option(key,label,selected)).join('');
  const selected=(key)=>e(state[key]||'');
  const accountOptions=()=>option('','Todas','')+(catalog.accounts||[]).filter(
    account=>account.connection_id===state.connection_id).map(account=>{
      const id=account.external_id||account.id;
      return option((account.type==='CREDIT'?'card_id':'account_id')+'|'+id,
        `${account.type==='CREDIT'?'Cartão':'Conta'} •••${String(id).slice(-4)}`,
        state.card_id?'card_id|'+state.card_id:state.account_id?'account_id|'+state.account_id:'');
    }).join('');
  const requests=createQueryGeneration(navigation);
  let data=null, exporting=false;
  let activeSnapshot=null, pendingFocus=null;
  const cache=new Map();
  const exportRequest=new AbortController();
  navigation.onDispose(()=>exportRequest.abort());

  function update(next,{replace=false,focus=false,nodeFocus=null}={}){
    pendingFocus=nodeFocus;
    const params=new URLSearchParams(),local={};
    state={...state,...next};
    for(const key of publicKeys)if(state[key]!==undefined&&state[key]!=='')params.set(key,state[key]);
    for(const key of documentKeys)if(state[key])local[key]=state[key];
    const url=route+'&'+params.toString();
    if(replace||url===location.hash)history.replaceState({financeSankey:local},'',url);
    else history.pushState({financeSankey:local},'',url);
    renderShell(focus);
    load();
  }

  function renderShell(focus=false){
    const [title,description]=views[state.mode];
    const compared=state.mode==='comparison', isDetail=state.mode==='details';
    host.dataset.mode=state.mode;
    const dates=(prefix,label)=>`<fieldset class="sk-period"><legend>${label}</legend><div><label>Predefinição<select data-sk-range="${prefix}">${options(selectorOptions,'custom')}</select></label>
      <label>De<input name="${prefix}start" type="date" value="${selected(prefix+'start')}" required></label>
      <label>Até<input name="${prefix}end" type="date" value="${selected(prefix+'end')}" required></label></div></fieldset>`;
    host.innerHTML=`<nav class="sk-nav" aria-label="Análises de fluxo"><a href="#open-finance">Open Finance</a>${Object.entries(views).map(([key,entry])=>
      `<button type="button" data-sk-mode="${key}" ${key===state.mode?'aria-current="page"':''}>${key==='details'?'Lançamentos':e(entry[0])}</button>`).join('')}</nav>
      <header class="sk-head"><div><h1 tabindex="-1">${e(title)}</h1><p>${e(description)} · ${e(period(state))}</p></div>
      <span class="sk-coverage" data-sk-coverage>Cobertura a consultar</span></header>
      <details class="sk-filter"><summary>${compared?`Períodos A e B <span>${e(period({start:state.a_start,end:state.a_end}))} · ${e(period(state))}</span>`:isDetail?'Filtros dos lançamentos':'Filtros do fluxo'}</summary>
      <form><div class="sk-form-grid">${compared?dates('a_','Período A'):''}${dates('',compared?'Período B':'Período')}
        <fieldset class="sk-scope"><legend>Escopo</legend><div>
        <label>Moeda<input name="currency" value="${selected('currency')}" maxlength="3" pattern="[A-Z]{3}" required></label>
        <label>Instituição<select name="connection_id">${option('','Todas','')}${(catalog.connections||[]).map(item=>
          option(item.id,item.institution||item.id,state.connection_id)).join('')}</select></label>
        <label>Conta ou cartão<select name="account_scope">${accountOptions()}</select></label>
        <label><input type="checkbox" name="history" value="1" ${state.history==='1'?'checked':''}> Incluir histórico</label>
        </div></fieldset>
        ${isDetail?`<fieldset><legend>Lançamentos</legend><div>
        <label>Busca<input name="search" type="search" value="${selected('search')}" maxlength="160"></label>
        <label>Classificação<select name="classification">${options({'':'Todas',CLASSIFIED:'Classificado',PENDING:'Pendente'},state.classification)}</select></label>
        <label>Conciliação<select name="reconciliation">${options({all:'Todas',CONFIRMED:'Conciliado',UNLINKED:'Sem vínculo'},state.reconciliation)}</select></label>
        <label>Ordenação<select name="order">${options({date_desc:'Mais recentes',date_asc:'Mais antigos',amount_desc:'Maior valor',
          amount_asc:'Menor valor',description_asc:'Descrição A–Z'},state.order)}</select></label>
        </div></fieldset>`:''}</div>
        <div class="sk-actions"><button type="submit">Aplicar filtros</button><button class="sk-inline" type="button" data-sk-reset>Limpar filtros</button></div></form></details>
      <div data-sk-result aria-busy="true"><p role="status">Consultando a projeção financeira…</p></div>
      <footer class="sk-actions" data-sk-export hidden><button class="sk-inline" type="button" data-sk-csv>Exportar CSV</button>
        <button class="sk-inline" type="button" data-sk-svg>Exportar SVG</button><button class="sk-inline" type="button" data-sk-png>Exportar PNG</button>
        <small data-sk-message role="status"></small></footer>`;
    if(focus)host.querySelector('h1').focus();
  }

  function params(extra={}){
    const values=new URLSearchParams(), current={...state,...extra};
    for(const [key,value] of Object.entries(current)){
      if(!value||key==='from'||key.startsWith('return_')||key.startsWith('a_')&&current.mode!=='comparison')continue;
      values.set(key,value);
    }
    if(current.mode==='details')values.set('page_size','25');
    return values;
  }

  async function load(){
    const request=requests.begin();
    const target=host.querySelector('[data-sk-result]');
    const timeout=setTimeout(()=>request.dispose(),40000);
    data=null;
    try{
      const payload=await api(endpoint+'?'+params(),{signal:request.signal});
      if(!request.current())return;
      if(payload.contract!=='FINANCE-SANKEY/1')throw new Error('SANKEY_CONTRACT_INVALID');
      if(activeSnapshot!==payload.snapshot){cache.clear();activeSnapshot=payload.snapshot}
      const key=payload.snapshot+'|'+params({expected_snapshot:payload.snapshot}).toString();
      if(!cache.has(key)){
        if(cache.size===10)cache.delete(cache.keys().next().value);
        cache.set(key,payload);
      }
      data=cache.get(key);
      paint();
    }catch(error){
      if(!navigation.current()||target!==host.querySelector('[data-sk-result]'))return;
      const stale=error.status===409||error.code==='PROJECTION_STALE';
      if(stale){cache.clear();activeSnapshot=null}
      target.setAttribute('aria-busy','false');
      target.innerHTML=`<p role="alert">${stale?'A projeção mudou. Atualize a seleção para consultar a versão atual.':
        request.signal.aborted?'A consulta ultrapassou o tempo de espera.':'Não foi possível carregar o fluxo financeiro.'}</p>
        <button type="button" class="sk-inline" data-sk-retry>Tentar novamente</button>`;
    }finally{clearTimeout(timeout);request.dispose()}
  }

  function paint(){
    if(!data)return;
    const target=host.querySelector('[data-sk-result]');
    host.querySelector('[data-sk-coverage]').textContent='Cobertura · '+name(data.coverage.state);
    target.setAttribute('aria-busy','false');
    target.innerHTML=(data.count===0&&data.mode!=='comparison'?'<p class="sk-notice" role="status">Sem fatos financeiros no recorte.</p>':'')
      +renderView(data,{esc,state});
    bindGraph(target,selectNode);
    if(pendingFocus){
      [...target.querySelectorAll('[data-node]')].find(node=>node.dataset.node===pendingFocus)?.focus();
      pendingFocus=null;
    }
    const footer=host.querySelector('[data-sk-export]');
    footer.hidden=false;
    for(const key of ['svg','png'])footer.querySelector('[data-sk-'+key+']').hidden=!target.querySelector('.sk-svg');
  }

  function selectNode(id,chart){
    const bundle=chart==='first'?data.comparison?.first:data;
    if(!bundle)return;
    const scope=chart==='first'?{start:bundle.period.start,end:bundle.period.end,
      return_start:state.start,return_end:state.end}:{};
    const nodes=[...(bundle.graph?.nodes||[]),...(bundle.hierarchy?.nodes||[])];
    const node=nodes.find(item=>item.id===id&&(item.selection||item.calculation));
    if(id==='others'){update({...scope,mode:'categories',expanded:state.expanded==='1'?'':'1',expected_snapshot:''},{focus:true});return}
    if(!node)return;
    if(node.calculation){
      const calculation=host.querySelector(`[data-sk-calculation="${chart}|${node.calculation}"]`);
      if(calculation){calculation.open=true;calculation.querySelector('summary').focus();}
      return;
    }
    if(state.mode==='categories'&&node.column===1){
      update({selection:node.id,child:'',group:'',page:'',expected_snapshot:''},{nodeFocus:node.id});
    }else if(state.mode==='economic'&&id==='consumption'){
      update({mode:'categories',page:'',selection:'',child:'',group:'',expected_snapshot:data.snapshot,from:'economic'},{focus:true});
    }else{
      update({...scope,mode:'details',page:'1',selection:'',child:'',group:'',direction:'',...node.selection,
        disposition:'included',reason:'',expected_snapshot:data.snapshot,from:state.mode==='details'?state.from:state.mode},{focus:true});
    }
  }

  async function exportCsv(){
    const current=data,capturedMode=privacyMode(),meta=[views[current.mode][0],period(current.period),current.currency,name(current.coverage.state)];
    const amount=value=>capturedMode==='visible'?value:'Oculto';
    let rows=[meta];
    if(current.comparison)rows.push(['Período A',period(current.comparison.first.period),current.currency,name(current.comparison.first.coverage.state)]);
    if(current.mode==='details'){
      rows.push(detailColumns);
      for(let page=1;;page++){
        if(!navigation.current()||privacyMode()!==capturedMode)throw Error('EXPORT_CONTEXT_CHANGED');
        const payload=await api(endpoint+'?'+params({mode:'details',page:String(page),expected_snapshot:current.snapshot}),{signal:exportRequest.signal});
        if(data!==current||privacyMode()!==capturedMode)throw Error('EXPORT_CONTEXT_CHANGED');
        rows.push(...payload.details.items.map(item=>detailRow(item,value=>value==null?'':amount(value))));
        if(!payload.details.has_more)break;
      }
    }else{
      const group=current.mode==='categories'?current.hierarchy:current.graph;
      if(current.mode==='quality'){
        rows.push(['Razão','Ocorrências'],...Object.entries(current.quality.by_reason).map(([code,count])=>[name(code),count]));
      }else{
        rows.push(['Período','Componente','Valor','Moeda']);
        for(const [side,bundle,graph] of [['A',current.comparison?.first,current.comparison?.first.graph],['B',current,group]]){
          if(graph)for(const node of graph.nodes)rows.push([bundle===current&&!current.comparison?period(current.period):side,
            node.label,amount(node.amount),node.currency]);
        }
      }
    }
    const csv=rows.map(row=>row.map(csvCell).join(';')).join('\r\n');
    download(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}),'finance-sankey.csv');
  }

  async function exportGraph(format){
    const current=data, captured=privacyMode();
    if(captured==='full')throw Error('EXPORT_PRIVATE');
    const panels=[...host.querySelectorAll('.sk-svg')];
    if(!panels.length)return;
    const caption=[views[current.mode][0],current.comparison?'A '+period(current.comparison.first.period):null,
      current.comparison?'B '+period(current.period):period(current.period),current.currency,name(current.coverage.state)].filter(Boolean).join(' · ');
    const width=1240,height=40+panels.reduce((sum,svg)=>sum+svg.viewBox.baseVal.height,0);
    let at=40;
    const nested=panels.map(panel=>{
      const clone=panel.cloneNode(true), size=panel.viewBox.baseVal;
      clone.setAttribute('y',String(at));
      clone.setAttribute('width',String(width));
      clone.setAttribute('height',String(size.height));
      at+=size.height;
      return new XMLSerializer().serializeToString(clone);
    }).join('');
    const xml=`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
      <rect width="100%" height="100%" fill="white"/><text x="18" y="26" fill="#183d2c" font-family="Georgia" font-size="17">${esc(caption)}</text>${nested}</svg>`;
    const blob=new Blob([xml],{type:'image/svg+xml;charset=utf-8'});
    if(format==='svg'){download(blob,'finance-sankey.svg');return}
    const url=URL.createObjectURL(blob), image=new Image();
    try{
      await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=reject;image.src=url});
      const canvas=document.createElement('canvas');
      canvas.width=width;canvas.height=height;
      canvas.getContext('2d').drawImage(image,0,0);
      const png=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
      if(data===current&&privacyMode()===captured&&navigation.current()&&png)download(png,'finance-sankey.png');
    }finally{URL.revokeObjectURL(url)}
  }

  async function exportClick(format){
    if(!data||exporting)return;
    exporting=true;
    const note=host.querySelector('[data-sk-message]');
    note.textContent='Preparando exportação…';
    try{await (format==='csv'?exportCsv():exportGraph(format));note.textContent='Exportação preparada.'}
    catch(_){note.textContent='Exportação interrompida. Verifique a seleção e tente novamente.'}
    finally{exporting=false}
  }

  host.onsubmit=event=>{
    event.preventDefault();
    const values=Object.fromEntries(new FormData(event.target));
    const [kind,id]=String(values.account_scope||'').split('|');
    delete values.account_scope;
    update({...values,account_id:kind==='account_id'?id:'',card_id:kind==='card_id'?id:'',
      history:values.history||'',page:'',expected_snapshot:''},{replace:true});
  };
  host.onchange=event=>{
    const input=event.target, form=input.form;
    if(input.matches('[data-sk-range]')&&input.value!=='custom'){
      const prefix=input.dataset.skRange;
      const [from,to]=range(today,input.value);
      form.elements[prefix+'start'].value=from;
      form.elements[prefix+'end'].value=to;
    }
    if(input.name==='connection_id'){
      const previous=state.connection_id;
      state.connection_id=input.value;
      form.elements.account_scope.innerHTML=accountOptions();
      state.connection_id=previous;
    }
  };
  async function loadAudit(button){
    const target=host.querySelector('[data-sk-audit-result]');
    const bundle=data, scope=new URLSearchParams();
    for(const key of ['start','end','currency','connection_id','institution','account_id','card_id',
      'category_id','subcategory_id','history'])if(state[key])scope.set(key,state[key]);
    scope.set('page_size','10');
    button.disabled=true;
    target.textContent='Analisando os lançamentos…';
    try{
      const result=await api('/open-finance/reconciliation/audit?'+scope);
      if(!navigation.current()||bundle!==data||!target.isConnected)return;
      if(result.projection_snapshot!==bundle.snapshot)throw {status:409};
      const counts=[['PREVIEWABLE','Disponíveis para prévia'],['REVIEW','A revisar'],
        ['AMBIGUOUS','Ambíguos'],['LINKED','Vinculados'],['INELIGIBLE','Inelegíveis']];
      const summary=document.createElement('p');
      summary.textContent=counts.map(([key,label])=>label+' '+(result.counts[key]||0)).join(' · ');
      const list=document.createElement('ul');
      for(const row of result.items){
        const item=document.createElement('li');
        const text=privacyMode()==='visible'?row.source.description:null;
        item.textContent=[text,row.reason,currencyValue(row.impact,row.source.currency)].filter(Boolean).join(' · ');
        list.append(item);
      }
      const coverage=document.createElement('p');
      coverage.textContent='Cobertura '+name(result.coverage).toLowerCase()+'. '+result.items.length+
        ' de '+result.pagination.total+' ocorrências. O MCP permite revisão paginada e prévia por lote.';
      target.replaceChildren(summary,list,coverage);
    }catch(error){
      if(target.isConnected)target.textContent=error.status===409?
        'O snapshot mudou. Atualize o recorte para reiniciar a auditoria.':'A auditoria não está disponível neste momento.';
    }finally{button.disabled=false}
  }

  host.onclick=event=>{
    const button=event.target.closest('button');
    if(!button)return;
    const item=button.dataset;
    if(item.skMode){
      update({mode:item.skMode,group:'',child:'',selection:'',direction:'',reason:'',page:'',expected_snapshot:'',disposition:'',
        from:state.mode},{focus:true});return;
    }
    if('skReset' in item){
      state={};update({...defaults,mode:host.querySelector('[aria-current=page]')?.dataset.skMode||'economic'},{replace:true});return;
    }
    if('skRetry' in item){update({expected_snapshot:''},{replace:true});return}
    if('skAudit' in item){loadAudit(button);return}
    if(item.skRevenue){
      const [chart,group,selection]=item.skRevenue.split('|');
      const first=chart==='first'?data.comparison?.first:null;
      const scope=first?{start:first.period.start,end:first.period.end,return_start:state.start,return_end:state.end}:{};
      update({...scope,mode:'details',group,selection,child:'',direction:'',reason:'',page:'1',disposition:'included',
        from:state.mode==='details'?state.from:state.mode,expected_snapshot:data.snapshot},{focus:true});return;
    }
    if(item.skPage){update({page:item.skPage,expected_snapshot:data.snapshot});return}
    if(item.skTableNode){const [chart,id]=item.skTableNode.split('|');selectNode(id,chart);return}
    if(item.skDetail){
      update({mode:'details',selection:item.skDetail,group:'consumption',child:'',reason:'',page:'1',
        from:'categories',disposition:'included',expected_snapshot:data.snapshot},{focus:true});return;
    }
    if(item.skIssue){
      update({mode:'details',reason:item.skIssue,group:'',child:'',selection:'',page:'1',
        from:'quality',expected_snapshot:data.snapshot},{focus:true});return;
    }
    if('skExpand' in item){update({expanded:state.expanded==='1'?'':'1'});return}
    if('skPrevious' in item){
      const previous=state.from&&state.from!=='details'?state.from:'economic';
      const restored=previous==='comparison'&&state.return_start?{start:state.return_start,end:state.return_end}:{};
      update({...restored,mode:previous,reason:'',child:'',group:'',direction:'',return_start:'',return_end:'',
        page:'',expected_snapshot:'',disposition:''},{focus:true});return;
    }
    for(const format of ['csv','svg','png'])if(button.hasAttribute('data-sk-'+format))exportClick(format);
  };
  document.addEventListener('finance-privacy-changed',paint,{signal:exportRequest.signal});
  renderShell();
  load();
}
