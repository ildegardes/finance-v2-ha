import {bankMoney,dateBR,privacyMode} from './privacy.js';
import {flowIcon as icon,graphScale,nodeIcon,renderGraph} from './finance-sankey-graph.js';

export const views = {
  economic:['Fluxo Econômico','Receitas efetivas, consumo e capacidade de poupança'],
  cash:['Fluxo de Caixa','Entradas, saídas e variação líquida na projeção ajustada'],
  categories:['Categorias e Subcategorias','Composição do consumo por categoria efetiva'],
  details:['Lançamentos','Fatos financeiros e sua origem no período selecionado'],
  comparison:['Comparação entre Períodos','Fluxos econômicos na mesma moeda e escala'],
  quality:['Qualidade Financeira','Cobertura, classificação e conciliação dos fatos financeiros'],
};
export const labels = {
  salary:'Salários',family_contribution:'Contribuição familiar',other_income:'Outras receitas',proceeds:'Proventos',consumption:'Consumo líquido',
  withdrawals:'Resgates',capital_returns:'Restituições de capital',
  effective_income:'Receitas efetivas',net_consumption:'Consumo líquido',saving_capacity:'Capacidade de poupança',
  saving_rate:'Taxa de poupança',adjusted_incoming:'Entradas ajustadas',adjusted_outgoing:'Saídas ajustadas',
  available_result:'Variação líquida de caixa',contributions:'Aportes brutos',gross_contributions:'Aportes brutos',
  net_contributions:'Aportes líquidos',pending_incoming:'Entradas pendentes',pending_outgoing:'Saídas pendentes',
  adjustment_incoming:'Ajustes de entrada',adjustment_outgoing:'Ajustes de saída',coverage:'Cobertura histórica',
  PARTIAL_OR_UNPROVEN:'Parcial ou não comprovada',UNPROVEN:'Não comprovada',CLASSIFIED:'Classificado',
  CONFIRMED:'Conciliado',UNLINKED:'Sem vínculo',PENDING:'Pendente',COMPLETE:'Completas',EMPTY:'Vazias',
  UNSPECIFIED:'Finalidade não informada',LEGACY_GENERIC:'Finalidade legada genérica',UNAVAILABLE:'Indisponível',included:'Incluídos',
  excluded:'Excluídos',suppressed:'Suprimidos',NOT_POSTED:'Movimento não efetivado',
  PAYMENT_FALLBACK_UNPROVEN:'Pagamento sem fallback comprovado',REVERSAL_COUNTERPART_UNPROVEN:'Contrapartida de estorno não comprovada',
  BILL_RESIDUAL_UNPROVEN:'Residual de fatura não comprovado',CARD_CREDIT_KIND_UNPROVEN:'Tipo do crédito em cartão não comprovado',
  CARD_BILL_DATE_OR_CURRENCY_UNPROVEN:'Data ou moeda de fatura não comprovada',
  OWN_TRANSFER_COUNTERPART_UNOBSERVED:'Contrapartida de transferência não observada',BILL_PAYMENT_COVERAGE_GAP:'Lacuna na cobertura da fatura',
};
const number = value => value==null?'Indisponível':new Intl.NumberFormat('pt-BR').format(value);
export const name = key => key==null?'Indisponível':labels[key]||key;
export const currencyValue = (amount,currency) => amount==null?'Indisponível':privacyMode()==='visible'?bankMoney(amount,currency):'••••••';
const percent = v => v==null?'Indisponível':privacyMode()==='visible'?new Intl.NumberFormat('pt-BR',{style:'percent',maximumFractionDigits:2}).format(Number(v)):'•••';
const points = v => v==null?'Indisponível':privacyMode()==='visible'?`${number(Number(v))} p.p.`:'•••';
export const period = date => date.start===date.end?dateBR(date.start):`${dateBR(date.start)} a ${dateBR(date.end)}`;
const detailsKeys=['source_date','appropriation_date','invoice_due_date','description','institution','account_label','nature',
  'category','subcategory','classification_state','purpose','reconciliation','amount','currency'];
export const detailColumns=['Data','Competência','Vencimento','Descrição','Instituição','Conta ou cartão','Natureza',
  'Categoria','Subcategoria','Classificação','Finalidade','Conciliação','Valor','Moeda'];

