import {createQueryGeneration} from './query-generation.js';
import {dateBR} from './privacy.js';
import {classificationDetail,mountClassification} from './open-finance-classification-ui.js';

const groups={
  salary:'Salários',proceeds:'Rendimentos de investimentos',family_contribution:'Contribuição familiar',other_income:'Outras receitas',
  withdrawals:'Resgates de investimentos',capital_returns:'Devoluções de capital',
  adjustment_incoming:'Ajustes de entrada',pending_incoming:'Entradas a classificar',
  consumption:'Consumo',contributions:'Aportes em investimentos',
  adjustment_outgoing:'Ajustes de saída',pending_outgoing:'Saídas a classificar',
};
const denominators={
  effective_income:'receitas efetivas', net_consumption:'consumo',
  adjusted_incoming:'entradas ajustadas', adjusted_outgoing:'saídas ajustadas',
};
const receiptGroups=new Set(['salary','proceeds','family_contribution','other_income']);
const groupKey=(currency,direction,group)=>JSON.stringify([currency,direction,group]);
const countLabel=(count,esc)=>esc(count)+(count===1?' fato':' fatos');
const categoryKey=node=>node.category_id?'id:'+node.category_id:'name:'+(node.category||'');

export function mountCards({root,host,panel,api,esc,navigation,catalog,getScope,refresh,monetary,financialPercent}){
  const queries=createQueryGeneration(navigation);
  const central=mountClassification({host,panel,api,esc,catalog,navigation,getScope,reload:refresh,anchor:root});
  const expanded=new Set();
  let current=null,drill=null,previous=null,options=[],pending=null;
  const keyOf=(kind,id)=>JSON.stringify([kind,id]);
  function disclosure(kind,id,label,content){
    const key=keyOf(kind,id);
    return '<details class="of-cash-disclosure" data-cash-expansion="'+esc(key)+'"'+(expanded.has(key)?' open':'')+
      '><summary>'+label+'</summary><div class="of-cash-children">'+content+'</div></details>';
  }
  function detailButton(title,filters){
    const index=options.push({title,filters})-1;
    return '<button type="button" class="quiet" data-cash-drill="'+index+'">'+esc(title)+'</button>';
  }
  function caption(label,amount,currency,ratio,denominator,count){
    return '<span><strong>'+esc(label)+'</strong><small>'+financialPercent(ratio,esc)+(ratio==null?' · base: ':' de ')+esc(denominators[denominator])+
      (count==null?'':' · '+countLabel(count,esc))+'</small></span><strong>'+monetary(amount,currency,esc)+'</strong>';
  }
  function showCard(card,categories,children){
    const {currency,direction}=card,incoming=direction==='incoming';
    function section(row){
      const key=groupKey(currency,direction,row.group),title=groups[row.group];
      const listed=(categories.get(key)||[]).map(node=>{
        const category=node.category||'Sem categoria';
        const id=JSON.stringify([key,categoryKey(node)]);
        const subs=(children.get(id)||[]).map(child=>
          '<li><div>'+caption(child.subcategory||'Sem subcategoria',child.amount,currency,child.ratio,child.denominator)+'</div>'+
          detailButton('Movimentações de '+(child.subcategory||'Sem subcategoria'),child.drilldown)+'</li>').join('');
        return disclosure('category',id,caption(category,node.amount,currency,node.ratio,node.denominator),
          detailButton('Movimentações de '+category,node.drilldown)+(subs?'<ul class="of-cash-subcategories">'+subs+'</ul>':''));
      }).join('');
      return disclosure('group',key,caption(title,row.amount,currency,row.ratio,row.denominator,row.count),
        detailButton('Movimentações de '+title,{currency,direction,group:row.group})+listed);
    }
    const rows=card.groups.filter(row=>row.count||row.group.startsWith('pending_'));
    const receipts=incoming?'<div class="of-cash-major"><h4>Receitas efetivas</h4><strong>'+
      monetary(card.effective_income,currency,esc)+'</strong></div>'+rows.filter(row=>receiptGroups.has(row.group)).map(section).join(''):'';
    const rest=rows.filter(row=>!receiptGroups.has(row.group)).map(section).join('');
    return '<section class="panel of-cash-card" aria-label="'+(incoming?'De onde veio ':'Para onde foi ')+esc(currency)+'">'+
      '<div class="of-cash-header"><div><h3>'+(incoming?'De onde veio':'Para onde foi')+'</h3><span>'+esc(currency)+'</span></div>'+
      '<div><small>'+(incoming?'Entradas ajustadas':'Saídas ajustadas')+'</small><strong>'+monetary(card.total,currency,esc)+'</strong></div></div>'+
      receipts+(incoming&&rest?'<h4>Outras entradas e pendências</h4>':'')+rest+
      '<footer>'+detailButton(incoming?'Entradas ignoradas':'Saídas ignoradas',{currency,direction,disposition:'excluded'})+
      '<span>'+countLabel(card.excluded_count,esc)+' · '+monetary(card.excluded_count?card.excluded_amount:null,currency,esc)+'</span></footer></section>';
  }
  function prepare(data){
    const parents=new Map(),children=new Map();
    for(const node of data.hierarchy.categories){
      const key=groupKey(node.currency,node.direction,node.group);
      if(!parents.has(key))parents.set(key,[]);
      parents.get(key).push(node);
    }
    for(const node of data.hierarchy.items){
      const key=JSON.stringify([groupKey(node.currency,node.direction,node.group),categoryKey(node)]);
      if(!children.has(key))children.set(key,[]);
      children.get(key).push(node);
    }
    return {parents,children};
  }
  const detailArea=document.createElement('section');
  detailArea.className='panel of-cash-detail';
  detailArea.hidden=true;
  root.after(detailArea);
  detailArea.setAttribute('aria-live','polite');
  function paintDetails(data){
    if(!drill)return;
    const {title}=drill;
    detailArea.innerHTML='<header class="of-cash-header"><h3>'+esc(title)+'</h3><button type="button" class="quiet" data-cash-close>Fechar</button></header>'+
      '<p>'+countLabel(data.total,esc)+' · '+(Object.entries(data.totals).map(([currency,value])=>monetary(value,currency,esc)).join(' · ')||'Valor indisponível')+'</p>'+
      (data.items.length?'<ul class="of-cash-facts">'+data.items.map((item,index)=>{
        const row=item.movement,description=row?.description||item.category||groups[item.group]||item.rule;
        return '<li><article><div><strong>'+esc(description)+'</strong><p>'+esc(item.category||'Sem categoria')+
          (item.subcategory?' · '+esc(item.subcategory):'')+(item.ticker?' · '+esc(item.ticker):'')+
          ' · '+esc(item.appropriation_date?dateBR(item.appropriation_date):'Data indisponível')+'</p></div>'+
          '<strong>'+monetary(item.amount,item.currency,esc)+'</strong></article>'+
          '<details><summary>Detalhes e origens</summary><p>Fato da projeção · '+esc(item.reason||item.rule)+'</p>'+
          '<ul>'+item.sources.map(source=>'<li>'+esc(source.join(' · '))+'</li>').join('')+'</ul>'+
          (item.invoice_due_date?'<p>Vencimento '+esc(dateBR(item.invoice_due_date))+'</p>':'')+
          (row?'<p>Registro importado · '+monetary(row.amount,row.currency,esc)+'</p>'+classificationDetail(row,esc):'')+'</details>'+
          (row?'<div class="actions"><label><input type="checkbox" data-cash-select="'+index+'" aria-label="Selecionar '+esc(description)+'"> Selecionar</label>'+
            '<button type="button" class="quiet" data-cash-quick="'+index+'">Ações rápidas</button></div>':'')+'</li>';
      }).join('')+'</ul>':'<p class="empty">Nenhum fato no recorte.</p>')+
      '<nav class="actions" aria-label="Páginas do detalhamento"><button class="quiet" data-cash-page="-1"'+(data.page<=1?' disabled':'')+
      '>Anterior</button><span>Página '+esc(data.page)+'</span><button class="quiet" data-cash-page="1"'+(!data.has_more?' disabled':'')+'>Próxima</button></nav>';
    detailArea.querySelectorAll('[data-cash-select]').forEach(input=>central.bindSelection(input,data.items[Number(input.dataset.cashSelect)].movement));
  }
  function closeDetails(){
    queries.cancel();
    drill=previous=pending=null;
    detailArea.hidden=true;
    detailArea.replaceChildren();
  }
  async function loadDetail(page=1){
    if(!current||!drill)return;
    const request=drill,snapshot=current.snapshot;
    if(pending?.request===request&&pending.page===page)return;
    const query=queries.begin();
    pending={request,page};
    detailArea.hidden=false;
    detailArea.innerHTML='<header class="of-cash-header"><h3>'+esc(request.title)+'</h3><button type="button" class="quiet" data-cash-close>Fechar</button></header>'+
      '<p role="status">Consultando movimentações…</p>';
    const params=new URLSearchParams({...getScope(),...request.filters,view:'facts',snapshot,page:String(page),page_size:'20'});
    if(!params.has('disposition'))params.set('disposition','included');
    try{
      const result=await api('/open-finance/adjusted?'+params,{queryScope:query,signal:query.signal});
      if(!query.current()||current?.snapshot!==snapshot)return;
      if(result?.contract!=='FINANCE-ADJUSTED/1'||result.snapshot!==snapshot)throw Object.assign(new Error(),{code:'PROJECTION_STALE'});
      previous={page,result};paintDetails(result);
      detailArea.querySelector('h3').setAttribute('tabindex','-1');
      detailArea.querySelector('h3').focus({preventScroll:true});
    }catch(error){
      if(!query.current())return;
      detailArea.innerHTML='<p role="alert">'+(error.code==='PROJECTION_STALE'?'O recorte mudou. Atualize os cards antes de consultar os detalhes.':
        error.code==='QUERY_BUDGET_EXCEEDED'?'O detalhamento excedeu o prazo. Reduza o período ou tente novamente.':'Não foi possível consultar o detalhamento.')+'</p>'+
        '<button class="quiet" data-cash-'+(error.code==='PROJECTION_STALE'?'refresh':'retry')+'="'+page+'">'+
        (error.code==='PROJECTION_STALE'?'Atualizar cards':'Tentar novamente')+'</button> <button class="quiet" data-cash-close>Fechar</button>';
    }finally{
      if(query.current())pending=null;
    }
  }
  root.addEventListener('toggle',event=>{
    const node=event.target;
    if(!node.dataset.cashExpansion)return;
    if(node.open)expanded.add(node.dataset.cashExpansion);else expanded.delete(node.dataset.cashExpansion);
  },true);
  root.addEventListener('click',event=>{
    const button=event.target.closest('[data-cash-drill]');
    if(!button||!current)return;
    const selected=options[Number(button.dataset.cashDrill)];
    if(pending?.request===selected)return;
    drill=selected;
    previous=null;
    loadDetail();
  });
  detailArea.addEventListener('click',event=>{
    const button=event.target.closest('button');
    if(!button)return;
    if(button.hasAttribute('data-cash-close'))closeDetails();
    else if(button.hasAttribute('data-cash-refresh'))refresh();
    else if(button.dataset.cashRetry)loadDetail(Number(button.dataset.cashRetry));
    else if(button.dataset.cashPage&&previous)loadDetail(previous.page+Number(button.dataset.cashPage));
    else if(button.dataset.cashQuick&&previous)central.quick(previous.result.items[Number(button.dataset.cashQuick)].movement);
  });
  return {
    invalidate(preserve=false){
      queries.cancel();
      current=pending=previous=null;
      root.hidden=true; detailArea.hidden=true;
      if(!preserve){closeDetails();expanded.clear();central.clearSelection();}
    },
    render(data){
      if(current===data)return;
      current=data;
      options=[];
      const {parents,children}=prepare(data);
      const content=data.cards.length?data.cards.map(card=>showCard(card,parents,children)).join(''):
        ['De onde veio','Para onde foi'].map(title=>'<section class="panel of-cash-card"><h3>'+title+
          '</h3><p class="empty">Nenhum valor disponível neste recorte.</p></section>').join('');
      root.innerHTML='<div class="of-cash-grid">'+content+'</div>'+
        (data.hierarchy.truncated||data.hierarchy.categories_truncated?'<p>Hierarquia limitada. Abra os fatos do grupo para consultar o recorte completo.</p>':'');
      root.hidden=false;
      if(drill)loadDetail(previous?.page||1);
    },
    showAll(){
      drill={title:'Fatos da projeção',filters:{disposition:'all'}};
      previous=null;loadDetail();
    },
    close(){queries.cancel();pending=null;central.close();},
  };
}
