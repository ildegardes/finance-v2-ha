import {bankMoney,dateBR,privacyMode} from './privacy.js';
import {createQueryGeneration} from './query-generation.js';
import {mountCards} from './open-finance-cards.js';
import {natureNames} from './open-finance-classification-ui.js';

const metricNames={effective_income:'Receitas efetivas',net_consumption:'Consumo líquido',
  gross_contributions:'Aportes',adjusted_incoming:'Entradas ajustadas',adjusted_outgoing:'Saídas ajustadas',
  available_result:'Resultado disponível',saving_capacity:'Capacidade de poupança',pending_incoming:'Entradas a classificar',pending_outgoing:'Saídas a classificar'};
const labels={
  FULL:'Integralmente detalhada',PARTIAL:'Parcialmente detalhada',NO_DETAIL:'Sem detalhamento',
  INDETERMINATE:'Indeterminada',BALANCED_UNVERIFIED:'Totais coincidem, base não comprovada',
  DIVERGENT:'Divergente',UNLINKED:'Sem vínculo',PARTIAL_LINK:'Vínculo parcial',LINKED:'Vinculado',
  UNDETERMINED:'Indeterminado',BANK_EXCLUDED:'Exclusão de movimento bancário',
  BANK_SUPPRESSED:'Supressão por conciliação',BANK_SCOPE_OR_DATE_DIFFERENCE:'Diferença de escopo ou competência',
  CARD_BILL_DUE:'Compra por vencimento',BILL_RESIDUAL:'Residual de fatura',
  BILL_ATTESTED_CHARGES:'Encargos confirmados',BILL_ATTESTED_CREDITS:'Créditos confirmados',
  CARD_REVERSAL_AT_DUE:'Estorno por vencimento',OFFICIAL_EVENT:'Evento do diário',
  OFFICIAL_REVERSAL:'Estorno do diário',MANUAL_CONCILIATION:'Conciliação de registro manual',
  BANK_POSTED:'Movimento bancário efetivado',PAYMENT_FALLBACK:'Pagamento provisório',
  PAYMENT_FALLBACK_UNPROVEN:'Pagamento sem evidência suficiente',
  PAYMENT_RESIDUAL_LINK_UNPROVEN:'Pagamento em revisão por possível sobreposição',
  CLASSIFICATION:'Decisão de classificação',OWN_TRANSFER:'Transferência própria',
  BILL_PAYMENT_DUPLICATE:'Pagamento já representado pela fatura',
  MANUAL_DUPLICATE:'Registro conciliado já representado',
  BILL_RESIDUAL_UNPROVEN:'Residual sem base comprovada',
  BILL_NEGATIVE_RESIDUAL:'Residual negativo',
  included:'Considerado',excluded:'Excluído',suppressed:'Suprimido',
  incoming:'Entradas',outgoing:'Saídas',
  institution:'Instituição',card:'Cartão',account:'Conta',month:'Mês',year:'Ano',
};
const human=value=>labels[value]||String(value||'').replaceAll('_',' ').toLowerCase();
const textDate=value=>value?dateBR(value):'Indisponível';
const validCurrency=value=>/^[A-Z]{3}$/.test(value||'');
const opt=(value,text,esc)=>'<option value="'+esc(value)+'">'+esc(text)+'</option>';
const monetary=(value,currency,esc)=>{
  if(value==null||!validCurrency(currency))return '<span>Indisponível</span>';
  return '<span data-private-financial data-private-mask="neutral">'+esc(bankMoney(value,currency))+'</span>';
};
const percent=(value,esc)=>value==null?'Indisponível':esc(new Intl.NumberFormat('pt-BR',{style:'percent',maximumFractionDigits:1}).format(Number(value)));

const financialPercent=(value,esc)=>value==null?'Não aplicável':'<span data-private-financial data-private-mask="neutral">'+percent(value,esc)+'</span>';