export function detailRow(row,value){
  return detailsKeys.map(key=>{
    if(key==='amount')return value(row.amount,row.currency);
    if(key.endsWith('_date'))return dateBR(row[key]);
    if(key==='purpose'&&row.group==='family_contribution'&&(!row.purpose||row.purpose==='UNSPECIFIED'))return name(row.group);
    if(key==='purpose'&&typeof row[key]==='object')return name(row[key]?.state);
    if(key==='classification_state'&&row.classification_review==='CONFIRMED')return 'Classificação confirmada';
    return name(row[key]);
  });
}

export function renderView(data,{esc,state}){
  const {mode,totals,currency,quality,coverage}=data;
  const money = raw => currencyValue(raw,currency);
  const e = value => esc(String(value??'Indisponível'));
  const value = key => key==='saving_rate'?percent(totals[key]?.value):money(totals[key]);

  const metrics = rows => `<div class="sk-kpis">${rows.map(([title,raw,tone='income',glyph='money',delta])=>
    `<article class="sk-kpi"><span class="sk-emblem sk-${tone}">${icon(glyph)}</span><div><span>${e(title)}</span><strong>${e(raw)}</strong>${delta?`<small>${e(delta)}</small>`:''}</div></article>`).join('')}</div>`;
  const box = (title,body,tone='income',glyph='leaf') => `<section class="sk-box sk-${tone}"><h3>${icon(glyph)} ${e(title)}</h3>${body}</section>`;
  const entries = rows => `<dl class="sk-entries">${rows.map(([key,amount])=>`<div><dt>${e(key)}</dt><dd>${e(amount)}</dd></div>`).join('')}</dl>`;
  const table = (headers,rows,caption) => `<div class="sk-table-scroll" tabindex="0" aria-label="${e(caption)}"><table class="sk-table"><caption class="sk-sr">${e(caption)}</caption><thead><tr>${headers.map(h=>`<th scope="col">${e(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(cell=>`<td>${typeof cell==='object'&&cell!==null?cell.markup:e(cell)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  const button = (caption,attr,raw) => ({markup:`<button type="button" class="sk-inline" ${attr}="${e(raw)}">${e(caption)}</button>`});
  const graph = (value,prefix='main',scale) => {
    if(!value)return '';
    const contextual=prefix==='context';
    const selected=contextual?state.child||state.selection:mode==='categories'?value.selected:null;
    const visible=renderGraph(value,{esc,currency,scale,title:contextual?'Composição do consumo no período':views[mode][0],
      prefix,selected,variant:contextual?'context':mode==='comparison'?'paired':'primary'});
    const fallback=value.fallback_reason||privacyMode()==='full'||!visible;
    const reason=value.fallback_reason==='CATEGORY_CREDIT_REQUIRES_TABLE'?'Créditos identificados aparecem com sinal na tabela.':
      value.fallback_reason?'A composição assinada está disponível na tabela.':
      privacyMode()==='full'?'Gráfico oculto no modo de privacidade total.':'';
    return `<div class="sk-figure">${visible?`<div class="sk-graph-scroll" tabindex="0" aria-label="Diagrama com rolagem horizontal">${visible}</div>`:''}
      ${reason?`<p class="sk-notice">${reason}</p>`:''}<details class="sk-data" ${fallback?'open':''}><summary>Ver dados em tabela</summary>${table(
      ['Componente','Valor','Base do percentual','Participação','Fatos'],
      value.nodes.map(node=>[node.selection||node.calculation||node.id==='others'?button(node.label,'data-sk-table-node',prefix+'|'+node.id):node.label,
        money(node.amount),node.denominator_amount==null?'—':money(node.denominator_amount),percent(node.ratio),number(node.count)]),
      'Dados do diagrama')}</details></div>`;
  };
  const highlights=(title,note,items)=>items.length?`<section class="sk-highlights" aria-label="${e(title)}">
    <header>${icon('bars')}<div><h3>${e(title)}</h3><small>${e(note)}</small></div></header>
    <ul>${items.map(([label,amount,glyph])=>`<li>${icon(glyph)}<div><span>${e(label)}</span><strong>${e(amount)}</strong></div></li>`).join('')}</ul></section>`:'';
  const cards = keys => entries(keys.map(key=>[name(key),value(key)]));
  const calculation = (key,bundle=data,chart='main') => {
    const formula=bundle.calculations?.[key];
    if(!formula)return '';
    return `<details class="sk-data" data-sk-calculation="${e(chart+'|'+key)}"><summary>Como se calcula ${e(name(key).toLowerCase())}</summary>${entries(
      [...formula.terms,key].map(term=>[name(term),currencyValue(bundle.totals[term]??bundle.totals.by_group[term],bundle.currency)]))}
      <p>${formula.terms.map(term=>e(name(term))).join(formula.operation==='addition'?' + ':' − ')}.</p>
      ${key==='available_result'?'<p>A variação do período é calculada sobre os movimentos observados. Saldos e crédito contratado exigem evidência própria.</p>':''}</details>`;
  };
  const revenue = (bundle,chart='main',only) => Object.entries(bundle.revenue_hierarchy||{})
    .filter(([group,item])=>(!only||only===group)&&item.categories.length)
    .map(([group,item])=>`<details class="sk-data" ${only?'open':''}><summary>${e(name(group))} · ${e(money(item.amount))}</summary>
      ${table(['Categoria','Valor','Fatos'],item.categories.map(row=>[
        button(row.label,'data-sk-revenue',[chart,group,row.id].join('|')),money(row.amount),number(row.count)
      ]),'Categorias de receita')}</details>`).join('');
  const qc = box('Qualidade financeira',entries([[name('coverage'),name(coverage.state)],
    ['Ocorrências no período',number(quality.count)],['Vínculos obsoletos',number(quality.stale_link_count)],
    ...(mode==='cash'?[['Supressões de pagamento de fatura',money(totals.breakdown.reconciled_bill_payments)]]:[])]),'income','check');
  const econKeys=['effective_income','net_consumption','saving_capacity','saving_rate'];
  const cashKeys=['adjusted_incoming','adjusted_outgoing','available_result'];
  const econ=(delta={})=>metrics(econKeys.map((key,i)=>[name(key),value(key),['income','consumption','saving','income'][i],
    ['money','cart','save','leaf'][i],delta[key]]));
  const selector=state.selection ? data.hierarchy?.nodes.find(n=>n.id===state.selection) : null;

  if(mode==='economic'||mode==='cash'){
    const adjusted=mode==='cash';
    const share = data.graph?.nodes.find(node=>node.id==='adjusted_outgoing')?.ratio;
    const kpis=adjusted?metrics([...cashKeys.map((key,i)=>[name(key),value(key),['income','consumption','saving'][i],
      ['money','cart','bars'][i]]),['Participação das saídas nas entradas',percent(share),'income','leaf']]):econ();
    const focus=adjusted?data.graph.nodes.filter(item=>item.denominator==='adjusted_outgoing'&&item.count>0):
      (data.hierarchy?.nodes.filter(item=>item.column===1)??[]);
    const summary=focus.filter(item=>item.ratio!=null).slice(0,5).map(item=>[item.label,percent(item.ratio),nodeIcon(item)]);
    return `${kpis}${graph(data.graph)}<div class="sk-panels">
      ${box(adjusted?'Visão de caixa':'Visão econômica',cards(adjusted?cashKeys:econKeys)+calculation(adjusted?'available_result':'saving_capacity')+(adjusted?'':calculation('effective_income'))+revenue(data),'income','money')}
      ${box(adjusted?'Estrutura das saídas':'Fluxo ajustado',cards(adjusted?['net_consumption','gross_contributions','adjustment_outgoing','pending_outgoing']:cashKeys),'consumption','switch')}
      ${qc}</div>${highlights(adjusted?'Saídas em destaque':'Categorias em destaque',
        adjusted?'Participação nas saídas ajustadas':'Participação no consumo líquido',summary)}`;
  }
  if(mode==='categories'){
    const selected=selector||data.hierarchy.nodes.find(n=>n.id===data.hierarchy.selected);
    const children=data.hierarchy.nodes.filter(n=>n.column===2);
    return `${metrics([[name('effective_income'),value('effective_income')],[name('net_consumption'),value('net_consumption'),'consumption','cart'],
      ['Participação do consumo nas receitas',percent(totals.consumption_rate?.value),'income','leaf']])}
      ${graph(data.hierarchy)}${data.hierarchy.has_others||state.expanded==='1'?`<button class="sk-inline" type="button" data-sk-expand>${state.expanded==='1'?'Recolher categorias':'Expandir demais categorias'}</button>`:''}
      <div class="sk-panels">${box('Categoria selecionada',selected?entries([[selected.label,money(selected.amount)],['Fatos',number(selected.count)]])
        +`<button type="button" class="sk-inline" data-sk-detail="${e(selected.id)}">Ver lançamentos</button>`:'<p>Sem consumo no período.</p>')}
      ${box('Detalhamento',entries(children.map(item=>[item.label,money(item.amount)])),'consumption','switch')}${qc}</div>`;
  }
  if(mode==='details'){
    const details=data.details;
    const group=data.hierarchy.nodes.find(n=>n.id===state.child);
    const revenueGroup=data.revenue_hierarchy?.[state.group];
    const revenueCategory=revenueGroup?.categories.find(row=>row.id===state.selection);
    const crumb=[state.group?name(state.group):state.direction==='incoming'?'Entradas':state.direction==='outgoing'?'Saídas':'Todos os fatos',revenueGroup?revenueCategory?.label:selector?.label,group?.label].filter(Boolean);
    const stacked=(main,...lines)=>({markup:`<strong class="sk-cell-main">${e(main)}</strong>${lines.map(line=>`<small>${e(line)}</small>`).join('')}`});
    const rows=details.items.map(row=>{
      const [date,competence,due,description,institution,account,nature,category,subcategory,classification,purpose,reconciliation,amount,code]=
        detailRow(row,(raw,currencyCode)=>currencyValue(raw,currencyCode||currency));
      return [stacked(date,'Competência '+competence,'Vencimento '+due),stacked(description,nature),stacked(institution,account),
        stacked(category,subcategory),stacked(classification,purpose),reconciliation,stacked(amount,code),
        {markup:`<details><summary>Rastrear</summary><dl><dt>Fato</dt><dd>${e(row.id.slice(0,12))}</dd>
        <dt>Fontes</dt><dd>${e(row.sources?.map(source=>source[0]).join(' · ')||'Indisponível')}</dd><dt>Regra</dt><dd>${e(name(row.rule||row.reason))}</dd>
        <dt>Valor original</dt><dd>${e(currencyValue(row.original_amount,row.currency||currency))}</dd>
        <dt>Disposição</dt><dd>${e(name(row.disposition))}</dd></dl>
        ${row.sources?.[0]?.[0]==='OF_TRANSACTION'?'<a href="#open-finance?view=flow">Abrir Movimentações</a>':''}</details>`}];
    });
    return `<nav class="sk-breadcrumb" aria-label="Hierarquia do fluxo"><button type="button" class="sk-inline" data-sk-previous>Voltar ao fluxo</button> ${crumb.map(e).join(' › ')}</nav>
      ${metrics([['Total da seleção',money(details.selection_total)],['Subtotal da página',money(details.page_total),'consumption'],
        [state.reason?'Ocorrências filtradas':'Fatos filtrados',number(details.total),'income','bars'],['Intervalo de competências',details.competence_range?period(details.competence_range):'Indisponível','income','switch']])}
      ${revenueGroup?revenue(data,'main',state.group):selector?`<section class="sk-context" aria-label="Composição do consumo no período">
        <h3>Composição do consumo no período</h3>${graph(data.hierarchy,'context')}</section>`:''}
      ${rows.length?`<div class="sk-ledger">${table(['Datas','Descrição','Instituição e conta','Categoria','Classificação','Conciliação','Valor','Auditoria'],rows,'Lançamentos')}</div>`:'<p class="sk-notice">Nenhum lançamento corresponde a esta seleção.</p>'}
      <div class="sk-pagination"><button type="button" class="sk-inline" data-sk-page="${details.page-1}" ${details.page<=1?'disabled':''}>Anterior</button>
      <span>Página ${number(details.page)}</span><button type="button" class="sk-inline" data-sk-page="${details.page+1}" ${details.has_more?'':'disabled'}>Próxima</button></div>
      <div class="sk-panels">${box('Seleção',entries([['Total',money(details.selection_total)],['Subtotal da página',money(details.page_total)]]))}
      ${box('Competência financeira',entries([['Período',period(data.period)],['Moeda',currency]]),'consumption','switch')}${qc}</div>`;
  }
  if(mode==='comparison'){
    const comparison=data.comparison, before=comparison.first, changes=comparison.deltas;
    const scale=graphScale([before.graph,data.graph]);
    const delta = Object.fromEntries(econKeys.map(key=>[key,key==='saving_rate'?points(changes[key].percentage_points):
      `${money(changes[key].absolute)} · ${percent(changes[key].relative)} vs. A`]));
    const baselines=econKeys.map(key=>[name(key),key==='saving_rate'?percent(before.totals[key]?.value):money(before.totals[key]),
      value(key),delta[key]]);
    const ranking=(items)=>entries(items.slice(0,5).map(row=>[row.label,money(row.absolute)]));
    const changesBand=[...comparison.increases.slice(0,2),...comparison.decreases.slice(0,2)]
      .map(item=>[item.label,money(item.absolute),nodeIcon({id:item.id,label:item.label})]);
    return `${econ(delta)}<p class="sk-scale-note">Escala monetária comum · A ${e(name(before.coverage.state))} · B ${e(name(coverage.state))}</p>
      <div class="sk-compare"><section><h3>A · ${e(period(before.period))}</h3>${graph(before.graph,'first',scale)}${calculation('saving_capacity',before,'first')}${calculation('effective_income',before,'first')}${revenue(before,'first')}</section>
      <section><h3>B · ${e(period(data.period))}</h3>${graph(data.graph,'main',scale)}${calculation('saving_capacity')}${calculation('effective_income')}${revenue(data)}</section></div>
      <div class="sk-panels">${box('Síntese comparativa',table(['Indicador','Período A','Período B','Variação'],baselines,'Síntese'))}
      ${box('Variações por categoria',`<h4>Maiores aumentos</h4>${ranking(comparison.increases)}<h4>Maiores reduções</h4>${ranking(comparison.decreases)}`,'consumption','switch')}${qc}</div>
      ${highlights('Variações em destaque','Diferença monetária de B em relação a A',changesBand)}`;
  }
  const reasons=Object.entries(quality.by_reason).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
  const ceiling=Math.max(1,...reasons.map(([,value])=>value));
  const mapEntries=object=>entries(Object.entries(object||{}).map(([key,value])=>[name(key),number(value)]));
  return `${metrics([['Fatos financeiros',number(data.count)],['Ocorrências de diagnóstico',number(quality.count),'consumption','bars'],
    ['Vínculos obsoletos',number(quality.stale_link_count),'income','switch'],
    ['Invariantes financeiros',quality.invariants.balanced?'Balanceados':'Com diferenças','income','check']])}
    <div class="sk-quality-grid">
    ${box('Cobertura e coletas',entries([['Cobertura histórica',name(coverage.state)]])+mapEntries(coverage.collection_counts))}
    ${box('Diagnóstico de lançamentos',reasons.length?`<ul class="sk-reasons">${reasons.map(([code,count])=>`<li>${button(name(code),'data-sk-issue',code).markup}<meter min="0" max="${ceiling}" value="${count}" aria-label="${e(name(code))}"></meter><strong>${number(count)}</strong></li>`).join('')}</ul>`:'<p>Sem ocorrências no recorte.</p>','consumption','bars')}
    ${box('Pendências financeiras',cards(['pending_incoming','pending_outgoing'])+
      (quality.bridge?`<h4>Ponte bruta para ajustada</h4>${entries(Object.entries(quality.bridge).map(([direction,item])=>
      [direction==='incoming'?'Diferença nas entradas':'Diferença nas saídas',money(item.delta)]))}`:''))}
    ${box('Classificação dos fatos',mapEntries(quality.classifications)+mapEntries(quality.purposes))}
    ${box('Auditoria de conciliação','<button type="button" class="sk-inline" data-sk-audit>Buscar candidatos no recorte</button><div data-sk-audit-result role="status"></div>','income','check')}
    ${box('Conciliação dos fatos',mapEntries(quality.reconciliation)+entries([['Supressões de pagamento de fatura',money(totals.breakdown.reconciled_bill_payments)]]),'consumption','switch')}
    ${box('Integridade financeira',entries([['Invariantes do recorte',quality.invariants.balanced?'Balanceados':'Com diferenças'],
      ['Diferenças de projeção',number(quality.invariants.differences.length)]]))}</div>`;
}