function table(title,head,rows,esc){
  if(!rows.length)return '<p class="empty">Nenhum registro no recorte.</p>';
  return '<div class="of-adjusted-table" tabindex="0" role="region" aria-label="'+esc(title)+'"><table><thead><tr>'+
    head.map(item=>'<th scope="col">'+esc(item)+'</th>').join('')+'</tr></thead><tbody>'+
    rows.map(row=>'<tr>'+row.map(item=>'<td>'+item+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}

export function financialPreviewSummary(data,esc){
  if(!data)return '';
  const all=[...new Set([...Object.keys(data.before.currencies),...Object.keys(data.after.currencies)])];
  const keys=['adjusted_incoming','adjusted_outgoing','effective_income','net_consumption','gross_contributions','pending_incoming','pending_outgoing','available_result','saving_capacity'];
  return '<section class="of-adjusted-panel"><h4>Impacto financeiro ajustado</h4><p>Mesma projeção da consulta definitiva. A cobertura pode estar incompleta.</p>'+
    all.map(currency=>'<h5>'+esc(currency)+'</h5>'+table('Impacto ajustado '+currency,['Indicador','Antes','Depois'],
      [...keys.map(key=>[metricNames[key],totals=>totals?.[key]]),
        ...['incoming','outgoing'].flatMap(direction=>['excluded','suppressed'].map(status=>[
          (direction==='incoming'?'Entradas':'Saídas')+(status==='excluded'?' excluídas':' suprimidas por conciliação'),
          totals=>totals?.totals_by_disposition?.[status]?.[direction],
        ])),
      ].map(([name,read])=>[esc(name),monetary(read(data.before.currencies[currency]),currency,esc),
        monetary(read(data.after.currencies[currency]),currency,esc)]),esc)).join('')+'</section>';
}

function renderMetrics(data,esc){
  const keys=['adjusted_incoming','adjusted_outgoing','available_result','effective_income','net_consumption','gross_contributions',
    'saving_capacity','pending_incoming','pending_outgoing'];
  return Object.entries(data.currencies).map(([currency,totals])=>'<section aria-label="Indicadores '+esc(currency)+'"><h3>'+esc(currency)+'</h3>'+
    '<div class="of-adjusted-metrics">'+keys.map(key=>'<article '+(key==='available_result'?'class="of-adjusted-result"':'')+
      '><span>'+esc(metricNames[key])+'</span><strong>'+monetary(totals[key],currency,esc)+'</strong></article>').join('')+'</div>'+
    '<ul class="of-cash-rates">'+[['investment_rate','Aportes'],['consumption_rate','Consumo'],['saving_rate','Poupança']].map(
      ([key,label])=>'<li>'+label+' sobre receitas efetivas · '+financialPercent(totals[key]?.value,esc)+'</li>').join('')+'</ul></section>').join('');
}

function chart(data,esc){
  const series=Object.keys(data.currencies).map(currency=>{
    const points=data.months.filter(entry=>entry.currency===currency);
    const ceiling=points.reduce((largest,point)=>Math.max(largest,Math.abs(Number(point.totals.adjusted_incoming)),
      Math.abs(Number(point.totals.adjusted_outgoing))),1);
    const bars=privacyMode()==='visible'?'<div class="of-adjusted-chart" aria-hidden="true">'+points.map(point=>
      '<span>'+['adjusted_incoming','adjusted_outgoing'].map(key=>'<i class="'+key+'" style="--height:'+
        (Number.isFinite(ceiling)?Math.abs(Number(point.totals[key]))/ceiling*100:0)+'%"></i>').join('')+'</span>').join('')+'</div>':'';
    return '<section><h3>Evolução mensal · '+esc(currency)+'</h3>'+bars+
      table('Evolução mensal '+currency,['Competência','Entradas ajustadas','Saídas ajustadas','Resultado disponível'],
        points.map(point=>[esc(point.month),...['adjusted_incoming','adjusted_outgoing','available_result'].map(key=>monetary(point.totals[key],currency,esc))]),esc)+'</section>';
  });
  return series.join('');
}

function traceItems(data,esc){
  return table('Detalhamento da projeção',['Origem e regra','Competência e fatura','Valor original','Valor da linha','Tratamento'],
    data.items.map(item=>[
      '<details><summary>'+esc(item.category||human(item.nature))+'</summary><ul>'+
        item.sources.map(ref=>'<li>'+esc(ref.join(' · '))+'</li>').join('')+'</ul><p>'+esc(human(item.rule))+'</p>'+
        (item.link_id?'<p>Vínculo '+esc(item.link_id)+'</p>':'')+'</details>',
      esc(textDate(item.appropriation_date))+'<br><small>Origem '+esc(textDate(item.source_date))+
        (item.invoice_due_date?' · Fatura '+esc(textDate(item.invoice_due_date)):'')+'</small>',
      monetary(item.original_amount,item.currency,esc),monetary(item.amount,item.currency,esc),
      esc(human(item.disposition))+(item.reason?'<br><small>'+esc(human(item.reason))+'</small>':'')+
        (item.rule==='BILL_RESIDUAL'?'<br><small>Residual confirmado</small>':'')]),esc);
}

function diagnostic(data,esc){
  const diag=data.diagnostics;
  if(!diag)return '<p role="alert">O diagnóstico não foi retornado.</p>';
  const bridge=Object.entries(diag.bridge).flatMap(([currency,values])=>Object.entries(values).map(([direction,bridge])=>
    '<section><h4>'+esc(human(direction))+' · '+esc(currency)+'</h4><p>Bancário '+monetary(bridge.bank,currency,esc)+
    ' · Ajustado '+monetary(bridge.adjusted,currency,esc)+'</p>'+
    table('Composição da diferença '+currency,['Componente','Registros','Variação'],
      bridge.components.map(item=>[esc(human(item.code)),esc(item.count),monetary(item.amount,currency,esc)]),esc)+
    '<p>Diferença '+monetary(bridge.delta,currency,esc)+' · Sem explicação '+monetary(bridge.unexplained_delta,currency,esc)+'</p></section>')).join('');
  const coverage=diag.coverage,summary=coverage.summary;
  const amountRows=Object.entries(summary.financial_coverage).map(([currency,value])=>[esc(currency),
    monetary(value.eligible_total,currency,esc),monetary(value.detailed_total,currency,esc),financialPercent(value.detailed_ratio,esc),esc(value.comparable_invoices)]);
  const dimensionBlocks=Object.entries(coverage.dimensions).map(([dimension,rows])=>'<details><summary>'+esc(human(dimension))+'</summary>'+
    table('Cobertura por '+human(dimension),['Agrupamento','Faturas','Quantificados','Cobertura por valor'],
      rows.map(row=>[esc(row.key.filter(Boolean).join(' · ')||'Sem referência'),esc(row.invoice_count),
        percent(row.quantified_record_ratio,esc),Object.entries(row.financial_coverage).map(([c,v])=>esc(c)+' '+financialPercent(v.detailed_ratio,esc)).join(' · ')||'Indisponível']),esc)+'</details>').join('');
  const faturaRows=coverage.items.map(row=>[esc(row.institution||'Diário oficial')+'<br><small>'+esc(row.reference.join(' · '))+'</small>',
    esc(textDate(row.due_date)),esc(human(row.state)),monetary(row.observed_bill_total,row.currency,esc),
    monetary(row.detailed_value,row.currency,esc),monetary(row.residual,row.currency,esc),
    esc(row.payment_link_count)+' vínculos · '+esc(row.currency_issues)+' moeda · '+esc(row.temporal_issues)+' data · '+esc(row.undetermined_classifications)+' a classificar']);
  const payments=diag.payments;
  const comparisons=Object.entries(payments.policy_comparison).map(([currency,value])=>[esc(currency),
    monetary(value.inclusion_total,currency,esc),monetary(value.exclusion_total,currency,esc),
    monetary(value.separate_undetermined_total,currency,esc),monetary(value.current_provisional,currency,esc)]);
  const paymentRows=payments.items.map(row=>[esc(row.reference.join(' · '))+'<br><small>'+esc(textDate(row.source_date))+'</small>',
    esc(human(row.status)),monetary(row.amount,row.currency,esc),monetary(row.linked_amount,row.currency,esc),
    monetary(row.included_as_pending,row.currency,esc),monetary(row.unlinked_amount,row.currency,esc)]);
  return '<section class="panel of-adjusted-panel"><h3>Do bancário ao ajustado</h3>'+bridge+'</section>'+
    '<section class="panel of-adjusted-panel"><h3>Cobertura das faturas</h3><p>'+esc(summary.invoice_count)+' faturas · '+esc(summary.without_payment_link)+
    ' sem vínculo de pagamento · '+percent(summary.quantified_record_ratio,esc)+' dos registros observados com valor comparável.</p>'+
    '<ul class="of-adjusted-counts">'+Object.entries(summary.states).map(([state,count])=>'<li>'+esc(human(state))+' '+esc(count)+'</li>').join('')+'</ul>'+
    table('Cobertura por valor',['Moeda','Base elegível','Detalhado','Cobertura','Faturas comparáveis'],amountRows,esc)+
    dimensionBlocks+'<details open><summary>Faturas · '+esc(coverage.items.length)+' de '+esc(coverage.item_total)+'</summary>'+
    table('Faturas observadas',['Origem','Vencimento','Cobertura','Total observado','Detalhado','Residual','Verificação'],faturaRows,esc)+'</details></section>'+
    '<section class="panel of-adjusted-panel"><h3>Pagamentos sem vínculo comprovado</h3>'+
    '<p>O vínculo exige evidência. Valores em revisão aparecem aqui, inclusive os que aguardam conciliação fora do total ajustado.</p>'+
    table('Comparação das políticas',['Moeda','Incluir integralmente','Excluir integralmente','Indeterminado separado','Provisório hoje'],comparisons,esc)+
    '<details open><summary>Pagamentos · '+esc(payments.items.length)+' de '+esc(payments.item_total)+'</summary>'+
    table('Pagamentos observados',['Origem','Vínculo','Observado','Vinculado','Provisório no ajustado','Sem vínculo'],paymentRows,esc)+'</details></section>'+
    '<section class="panel of-adjusted-panel"><h3>Qualidade e evidências</h3><p>'+esc(data.quality.count)+' condições · '+esc(data.quality.stale_link_count)+' vínculos em revisão</p>'+
    '<ul>'+Object.entries(data.quality.by_reason).map(([code,count])=>'<li>'+esc(human(code))+' · '+esc(count)+'</li>').join('')+'</ul>'+
    '<details><summary>Amostra de condições</summary>'+table('Detalhamento de qualidade',['Origem','Condição','Data','Valor'],
      data.quality.items.map(row=>[esc(row.sources.map(ref=>ref.join(' · ')).join(' / ')),esc(human(row.reason)),
        esc(textDate(row.date||row.source_date)),monetary(row.amount,row.currency,esc)]),esc)+'</details></section>';
}

export function monthBounds(month){
  const [year,index]=month.split('-').map(Number);
  const last=new Date(Date.UTC(year,index,0)).getUTCDate();
  return {start:month+'-01',end:month+'-'+String(last).padStart(2,'0')};
}

export function mountAdjusted({panel,api,esc,navigation,state,today,catalog={},mode='adjusted',onBank,onPeriod,onDiagnosis}){
  const queries=createQueryGeneration(navigation);
  const dataRegion=document.createElement('div');
  const connections=catalog.connections||[],accounts=catalog.accounts||[];
  let data=null,lastQuery=null,retryPage=1,loading=false;
  panel.innerHTML='<section class="panel of-adjusted-panel"><h2>'+ (mode==='diagnostics'?'Diagnóstico da projeção':'Financeira ajustada')+
    '</h2><form class="of-adjusted-filters" aria-label="Filtros da projeção"><label>Período<select name="period">'+
    '<option value="month">Mensal</option><option value="year">Anual</option><option value="custom">Personalizado</option></select></label>'+
    '<label data-period="month">Competência<input type="month" name="month"></label><label data-period="year">Ano<input type="number" min="1900" max="9999" name="year"></label>'+
    '<label data-period="custom">De<input type="date" name="start"></label><label data-period="custom">Até<input type="date" name="end"></label>'+
    (connections.length?'<label>Instituição / conexão<select name="connection_id">'+opt('','Todas',esc)+
      connections.map(c=>opt(c.id,c.institution,esc)).join('')+'</select></label><label>Conta<select name="account_id"></select></label><label>Cartão<select name="card_id"></select></label>':'')+
    '<label>Moeda<input type="text" name="currency" pattern="all|[A-Z]{3}" maxlength="3" required></label>'+
    (mode==='adjusted'?'<details class="of-cash-filters"><summary>Categoria, subcategoria, natureza e ticker</summary><div class="form-grid">'+
    '<label>Categoria<input name="category" maxlength="120"></label><label>Subcategoria<input name="subcategory" maxlength="80"></label>'+
    '<label>Natureza<select name="nature"></select></label><label>Ticker<input name="ticker" maxlength="6"></label></div></details>':'')+
    '<div class="actions"><button type="submit">Consultar</button>'+
    (onBank?'<button type="button" class="quiet" data-open-banking>Ver visão bancária</button>':'')+'</div></form></section>';
  dataRegion.className='of-adjusted-content';dataRegion.setAttribute('aria-live','polite');panel.append(dataRegion);
  const form=panel.querySelector('form');
  const dimensions=['start','end','currency','connection_id','account_id','card_id','category','subcategory','nature','ticker'];
  const currentScope=()=>Object.fromEntries(dimensions.filter(key=>state[key]).map(key=>[key,state[key]]));
  const cashRoot=document.createElement('div');
  cashRoot.className='of-cash-root';cashRoot.hidden=true;
  const summaryRegion=document.createElement('div');
  dataRegion.before(summaryRegion,cashRoot);
  const cards=mode==='adjusted'?mountCards({root:cashRoot,host:panel,panel,api,esc,navigation,catalog,
    getScope:currentScope,refresh:()=>load(1,true),monetary,financialPercent}):null;
  if(form.elements.nature){
    form.elements.nature.innerHTML=opt('','Todas',esc)+Object.entries(natureNames).map(([key,label])=>opt(key,label,esc)).join('');
  }
  const periodFields=[...form.querySelectorAll('[data-period]')];
  function periodVisibility(){
    for(const label of periodFields){
      label.hidden=label.dataset.period!==form.elements.period.value;
      label.querySelector('input').required=!label.hidden;
    }
  }
  function accountOptions(){
    if(!form.elements.connection_id)return;
    const scoped=accounts.filter(account=>account.connection_id===form.elements.connection_id.value);
    for(const [field,product] of [['account_id','BANK'],['card_id','CREDIT']]){
      const select=form.elements[field];
      const choices=scoped.filter(account=>product==='CREDIT'?account.type==='CREDIT':account.type!=='CREDIT');
      select.innerHTML=opt('','Todos',esc)+choices.map(account=>opt(account.external_id,account.name||account.external_id,esc)).join('');
      select.disabled=!form.elements.connection_id.value;
    }
  }
  function sync(){
    const initial=monthBounds(today.slice(0,7));
    const start=state.start||initial.start,end=state.end||initial.end;
    Object.assign(form.elements.start,{value:start});
    Object.assign(form.elements.end,{value:end});
    form.elements.month.value=start.slice(0,7);
    form.elements.year.value=start.slice(0,4);
    form.elements.period.value=state.period||'month';
    form.elements.currency.value=state.currency||'BRL';
    if(form.elements.connection_id){
      form.elements.connection_id.value=state.connection_id||'';
      accountOptions();
      form.elements.account_id.value=state.account_id||'';
      form.elements.card_id.value=state.card_id||'';
    }
    for(const key of ['category','subcategory','nature','ticker'])if(form.elements[key])form.elements[key].value=state[key]||'';
    periodVisibility();
  }
  function read(){
    const f=form.elements,period=f.period.value;
    const dates=period==='month'?monthBounds(f.month.value):period==='year'?
      {start:f.year.value+'-01-01',end:f.year.value+'-12-31'}:{start:f.start.value,end:f.end.value};
    return {...dates,period,currency:f.currency.value,connection_id:f.connection_id?.value||'',
      account_id:f.account_id?.value||'',card_id:f.card_id?.value||'',
      ...Object.fromEntries(['category','subcategory','nature','ticker'].filter(key=>f[key]).map(key=>[key,f[key].value.trim()]))};
  }
  function paint(restoreFocus=false){
    if(!data||panel.hidden||!panel.isConnected)return;
    if(cards){
      summaryRegion.innerHTML=Object.keys(data.currencies).length?renderMetrics(data,esc):'<p class="empty">Nenhum fato disponível no recorte.</p>';
      cards.render(data);
    }
    const pager='<div class="actions" aria-label="Páginas dos fatos"><button class="quiet" data-page="previous"'+
      (data.page<=1?' disabled':'')+'>Anterior</button><span>Página '+esc(data.page)+' · '+esc(data.total)+' fatos</span>'+
      '<button class="quiet" data-page="next"'+(data.has_more?'':' disabled')+'>Próxima</button></div>';
    const coverage='<p class="muted">Período de '+esc(textDate(data.filters.start))+' a '+esc(textDate(data.filters.end))+
      ' · Cobertura do período não comprovada'+(data.quality.count?' · '+esc(data.quality.count)+' condições de qualidade':'')+
      (data.quality.stale_link_count?' · '+esc(data.quality.stale_link_count)+' vínculos em revisão':'')+'</p>';
    if(cards)summaryRegion.insertAdjacentHTML('afterbegin',coverage);
    dataRegion.innerHTML=cards?
      (onDiagnosis?'<button type="button" class="quiet" data-cash-diagnostics>Ver cobertura e qualidade</button>':'')+
      '<button type="button" class="quiet" data-cash-all>Ver todos os fatos</button>'+chart(data,esc):
      coverage+diagnostic(data,esc)+'<section class="panel of-adjusted-panel"><h3>Detalhamento</h3>'+traceItems(data,esc)+pager+'</section>';
    if(restoreFocus)dataRegion.querySelector('[data-page]:not(:disabled)')?.focus();
  }
  async function load(page=1,preserve=false){
    const params=new URLSearchParams({...currentScope(),page:String(page)});
    if(mode==='diagnostics')params.set('diagnostics','1');
    else params.set('view','cards');
    const request=String(params);
    if(loading&&lastQuery===request)return;
    const query=queries.begin();
    loading=true;lastQuery=request;retryPage=page;
    cards?.invalidate(preserve);
    summaryRegion.replaceChildren();
    dataRegion.setAttribute('aria-busy','true');
    dataRegion.innerHTML='<p role="status">Consultando projeção financeira…</p>'+
      (data?'<small>Último recorte concluído: '+esc(textDate(data.filters.start))+' a '+esc(textDate(data.filters.end))+'</small>':'');
    try{
      const result=await api('/open-finance/adjusted?'+params,{queryScope:query,signal:query.signal});
      if(!query.current()||!panel.isConnected)return;
      if(result?.contract!=='FINANCE-ADJUSTED/1'||!result.currencies||!Array.isArray(result.items))throw new Error('PROJECTION_RESPONSE_INVALID');
      data=result;paint(page!==1);
    }catch(_){
      if(query.current()&&panel.isConnected)dataRegion.innerHTML='<p role="alert">'+
        (_.code==='QUERY_BUDGET_EXCEEDED'?'A projeção excedeu o prazo. Reduza o período ou tente novamente.':'Não foi possível carregar a projeção.')+
        '</p>'+(data?'<p>Último resultado concluído para '+esc(textDate(data.filters.start))+' a '+esc(textDate(data.filters.end))+
        '. Indicadores de referência:</p>'+renderMetrics(data,esc):'')+'<button type="button" data-projection-retry>Tentar novamente</button>';
    }finally{
      if(query.current()){loading=false;dataRegion.removeAttribute('aria-busy');}
    }
  }
  form.elements.period.onchange=periodVisibility;
  if(form.elements.connection_id){
    form.elements.connection_id.onchange=accountOptions;
    form.elements.account_id.onchange=()=>{if(form.elements.account_id.value)form.elements.card_id.value='';};
    form.elements.card_id.onchange=()=>{if(form.elements.card_id.value)form.elements.account_id.value='';};
  }
  form.onsubmit=event=>{
    event.preventDefault();
    Object.assign(state,read());onPeriod?.(state);load();
  };
  panel.querySelector('[data-open-banking]')?.addEventListener('click',()=>onBank(state));
  dataRegion.addEventListener('click',event=>{
    const button=event.target.closest('button');
    if(button?.matches('[data-projection-retry]'))load(retryPage,true);
    if(button?.matches('[data-cash-diagnostics]'))onDiagnosis?.();
    if(button?.matches('[data-cash-all]'))cards?.showAll();
    if(button?.dataset.page&&data)load(data.page+(button.dataset.page==='next'?1:-1));
  });
  document.addEventListener('finance-privacy-changed',()=>{if(!loading&&!dataRegion.querySelector('[data-projection-retry]'))paint();},{signal:navigation?.signal});
  return {open(){sync();Object.assign(state,read());load();},close(){queries.cancel();loading=false;cards?.close();}};
}
