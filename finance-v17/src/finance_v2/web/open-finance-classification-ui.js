import {bankMoney,dateBR,privacyMode} from './privacy.js';
import {categoryLabel,countBR,institutionName} from './open-finance-labels.js';
import {createQueryGeneration} from './query-generation.js';
import {financialPreviewSummary} from './open-finance-adjusted.js';
import {mountFinanceBatches} from './open-finance-batches.js';

const endpoint='/open-finance/classification/';
export const natureNames={
  INCOME:'Receita pessoal ou operacional',EXPENSE:'Despesa',SALARY:'Salário',INVESTMENT_INCOME:'Receita de investimento',
  APPLICATION:'Aplicação financeira',REDEMPTION:'Resgate financeiro',CAPITAL_RETURN:'Restituição de capital',
  INVESTMENT_SETTLEMENT:'Liquidação de operação de investimento',OWN_TRANSFER:'Transferência entre contas próprias',
  SETTLEMENT:'Liquidação de obrigação',CARD_PAYMENT:'Pagamento de fatura',BORROWING:'Crédito recebido',
  DEBT_PRINCIPAL:'Amortização de dívida',CHARGE:'Juros e encargos',TAX:'Tributo',REVERSAL:'Estorno',
  AUTOMATIC_APPLICATION:'Aplicação automática',AUTOMATIC_REDEMPTION:'Resgate automático',ADJUSTMENT:'Ajuste financeiro',
  INTERNAL:'Movimentação interna',UNKNOWN:'Natureza não estabelecida',
};
export const originNames={MANUAL:'Manual',CUSTOM:'Regra personalizada',NATIVE:'Regra nativa',PROVIDER:'Provedor',UNCLASSIFIED:'Sem classificação'};
export const reviewNames={CONFIRMED:'Confirmada',SUGGESTED:'Sugerida',CONFLICT:'Em conflito',UNCLASSIFIED:'A revisar'};
const directionNames={incoming:'Entrada',outgoing:'Saída',unknown:'Direção não estabelecida'};
const batchNames={apply:'Alteráveis',manual:'Decisões manuais protegidas',conflict:'Conflitos',unchanged:'Já classificadas',ineligible:'Revisão necessária'};
const actionNames={MANUAL:'Classificação manual',BATCH:'Aplicação em lote',UNDO:'Reversão'};
const matchNames={exact:'Texto normalizado igual',original:'Texto original igual',contains:'Contém expressão',prefix:'Prefixo por palavra',literal_prefix:'Prefixo literal',terms:'Todos os termos',suffix:'Termina com'};
const participationNames={DEFAULT:'Política padrão',INCLUDE:'Incluir explicitamente',EXCLUDE:'Ignorar explicitamente'};
export const proventNames={dividend:'Dividendos',interest_equity:'Juros sobre capital próprio',distribution:'Rendimentos',
  fund_distribution:'Rendimentos de FIIs',fixed_income:'Rendimentos de renda fixa',automatic:'Aplicação automática',other:'Outros proventos'};

const message=error=>({
  CLASSIFICATION_STALE:'Os dados mudaram. Atualize a consulta e simule outra vez.',
  CLASSIFICATION_SCOPE_REQUIRED:'Informe uma conexão e uma condição de descrição.',
  CLASSIFICATION_SCOPE_UNAVAILABLE:'A conexão está fora do escopo selecionado.',
  QUERY_BUDGET_EXCEEDED:'A simulação excedeu o prazo. A proposta continua disponível para nova tentativa.',
  CLASSIFICATION_LIMIT:'A operação excedeu o limite. Reduza o intervalo ou revise as regras.',
  CLASSIFICATION_EMPTY_SELECTION:'A seleção não contém movimentações POSTED alteráveis.',
  CLASSIFICATION_DECISION_REQUIRED:'Informe a natureza e a categoria para o grupo sem sugestão.',
  CLASSIFICATION_INVALID:'Revise os campos informados.',
  CLASSIFICATION_CONFIRMATION_REQUIRED:'Confirme explicitamente a operação.',
  FORBIDDEN:'Entre com uma sessão do proprietário.',
})[error?.code]||'Não foi possível concluir a operação. Tente novamente.';

export function classificationDetail(row,esc){
  const value=row.classification;
  if(!value)return '';
  const original=row.original_category,contract=row.classification_contract;
  return '<dl class="of-class-fields"><div><dt>Categoria original</dt><dd>'+esc(original?.name||'Sem categoria')+'</dd></div>'+
    '<div><dt>Natureza</dt><dd>'+esc(natureNames[value.nature])+'</dd></div>'+
    '<div><dt>Origem</dt><dd>'+esc(originNames[value.origin])+'</dd></div>'+
    '<div><dt>Revisão</dt><dd>'+esc(reviewNames[value.review])+'</dd></div>'+
    (value.rule_id?'<div><dt>Regra e condição</dt><dd>'+esc(value.rule_id)+' · revisão '+esc(value.rule_revision)+' · '+esc(value.condition||'')+'</dd></div>':'')+
    (value.conflicts?.length?'<div><dt>Regras em conflito</dt><dd>'+esc(value.conflicts.join(', '))+'</dd></div>':'')+
    (contract?'<div><dt>Participação</dt><dd>'+esc(contract.included?'Incluída':'Ignorada')+' · '+esc(participationNames[contract.participation])+'</dd></div>':'')+
    (contract?.exclusion_reason?'<div><dt>Motivo da exclusão</dt><dd>'+esc(contract.exclusion_reason)+'</dd></div>':'')+
    (value.subcategory?'<div><dt>Subcategoria</dt><dd>'+esc(value.subcategory)+'</dd></div>':'')+
    (value.asset?'<div><dt>Ativo</dt><dd>'+esc(value.asset)+'</dd></div>':'')+
    (value.note?'<div><dt>Observação</dt><dd>'+esc(value.note)+'</dd></div>':'')+'</dl>';
}

function financial(value,currency,esc){
  if(value==null||!/^[A-Z]{3}$/.test(currency||''))return 'Indisponível';
  if(privacyMode()!=='visible')return '<span aria-label="Valor oculto">••••••</span>';
  return '<span data-private-financial data-private-mask="neutral">'+esc(bankMoney(value,currency))+'</span>';
}

export function mountClassification({host,panel,api,esc,catalog,navigation,getScope,reload,anchor=null}){
  const section=document.createElement('section');
  section.hidden=!anchor;
  section.className='panel of-class-center';
  section.innerHTML='<h3>Classificação financeira</h3><div class="actions"><button type="button" class="quiet" data-rules>Gerenciar regras</button><button type="button" class="quiet" data-audit>Auditoria e reversão</button><button type="button" data-bulk>Classificação em massa</button><button type="button" class="quiet" data-edit-selection disabled>Classificar selecionadas</button><button type="button" class="quiet" data-subcategories>Nova subcategoria</button></div><div data-class-status aria-live="polite"></div><div data-class-groups></div><div data-class-management></div>';
  (anchor||panel.querySelector('[data-flow-result]')).before(section);
  const operational=document.createElement('button');
  operational.type='button';
  operational.className='quiet';
  operational.textContent='Sugestões de conciliação';
  operational.onclick=showOperationalReconciliation;
  section.querySelector('.actions').append(operational);
  const status=section.querySelector('[data-class-status]');
  const groupPanel=section.querySelector('[data-class-groups]');
  const manager=section.querySelector('[data-class-management]');
  const queries=createQueryGeneration(navigation);
  let catalogPromise=null,editor=null,lastCenter=null,pending=false,classificationCatalog={};
  const selected=new Map();
  const selectionInputs=new Map();
  const selectionButton=section.querySelector('[data-edit-selection]');
  const opt=(value,text)=>'<option value="'+esc(value)+'">'+esc(text)+'</option>';
  const choices=(options)=>Object.entries(options).map(([key,label])=>opt(key,label)).join('');
  const post=(path,body)=>api(endpoint+path,{method:'POST',body});
  const identity=row=>({connection_id:row.connection_id,account_id:row.account_id,transaction_id:row.external_id});
  const selectionStatus=()=>{
    selectionButton.disabled=!selected.size;
    selectionButton.textContent=selected.size?'Classificar selecionadas ('+selected.size+')':'Classificar selecionadas';
  };
  function bindSelection(input,row){
    const key=JSON.stringify(identity(row));
    const oldInput=selectionInputs.get(key);
    if(oldInput?.isConnected&&oldInput!==input)oldInput.checked=selected.has(key);
    selectionInputs.set(key,input);
    input.checked=selected.has(key);
    input.onchange=()=>{
      if(input.checked&&selected.size>=100){input.checked=false;report('Selecione no máximo 100 movimentações.',true);return;}
      if(input.checked)selected.set(key,{identity:identity(row),event:row.classification.event??null});
      else selected.delete(key);
      if(oldInput?.isConnected)oldInput.checked=input.checked;
      selectionStatus();
    };
  }
  function clearSelection(){
    selected.clear();
    for(const input of selectionInputs.values())input.checked=false;
    selectionInputs.clear();
    selectionStatus();
  }
  function projectionScope(){
    const scope=getScope(),projection={start:scope.start,end:scope.end,
      currency:/^[A-Z]{3}$/.test(scope.currency)&&scope.currency!=='ALL'?scope.currency:'all'};
    for(const key of ['connection_id','account_id','card_id','institution','category','category_id','subcategory','subcategory_id','nature','ticker']){
      if(scope[key])projection[key]=String(scope[key]);
    }
    if(scope.history==='1')projection.history='1';
    if(!projection.connection_id){
      delete projection.account_id;
      delete projection.card_id;
    }
    if(!anchor&&scope.product==='CREDIT'&&projection.account_id){
      projection.card_id=projection.account_id;
      delete projection.account_id;
    }
    return projection;
  }
  const rowSelection=row=>[{identity:identity(row),event:row.classification.event??null}];
  function acceptCatalog(data){
    classificationCatalog=data;
    catalog.finance_categories=data.finance_categories||[];
    return data;
  }
  const categoryOptions=(current=null)=>opt('','Categoria textual')+(classificationCatalog.categories||[])
    .filter(row=>row.active||row.id===current)
    .map(row=>opt(row.id,row.name+(row.active?'':' (inativa)'))).join('');
  function impactMarkup(data){
    return '<p>Impacto direto na seleção. Faturas e conciliação serão avaliadas na projeção financeira.</p>'+
      '<ul class="of-category-list">'+(data?.groups||[]).map(row=>{
        const account=catalog.accounts.find(a=>a.connection_id===row.connection_id&&a.external_id===row.account_id);
        return '<li><div><strong>'+esc(institutionName(row.institution))+' · '+esc(account?.name||'Conta')+' · '+
          esc(directionNames[row.direction]||row.direction)+'</strong><br><small>'+esc(row.currency||'Moeda indisponível')+' · '+
          esc(row.count)+' movimentos · '+financial(row.amount,row.currency,esc)+' · inclusão antes '+
          financial(row.included_before,row.currency,esc)+' · depois '+financial(row.included_after,row.currency,esc)+
          (row.unavailable_amounts?' · '+esc(row.unavailable_amounts)+' valores indisponíveis':'')+'</small></div></li>';
      }).join('')+'</ul>';
  }
  const report=(text,error=false)=>{status.innerHTML='<p role="'+(error?'alert':'status')+'">'+esc(text)+'</p>'};
  if(catalog.snaptrade_enabled){
    const review=document.createElement('details');
    review.innerHTML='<summary>Atividades da corretora a revisar</summary><div aria-live="polite" data-broker-review></div>';
    section.append(review);
    const area=review.querySelector('[data-broker-review]');
    const results={REVIEW:'A revisar',CAPITAL:'Operação de investimento',TRANSFER:'Transferência patrimonial',
      CORPORATE_ACTION:'Evento corporativo',DIVIDEND:'Dividendo',INTEREST:'Juros',TAX:'Retenção ou tributo',
      FEE:'Taxa',REINVESTMENT:'Reinvestimento'};
    let samples=[],version=0;
    const refresh=async()=>{
      const current=++version,scope=getScope(),query=new URLSearchParams({provider:'SNAPTRADE',view:'activities',kind:'OWNER_REVIEW'});
      for(const key of ['start','end'])if(scope[key])query.set(key,scope[key]);
      try{
        const data=await api('/open-finance/portfolio?'+query);
        if(current!==version||!review.open||!host.isConnected)return;
        samples=data.items;
        area.innerHTML=samples.map((row,index)=>'<form class="of-presentation" data-broker-event="'+index+'">'+
          '<p>'+esc(row.institution)+' · '+esc(row.label)+' · '+esc(row.provider_kind)+' · '+esc(row.description)+'</p>'+
          '<label>Classificação<select name="kind">'+Object.entries(results).map(([key,label])=>
            '<option value="'+key+'" '+(key===row.kind?'selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label>'+
          '<label><input type="checkbox" required> Confirmo a regra para este tipo e texto nesta conta</label>'+
          '<button>Salvar regra SnapTrade</button></form>').join('')||'<p>Nenhuma atividade para revisar no período.</p>';
      }catch(error){if(current===version)area.textContent=message(error);}
    };
    review.addEventListener('toggle',()=>{if(review.open)refresh();else version++;});
    area.onsubmit=async event=>{
      event.preventDefault();
      const form=event.target,row=samples[Number(form.dataset.brokerEvent)],button=form.querySelector('button');
      button.disabled=true;
      try{
        await api('/open-finance/portfolio/activity-rule',{method:'POST',
          body:{account_id:row.account_id,activity_id:row.activity_id,kind:form.elements.kind.value}});
        report('Regra SnapTrade salva.');
        await refresh();
      }catch(error){report(message(error),true);}
      finally{button.disabled=false;}
    };
  }
  function getCatalog(){
    if(!catalogPromise)catalogPromise=api(endpoint+'catalog').catch(error=>{catalogPromise=null;throw error});
    return catalogPromise;
  }
  function closeEditor(){
    if(editor?.open)editor.close();
  }
  function dialog(title,content){
    closeEditor();
    const box=document.createElement('dialog');
    box.className='of-class-dialog';
    box.setAttribute('aria-labelledby','of-class-dialog-title');
    box.innerHTML='<h3 id="of-class-dialog-title">'+esc(title)+'</h3>'+content+'<div data-editor-message aria-live="polite"></div>';
    host.append(box);
    box.addEventListener('close',()=>box.remove(),{once:true});
    editor=box;
    box.showModal();
    box.querySelector('[data-close-editor]')?.addEventListener('click',()=>box.close());
    return box;
  }
  function outcomeFields(result={},extra=false){
    const names=[...new Set([...((catalog.finance_categories)||[]),'Pagamento de fatura','Aplicação financeira','Salário','Rendimentos de investimentos'])];
    return '<label>Participação nos indicadores<select name="participation">'+choices(participationNames)+'</select></label>'+
      '<label>Motivo da exclusão<input name="exclusion_reason" maxlength="256" value="'+esc(result.exclusion_reason||'')+'"></label>'+
      '<label>Categoria do catálogo<select name="category_id">'+categoryOptions(result.category_id)+'</select></label>'+
      '<label>Categoria Finance V17<input required maxlength="120" list="of-finance-categories" name="category" value="'+esc(result.category||'')+'"></label>'+
      '<datalist id="of-finance-categories">'+names.map(name=>opt(name,name)).join('')+'</datalist>'+
      '<label>Natureza financeira<select name="nature">'+choices(natureNames)+'</select></label>'+
      '<details class="of-class-options"><summary>Mais detalhes da classificação</summary><div class="form-grid">'+
      '<label>Subcategoria do catálogo<select name="subcategory_id"></select></label>'+
      '<label>Subcategoria<input name="subcategory" maxlength="80" value="'+esc(result.subcategory||'')+'"></label>'+
      '<label>Produto de investimento<input name="investment" maxlength="80" value="'+esc(result.investment||'')+'"></label>'+
      '<label>Tipo de provento<select name="provent">'+opt('','Não informado')+choices(proventNames)+'</select></label>'+
      '<label>Código de ativo<input name="asset" maxlength="6" pattern="'+esc(classificationCatalog.ticker_pattern||'.{5,6}')+'" value="'+esc(result.asset||'')+'" placeholder="Ex.: B3SA3"></label>'+
      '<label>Observação<input name="note" maxlength="256" value="'+esc(result.note||'')+'"></label>'+
      '<label class="of-history-choice"><input type="checkbox" name="principal_only" '+(result.principal_only?'checked':'')+'> Confirmo que este resgate contém somente principal</label>'+
      (extra?'<label><input type="checkbox" name="extract_asset" '+(result.extract_asset?'checked':'')+'> Extrair ticker da descrição</label>'+
        '<label>Revisão<select name="review">'+opt('CONFIRMED','Confirmada')+opt('SUGGESTED','Sugerida')+'</select></label>':'')+'</div></details>';
  }
  function outcome(form){
    const result={category:form.elements.category.value,nature:form.elements.nature.value};
    for(const name of ['subcategory','investment','provent','asset','note','review']){
      if(form.elements[name]?.value)result[name]=name==='asset'?form.elements[name].value.toUpperCase():form.elements[name].value;
    }
    for(const name of ['category_id','subcategory_id']){
      if(form.elements[name]?.value)result[name]=Number(form.elements[name].value);
    }
    result.participation=form.elements.participation.value;
    if(result.participation==='EXCLUDE')result.exclusion_reason=form.elements.exclusion_reason.value;
    if(form.elements.extract_asset?.checked){result.extract_asset=true;delete result.asset;}
    if(result.nature==='REDEMPTION'&&form.elements.principal_only.checked)result.principal_only=true;
    return result;
  }
  function setOutcome(form,result){
    form.elements.participation.value=result?.participation||'DEFAULT';
    form.elements.category_id.value=result?.category_id||'';
    const refreshSubcategories=()=>{
      const cid=Number(form.elements.category_id.value);
      form.elements.subcategory_id.innerHTML=opt('','Subcategoria textual')+(classificationCatalog.subcategories||[])
        .filter(row=>row.category_id===cid&&(row.active||row.id===result?.subcategory_id))
        .map(row=>opt(row.id,row.name+(row.active?'':' (inativa)'))).join('');
    };
    form.elements.category_id.onchange=()=>{
      const category=(classificationCatalog.categories||[]).find(row=>String(row.id)===form.elements.category_id.value);
      if(category)form.elements.category.value=category.name;
      refreshSubcategories();
    };
    refreshSubcategories();
    form.elements.subcategory_id.value=result?.subcategory_id||'';
    form.elements.subcategory_id.onchange=()=>{
      const subcategory=(classificationCatalog.subcategories||[]).find(row=>String(row.id)===form.elements.subcategory_id.value);
      if(subcategory)form.elements.subcategory.value=subcategory.name;
    };
    const participation=()=>{
      const excluded=form.elements.participation.value==='EXCLUDE';
      form.elements.exclusion_reason.disabled=!excluded;
      form.elements.exclusion_reason.required=excluded;
    };
    form.elements.participation.onchange=participation;
    participation();
    if(form.elements.extract_asset){
      const ticker=()=>{form.elements.asset.disabled=form.elements.extract_asset.checked;};
      form.elements.extract_asset.onchange=ticker;
      ticker();
    }
    form.elements.nature.value=result?.nature||'UNKNOWN';
    form.elements.provent.value=result?.provent||'';
    if(form.elements.review)form.elements.review.value=result?.review==='SUGGESTED'?'SUGGESTED':'CONFIRMED';
    const adapt=()=>{
      form.elements.provent.disabled=form.elements.nature.value!=='INVESTMENT_INCOME';
      if(form.elements.provent.disabled)form.elements.provent.value='';
      form.elements.principal_only.disabled=form.elements.nature.value!=='REDEMPTION';
    };
    form.elements.nature.onchange=adapt;
    adapt();
  }
  function dialogSubmit(box,form,handler){
    form.onsubmit=async event=>{
      event.preventDefault();
      if(pending)return;
      pending=true;
      const button=form.querySelector('button[type=submit]');
      if(button)button.disabled=true;
      const progress=box.querySelector('[data-editor-message]');
      progress.textContent='Processando…';
      try {await handler();progress.textContent='';}
      catch(error){
        progress.innerHTML='<p role="alert">'+esc(message(error))+'</p>';
      } finally {
        if(button)button.disabled=false;
        pending=false;
      }
    };
  }
  async function edit(row,preview=!!anchor){
    try{acceptCatalog(await getCatalog());}catch(error){report(message(error),true);return;}
    if(!host.isConnected||panel.hidden)return;
    const actual=row.classification||{};
    const title='Classificar movimentação';
    const box=dialog(title,'<p><strong>'+esc(row.description_original||row.description||'Descrição indisponível')+'</strong></p>'+
      '<p>'+esc(institutionName(row.institution))+' · '+esc(row.account_name||'Conta')+' · '+esc(dateBR(row.date))+
      ' · '+esc(directionNames[row.direction]||'Direção não estabelecida')+' · '+financial(row.amount,row.currency,esc)+'</p>'+
      classificationDetail(row,esc)+'<form class="form-grid">'+outcomeFields({...actual,category:actual.category||categoryLabel(row.category)})+
      '<div class="actions"><button type="submit">'+(preview?'Simular classificação':'Salvar nesta movimentação')+'</button><button type="button" class="quiet" data-rule-from-row>Criar regra</button><button type="button" data-close-editor class="quiet">Cancelar</button></div></form>');
    const form=box.querySelector('form');
    setOutcome(form,actual);
    form.querySelector('[data-rule-from-row]').onclick=()=>{
      if(!form.reportValidity())return;
      const initial=outcome(form);
      delete initial.asset;
      ruleEditor(null,row,initial);
    };
    if(preview){
      const target=document.createElement('div');box.querySelector('[data-editor-message]').before(target);
      previewSelection(box,form,target,rowSelection(row),()=>outcome(form),true);
    }else dialogSubmit(box,form,async()=>{
      await post('manual',{identity:identity(row),event:actual.event??null,decision:outcome(form)});
      box.close();report('Classificação individual salva.');reload();
    });
  }
  async function ruleFromRow(row){
    await getCatalog().then(acceptCatalog);
    if(!host.isConnected||panel.hidden)return;
    const source=row.classification;
    const decision={...source,category:source.category||categoryLabel(row.category)};
    delete decision.asset;
    ruleEditor(null,row,decision);
  }
  function ruleEditor(rule,row,result=rule?.result||{}){
    const source=rule?.conditions||{};
    const defaultConnection=source.connection_id||row?.connection_id||getScope().connection_id||'';
    const connections=catalog.connections.filter(item=>item.enabled&&!item.historical||item.id===defaultConnection);
    const markup='<form class="form-grid"><label>Nome da regra<input name="name" required maxlength="120" value="'+esc(rule?.name||result.category||'')+'"></label>'+
      '<label>Descrição da regra<input name="explanation" maxlength="400" value="'+esc(rule?.description||'')+'"></label>'+
      '<label>Instituição / conexão<select name="connection_id" required>'+opt('','Selecione')+connections.map(item=>opt(item.id,institutionName(item.institution))).join('')+'</select></label>'+
      '<label>Conta<select name="account_id"></select></label>'+
      '<label>Movimentos de<select name="product">'+opt('BANK','Contas')+opt('CREDIT','Cartões')+'</select></label>'+
      '<label>Direção<select name="direction">'+opt('','Todas')+choices(directionNames)+'</select></label>'+
      '<label>Moeda<input name="currency" maxlength="3" pattern="[A-Z]{3}" value="'+esc(source.currency||row?.currency||getScope().currency||'BRL')+'"></label>'+
      '<label>Correspondência<select name="match" aria-describedby="of-match-help">'+choices(matchNames)+'</select>'+
      '<small id="of-match-help">Prefixo por palavra exige espaço ou fim após o trecho. Prefixo literal aceita texto colado. Use um trecho específico e confira a prévia.</small></label>'+
      '<label>Descrição a comparar<input name="description" required maxlength="600" value="'+esc(source.description||row?.description_original||row?.description||'')+'"></label>'+
      '<label>Valor mínimo<input inputmode="decimal" name="min_amount" data-money-input value="'+esc(source.min_amount||'')+'"></label>'+
      '<label>Valor máximo<input inputmode="decimal" name="max_amount" data-money-input value="'+esc(source.max_amount||'')+'"></label>'+
      '<label>Contraparte exata<input maxlength="256" name="counterparty" value="'+esc(source.counterparty||'')+'"></label>'+
      '<label>Prioridade<input name="priority" type="number" min="0" max="999" required value="'+esc(rule?.priority??100)+'"></label>'+
      '<details class="of-class-options"><summary>Condições adicionais</summary><div class="form-grid">'+
      '<label>Categoria original<select name="original_category">'+opt('','Todas')+opt('missing','Sem categoria')+
      catalog.categories.filter(item=>item.external_id).map(item=>opt('pluggy:'+item.external_id,item.display_name_pt||item.original_name||'Categoria não identificada')).join('')+'</select></label>'+
      '<label>Tipo de operação informado<input name="operation" maxlength="150" value="'+esc(source.operation||'')+'"></label></div></details>'+
      outcomeFields(result,true)+
      '<label class="of-history-choice"><input name="enabled" type="checkbox" '+(rule?.enabled!==false?'checked':'')+'> Regra ativa</label>'+
      '<label>Aplicação<select name="scope" aria-label="Aplicação">'+opt('future','Movimentações futuras')+opt('history','Somente histórico após simulação')+opt('both','Histórico após simulação e movimentações futuras')+'</select></label>'+
      '<div class="actions"><button type="submit">Salvar regra</button><button type="button" data-close-editor class="quiet">Cancelar</button></div></form>';
    const box=dialog(rule?'Editar regra':'Criar regra',markup),form=box.querySelector('form');
    form.elements.connection_id.value=defaultConnection;
    function accountOptions(){
      const id=form.elements.connection_id.value;
      form.elements.account_id.innerHTML=opt('','Todas as contas')+catalog.accounts.filter(account=>account.connection_id===id).map(account=>opt(account.external_id,account.name||'Conta')).join('');
    }
    form.elements.connection_id.onchange=accountOptions;
    accountOptions();
    form.elements.account_id.value=source.account_id||row?.account_id||'';
    form.elements.product.value=source.product||row?.product||'BANK';
    form.elements.match.value=source.match||'exact';
    form.elements.original_category.value=source.category||'';
    form.elements.direction.value=source.direction||row?.direction||'';
    form.elements.scope.value=rule?.prospective===false?'history':'future';
    setOutcome(form,result);
    dialogSubmit(box,form,async()=>{
      const entry=new FormData(form);
      const conditions={connection_id:entry.get('connection_id'),description:entry.get('description'),match:entry.get('match')};
      for(const name of ['account_id','product','direction','currency','operation','min_amount','max_amount','counterparty']){
        if(entry.get(name))conditions[name]=entry.get(name);
      }
      if(entry.get('original_category'))conditions.category=entry.get('original_category');
      for(const name of ['connector_id','optional_prefix'])if(source[name])conditions[name]=source[name];
      if(!rule&&row?.classification?.connector_id&&conditions.connection_id===row.connection_id)
        conditions.connector_id=row.classification.connector_id;
      const scope=entry.get('scope'),definition={name:entry.get('name'),description:entry.get('explanation'),
        priority:Number(entry.get('priority')),enabled:form.elements.enabled.checked,prospective:scope!=='history',
        conditions,result:outcome(form)};
      const saved=await post('rule',{...(rule?{id:rule.id}:{}),revision:rule?.revision||0,rule:definition,
        history:getScope().history==='1'});
      catalogPromise=null;
      box.close();report('Regra salva.');
      if(scope!=='future'&&definition.enabled)previewEditor({...definition,...saved});
      else{
        reload();
        if(!section.hidden)showRules();
      }
    });
  }
  async function editSelection(row=null){
    const selection=row?rowSelection(row):[...selected.values()];
    if(!selection.length)return;
    acceptCatalog(await getCatalog());
    if(!host.isConnected||panel.hidden)return;
    const box=dialog(row?'Ações rápidas':'Classificar movimentações selecionadas','<p>'+esc(selection.length)+' movimentações selecionadas.</p>'+
      (row?'<p>'+esc(row.description||'Descrição indisponível')+'</p>':'')+
      '<form class="form-grid"><label>Categoria do catálogo<select name="category_id">'+categoryOptions()+'</select></label>'+
      '<label>Subcategoria do catálogo<select name="subcategory_id"></select></label>'+
      '<label>Participação<select name="participation">'+opt('','Preservar')+opt('DEFAULT','Remover exclusão manual · política padrão')+opt('INCLUDE','Incluir explicitamente')+opt('EXCLUDE','Ignorar movimentação')+'</select></label>'+
      '<label>Motivo da exclusão<input name="exclusion_reason" maxlength="256"></label>'+
      '<details class="span-2"><summary>Natureza e categorias textuais</summary><div class="form-grid">'+
      '<label>Natureza<select name="nature">'+opt('','Preservar')+choices(natureNames)+'</select></label>'+
      '<label>Categoria textual<input name="category" maxlength="120"></label>'+
      '<label>Subcategoria<input name="subcategory" maxlength="80"></label></div></details>'+
      '<div class="actions"><button type="submit">Simular seleção</button>'+
      (row?'<button type="button" class="quiet" data-advanced>Editor avançado</button><button type="button" class="quiet" data-rule-from-row>Criar regra</button>':'')+
      '<button type="button" class="quiet" data-close-editor>Cancelar</button></div>'+
      '</form><div data-preview aria-live="polite"></div>');
    const form=box.querySelector('form'),target=box.querySelector('[data-preview]');
    const updateSubcategories=()=>{
      const cid=Number(form.elements.category_id.value);
      form.elements.subcategory_id.innerHTML=opt('','Preservar ou informar texto')+(classificationCatalog.subcategories||[])
        .filter(row=>row.category_id===cid).map(row=>opt(row.id,row.name)).join('');
    };
    form.elements.category_id.onchange=updateSubcategories;
    updateSubcategories();
    if(row){
      form.querySelector('[data-advanced]').onclick=()=>edit(row,true);
      form.querySelector('[data-rule-from-row]').onclick=()=>ruleFromRow(row).catch(error=>report(message(error),true));
    }
    previewSelection(box,form,target,selection,()=>{
      const decision={};
      for(const key of ['nature','category','subcategory','participation','exclusion_reason']){
        if(form.elements[key].value)decision[key]=form.elements[key].value;
      }
      for(const key of ['category_id','subcategory_id']){
        if(form.elements[key].value)decision[key]=Number(form.elements[key].value);
      }
      return decision;
    });
  }
  function previewSelection(box,form,target,selection,decision,replace=false){
    let revision=0;
    form.addEventListener('input',()=>{revision++;target.replaceChildren();});
    dialogSubmit(box,form,async()=>{
      const before=revision;
      target.replaceChildren();
      const body={selection,decision:decision(),projection:projectionScope(),...(replace?{replace:true}:{})};
      const response=await post('batch-preview',body);
      if(!box.open||before!==revision)return;
      const describe=decision=>esc(decision.category||'Sem categoria')+' · '+esc(natureNames[decision.nature]||decision.nature)+
        ' · '+esc(participationNames[decision.participation])+(decision.exclusion_reason?' · '+esc(decision.exclusion_reason):'');
      target.innerHTML='<p>'+esc(response.applicable)+' movimentações alteráveis.</p>'+
        (response.start?'<p>Período da seleção '+esc(dateBR(response.start))+' a '+esc(dateBR(response.end))+'</p>':'')+
        impactMarkup(response.impact)+financialPreviewSummary(response.adjusted,esc)+'<ul class="of-category-list">'+response.items.map(item=>
          '<li>'+describe(item.previous)+' → '+describe(item.proposed)+'</li>').join('')+'</ul>'+
        '<form><label class="of-history-choice"><input type="checkbox" required> Confirmo a classificação da seleção</label>'+
        '<button type="submit" '+(!response.applicable?'disabled':'')+'>Aplicar à seleção</button></form>';
      dialogSubmit(box,target.querySelector('form'),async()=>{
        const result=await post('batch-apply',{...body,digest:response.digest,financial_digest:response.financial_digest,confirmed:true});
        clearSelection();box.close();report(result.applied+(result.applied===1?' classificação salva.':' classificações salvas.'));reload();
      });
    });
  }
  function showBulk(){
    const initial=getScope(), pageSize=20;
    const confidenceNames={HIGH:'Alta',MEDIUM:'Média',LOW:'Baixa'};
    const reasons={HISTORICAL_RULE:'Regra atual aplicada em simulação histórica',NATIVE_PATTERN:'Padrão nativo',
      CONFIRMED_HISTORY:'Histórico confirmado',HISTORICAL_RULE_CONFLICT:'Regras históricas conflitantes',
      PROSPECTIVE_RULE_CONFLICT:'Regras prospectivas conflitantes',HISTORY_CONFLICT:'Histórico conflitante',
      GENERIC_DESCRIPTION:'Descrição genérica',NO_EVIDENCE:'Evidência insuficiente',
      ASSET_NOT_IDENTIFIED:'Ativo ausente',ASSET_AMBIGUOUS:'Ativo ambíguo',RULE_REQUIRES_REVIEW:'Regra requer revisão'};
    const box=dialog('Classificação em massa','<form class="form-grid"><label>De<input type="date" name="start" value="'+
      esc(initial.start||'')+'"></label><label>Até<input type="date" name="end" value="'+esc(initial.end||'')+
      '"></label><label>Instituição<select name="connection_id">'+opt('','Todas')+
      catalog.connections.map(item=>opt(item.id,institutionName(item.institution))).join('')+
      '</select></label><label>Produto<select name="product">'+choices({'':'Todos',BANK:'Conta bancária',CREDIT:'Cartão'})+
      '</select></label><label>ID da conta ou cartão<input name="account_id" maxlength="200"></label>'+
      '<label>Natureza<select name="nature">'+opt('','Todas')+choices(natureNames)+'</select></label>'+
      '<label>Confiança<select name="confidence">'+opt('','Todas')+choices(confidenceNames)+'</select></label>'+
      '<label>Ordenar por<select name="order">'+choices({count:'Quantidade',amount:'Valor por moeda',confidence:'Confiança'})+
      '</select></label><div class="actions"><button type="submit">Consultar pendências</button>'+
      '<button type="button" class="quiet" data-close-editor>Fechar</button></div></form>'+
      '<div data-bulk-content></div><div data-bulk-preview></div>');
    const form=box.querySelector('form'),content=box.querySelector('[data-bulk-content]'),target=box.querySelector('[data-bulk-preview]');
    const selected=new Map(),excluded=new Map();
    let query,offset=0,revision=0;
    function clearPreview(){revision++;target.replaceChildren();}
    form.addEventListener('input',()=>{
      selected.clear();excluded.clear();content.replaceChildren();clearPreview();
    });
    function compactCounts(counts){
      return '<p>'+countBR.format(counts.POSTED||0)+' POSTED · '+countBR.format(counts.PENDING||0)+' PENDING · '+
        countBR.format(counts.protected||0)+' protegidas · '+countBR.format(counts.covered||0)+' compatíveis com regras</p>';
    }
    async function loadPage(){
      const generation=revision;
      const data=await post('bulk/groups',{...query,offset,limit:pageSize});
      if(!box.open||generation!==revision)return;
      content.innerHTML=compactCounts(data.counts)+'<div class="actions">'+
        '<button type="button" data-bulk-coverage>Ver cobertura das regras</button>'+
        '<button type="button" data-bulk-high>Simular alta confiança</button>'+
        '<button type="button" data-bulk-selected>Simular grupos selecionados</button></div>'+
        '<div data-bulk-rules></div><ul class="of-category-list">'+data.items.map(item=>
          '<li><label><input type="checkbox" data-select-group="'+esc(item.id)+'" '+(selected.has(item.id)?'checked':'')+
          '> '+esc(item.description)+'</label> · '+countBR.format(item.count)+' · '+financial(item.amount,item.currency,esc)+
          '<p>'+esc(institutionName(item.institution))+' · '+esc(confidenceNames[item.confidence])+
          ' · '+esc(reasons[item.reason]||item.reason)+'</p>'+
          '<label>Natureza<select data-group-nature="'+esc(item.id)+'">'+opt('','Usar sugestão')+choices(natureNames)+
          '</select></label><label>Categoria<input maxlength="120" data-group-category="'+esc(item.id)+'" value="'+
          esc(selected.get(item.id)?.decision?.category||item.decision?.category||'')+'"></label>'+
          '<button type="button" class="quiet" data-expand-group="'+esc(item.id)+'">Movimentações</button>'+
          '<div data-group-items></div></li>').join('')+'</ul>'+
        '<div class="actions"><button type="button" data-bulk-prev '+(!offset?'disabled':'')+'>Anterior</button>'+
        '<button type="button" data-bulk-next '+(offset+pageSize>=data.total?'disabled':'')+'>Próxima</button></div>';
      for(const entry of selected.values()){
        const select=content.querySelector('[data-group-nature="'+entry.id+'"]');
        if(select)select.value=entry.decision?.nature||'';
      }
    }
    async function expand(item,node,start=0){
      const generation=revision;
      const data=await post('bulk/groups',{scope:query.scope,group:item,offset:start,limit:pageSize});
      if(!box.open||generation!==revision)return;
      node.innerHTML='<ul class="of-category-list">'+data.items.map((entry,index)=>
        '<li><label><input type="checkbox" data-exclude-group-item="'+index+'" '+(excluded.has(JSON.stringify(entry.identity))?'checked':'')+
        '> Excluir</label> '+esc(entry.description)+' · '+esc(dateBR(entry.previous.date))+' · '+esc(entry.previous.status)+'</li>').join('')+
        '</ul><div class="actions">'+(start?'<button type="button" data-detail-prev>Anterior</button>':'')+
        (start+pageSize<data.group.count?'<button type="button" data-detail-next>Próxima</button>':'')+'</div>';
      node.querySelectorAll('[data-exclude-group-item]').forEach(input=>input.onchange=()=>{
        const entry=data.items[Number(input.dataset.excludeGroupItem)].identity,key=JSON.stringify(entry);
        if(input.checked)excluded.set(key,entry);else excluded.delete(key);
        clearPreview();
      });
      for(const [selector,position] of [['[data-detail-prev]',start-pageSize],['[data-detail-next]',start+pageSize]]){
        const button=node.querySelector(selector);
        if(button)button.onclick=()=>expand(item,node,position).catch(error=>report(message(error),true));
      }
    }
    async function coverage(start=0){
      const generation=revision,rules=content.querySelector('[data-bulk-rules]');
      const data=await post('bulk/coverage',{scope:query.scope,offset:start,limit:pageSize});
      if(!box.open||generation!==revision)return;
      rules.innerHTML='<ul class="of-category-list">'+data.items.map(rule=>
        '<li>'+esc(rule.name)+' · '+countBR.format(rule.count)+' · prioridade '+esc(rule.priority)+'</li>').join('')+'</ul>'+
        '<div class="actions">'+(start?'<button type="button" data-rules-prev>Anterior</button>':'')+
        (start+pageSize<data.total?'<button type="button" data-rules-next>Próxima</button>':'')+'</div>';
      for(const [selector,position] of [['[data-rules-prev]',start-pageSize],['[data-rules-next]',start+pageSize]]){
        const button=rules.querySelector(selector);
        if(button)button.onclick=()=>coverage(position).catch(error=>report(message(error),true));
      }
    }
    async function simulate(high){
      if(!high&&!selected.size){report('Selecione ao menos um grupo.',true);return;}
      clearPreview();
      const generation=revision;
      const request={scope:query.scope,groups:high?[]:[...selected.values()],exclude:[...excluded.values()],
        ...(high&&query.nature?{nature:query.nature}:{})};
      const data=await post('bulk/preview',request);
      if(!box.open||generation!==revision)return;
      target.innerHTML='<p>'+countBR.format(data.eligible)+' movimentações em '+countBR.format(data.group_count)+' grupos.</p>'+
        '<ul class="of-category-list">'+Object.entries(data.counts.category).map(([category,count])=>
          '<li>'+esc(category)+' · '+countBR.format(count)+'</li>').join('')+'</ul>'+
        impactMarkup(data.impact)+financialPreviewSummary(data.adjusted,esc)+
        '<form><label><input type="checkbox" required> Confirmo as decisões e o impacto do lote.</label>'+
        '<button type="submit">Aplicar lote</button></form>';
      dialogSubmit(box,target.querySelector('form'),async()=>{
        const result=await post('bulk/apply',{request,digest:data.digest,financial_digest:data.financial_digest,confirmed:true});
        selected.clear();excluded.clear();reload();
        await renderResult(result.id);
      });
    }
    async function renderResult(id,start=0){
      const data=await post('bulk/result',{id,offset:start,limit:pageSize});
      if(!box.open)return;
      target.innerHTML='<p>Lote '+esc(id)+' · '+countBR.format(data.applied)+' decisões gravadas</p>'+
        '<ul class="of-category-list">'+data.items.map(item=>
          '<li>'+esc(actionNames[item.action]||item.action)+' · '+esc(item.decision?.category||'Sem categoria')+'</li>').join('')+
        '</ul>'+(data.next_offset!=null?'<button type="button" data-audit-next>Mais eventos</button>':'')+
        '<button type="button" data-bulk-undo>Simular reversão</button><div data-undo-result></div>';
      const next=target.querySelector('[data-audit-next]');
      if(next)next.onclick=()=>renderResult(id,data.next_offset).catch(error=>report(message(error),true));
      target.querySelector('[data-bulk-undo]').onclick=async()=>{
        try{await bulkUndo(box,target.querySelector('[data-undo-result]'),id,()=>renderResult(id));}
        catch(error){report(message(error),true);}
      };
    }
    content.addEventListener('change',event=>{
      const input=event.target,id=input.dataset.selectGroup||input.dataset.groupNature||input.dataset.groupCategory;
      if(!id)return;
      const row=input.closest('li'),chosen=row.querySelector('[data-select-group]');
      if(chosen.checked){
        const category=row.querySelector('[data-group-category]').value.trim();
        const nature=row.querySelector('[data-group-nature]').value;
        const decision={...(category?{category}:{}),...(nature?{nature}:{})};
        selected.set(id,{id,...(Object.keys(decision).length?{decision}:{})});
      }else selected.delete(id);
      clearPreview();
    });
    content.addEventListener('click',async event=>{
      const button=event.target.closest('button');
      if(!button)return;
      try{
        if(button.dataset.expandGroup)await expand(button.dataset.expandGroup,button.nextElementSibling);
        if(button.matches('[data-bulk-next],[data-bulk-prev]')){
          offset+=button.matches('[data-bulk-next]')?pageSize:-pageSize;
          await loadPage();
        }
        if(button.matches('[data-bulk-coverage]'))await coverage();
        if(button.matches('[data-bulk-high],[data-bulk-selected]'))await simulate(button.matches('[data-bulk-high]'));
      }catch(error){report(message(error),true);}
    });
    dialogSubmit(box,form,async()=>{
      clearPreview();offset=0;selected.clear();excluded.clear();
      const {order,nature,confidence,...scope}=Object.fromEntries([...new FormData(form)].filter(([,value])=>value));
      query={scope,order,...(nature?{nature}:{}),...(confidence?{confidence}:{})};
      await loadPage();
    });
    form.requestSubmit();
  }
  async function bulkUndo(box,node,id,after){
    const undo=await post('bulk/undo-preview',{id});
    if(!box.open)return;
    node.innerHTML='<p>'+countBR.format(undo.eligible)+' alterações reversíveis · '+countBR.format(undo.protected_or_changed)+
      ' protegidas ou alteradas</p><form><label><input type="checkbox" required> Confirmo a reversão das decisões elegíveis.</label>'+
      '<button type="submit" '+(!undo.eligible?'disabled':'')+'>Reverter lote</button></form>';
    const key=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
    dialogSubmit(box,node.querySelector('form'),async()=>{
      await post('bulk/undo-confirm',{id,digest:undo.digest,confirmed:true,idempotency_key:key});
      reload();await after();
    });
  }
  function showOperationalReconciliation(){
    const scope=getScope(),accounts=catalog.accounts.filter(account=>account.type==='BANK'&&
      catalog.connections.some(connection=>connection.id===account.connection_id&&connection.enabled&&!connection.historical));
    const endpoint='/open-finance/reconciliation/';
    const request=(path,body)=>api(endpoint+path,{method:'POST',body});
    const box=dialog('Sugestões de conciliação','<form class="form-grid"><label>Tipo<select name="kind">'+
      choices({BILL_PAYMENT:'Pagamento de fatura',OWN_TRANSFER:'Transferência própria',REVERSAL:'Estorno'})+
      '</select></label><label>Tolerância em dias<input type="number" name="days" min="0" max="7" value="2" required></label>'+
      '<fieldset hidden><legend>Contas bancárias da mesma titularidade</legend><p>Marque apenas contas que compartilham a titularidade.</p>'+
      accounts.map((account,index)=>'<label><input type="checkbox" value="'+index+'" name="account">'+
        esc(account.name||account.external_id)+'</label>').join('')+'</fieldset>'+
      '<div class="actions"><button type="submit">Consultar</button><button type="button" class="quiet" data-close-editor>Fechar</button></div>'+
      '</form><div data-operational-results></div><div data-operational-preview></div>');
    const form=box.querySelector('form'),target=box.querySelector('[data-operational-results]'),
      detail=box.querySelector('[data-operational-preview]');
    const labels={PAYMENT_COUNTERPART_PENDING:'Crédito no cartão ainda pendente',
      CARD_LEDGER_AND_BILL_CONFIRMED:'Crédito e fatura identificados',
      CARD_LEDGER_CONFIRMED_DETAIL_ABSENT:'Pagamento identificado. Detalhamento das compras ausente',
      PAYMENT_FALLBACK_UNPROVEN:'Evidência de pagamento insuficiente',PAYMENT_COUNTERPART_AMBIGUOUS:'Créditos ambíguos',
      PAYMENT_BILL_AMBIGUOUS:'Faturas ambíguas',PAYMENT_EXCEEDS_BILL:'Pagamento excede o saldo conciliável',
      PAYMENT_BILL_UNPROVEN:'Fatura correspondente sem comprovação',
      OWNER_DECLARED_ACCOUNTS_UNIQUE_COUNTERPART:'Titularidade declarada e contrapartida única',
      OWN_TRANSFER_COUNTERPART_UNOBSERVED:'Contrapartida ainda indisponível',OWN_TRANSFER_AMBIGUOUS:'Contrapartidas ambíguas',
      REVERSAL_EXACT_MATCH:'Possível estorno integral',REVERSAL_PARTIAL_MATCH:'Possível estorno parcial',
      REVERSAL_COUNTERPART_AMBIGUOUS:'Possíveis compras de origem ambíguas',
      REVERSAL_COUNTERPART_UNPROVEN:'Compra de origem sem comprovação'};
    let revision=0,offset=0,query;
    form.addEventListener('input',()=>{
      form.querySelector('fieldset').hidden=form.elements.kind.value!=='OWN_TRANSFER';
      revision++;target.replaceChildren();detail.replaceChildren();
    });
    async function search(){
      const current=revision,data=await request('suggestions',{...query,offset,limit:20});
      if(!box.open||current!==revision)return;
      target.innerHTML='<p>'+countBR.format(data.total)+' candidatos.</p><ul class="of-category-list">'+data.items.map((item,index)=>
        '<li>'+esc(item.description)+' · '+esc(dateBR(item.date))+' · '+financial(item.amount,item.currency,esc)+
        '<p>'+esc(labels[item.reason]||item.reason)+'</p>'+
        (item.proposal?'<button type="button" data-prepare-link="'+index+'">Simular vínculo</button>':'')+'</li>').join('')+
        '</ul><div class="actions">'+(offset?'<button type="button" data-link-prev>Anterior</button>':'')+
        (offset+20<data.total?'<button type="button" data-link-next>Próxima</button>':'')+'</div>';
      for(const [selector,step] of [['[data-link-prev]',-20],['[data-link-next]',20]]){
        const button=target.querySelector(selector);
        if(button)button.onclick=()=>{offset+=step;detail.replaceChildren();search().catch(error=>report(message(error),true));};
      }
      target.querySelectorAll('[data-prepare-link]').forEach(button=>button.onclick=async()=>{
        try{
          const item=data.items[Number(button.dataset.prepareLink)],review=await request('preview',item.proposal);
          if(!box.open||current!==revision)return;
          if(!review.valid){detail.textContent=message({code:review.reason});return;}
          detail.innerHTML='<p>'+esc(item.description)+' · '+financial(item.amount,item.currency,esc)+'</p>'+
            '<form><label><input type="checkbox" required> Confirmo a conciliação deste vínculo.</label>'+
            '<button type="submit">Conciliar</button></form>';
          dialogSubmit(box,detail.querySelector('form'),async()=>{
            await request('confirm',{proposal:review.proposal,digest:review.digest,confirmed:true});
            detail.replaceChildren();reload();await search();
          });
        }catch(error){report(message(error),true);}
      });
    }
    dialogSubmit(box,form,async()=>{
      const formData=new FormData(form),kind=formData.get('kind');
      query={kind,tolerance_days:Number(formData.get('days')),
        ...(scope.start?{start:scope.start}:{}),...(scope.end?{end:scope.end}:{}),
        ...(kind==='OWN_TRANSFER'?{own_accounts:formData.getAll('account').map(index=>{
          const account=accounts[Number(index)];
          return {connection_id:account.connection_id,account_id:account.external_id};
        })}:{})};
      revision++;offset=0;detail.replaceChildren();await search();
    });
    form.requestSubmit();
  }
  async function newSubcategory(){
    acceptCatalog(await getCatalog());
    const box=dialog('Nova subcategoria','<form class="form-grid"><label>Categoria<select required name="category">'+
      categoryOptions()+'</select></label><label>Nome<input required name="name" maxlength="80"></label>'+
      '<div class="actions"><button type="submit">Salvar subcategoria</button><button type="button" class="quiet" data-close-editor>Cancelar</button></div></form>');
    const form=box.querySelector('form');
    dialogSubmit(box,form,async()=>{
      await post('subcategory',{category_id:Number(form.elements.category.value),name:form.elements.name.value});
      catalogPromise=null;box.close();report('Subcategoria salva.');
    });
  }
  function previewEditor(rule){
    const scope=getScope();
    const box=dialog('Simular aplicação no histórico','<p>'+esc(rule.name)+' · '+esc(institutionName(
      catalog.connections.find(item=>item.id===rule.conditions.connection_id)?.institution
    ))+'</p><form class="form-grid"><label>De<input type="date" name="start" required value="'+esc(scope.start)+'"></label>'+
      '<label>Até<input type="date" name="end" required value="'+esc(scope.end)+'"></label>'+
      '<label>Moeda<input name="currency" pattern="[A-Z]{3}" maxlength="3" required value="'+esc(rule.conditions.currency||scope.currency||'BRL')+'"></label>'+
      '<label class="of-history-choice"><input name="history" type="checkbox" '+(scope.history==='1'?'checked':'')+'> Incluir conexão histórica neste escopo</label>'+
      '<div class="actions"><button type="submit">Simular</button><button type="button" data-close-editor class="quiet">Fechar</button></div></form><div data-preview></div>');
    const form=box.querySelector('form'),target=box.querySelector('[data-preview]');
    let inputRevision=0;
    form.oninput=()=>{inputRevision++;target.replaceChildren();};
    dialogSubmit(box,form,async()=>{
      const before=inputRevision;
      target.replaceChildren();
      const body={id:rule.id,revision:rule.revision,scope:{
        start:form.elements.start.value,end:form.elements.end.value,currency:form.elements.currency.value,history:form.elements.history.checked,
      }};
      if(anchor){
        body.projection={...projectionScope(),start:body.scope.start,end:body.scope.end,
          currency:body.scope.currency,history:body.scope.history?'1':'0'};
      }
      const simulation=await post('financial-preview',body);
      const response=simulation.direct;
      if(!box.open)return;
      box.querySelector('[data-editor-message]').textContent='';
      if(before!==inputRevision)return;
      target.innerHTML='<h4>Resultado da simulação</h4><p>'+esc(institutionName(response.institution))+' · '+esc(dateBR(response.scope.start))+' a '+
        esc(dateBR(response.scope.end))+' · '+esc(response.scope.currency)+'</p><p><strong>'+esc(countBR.format(response.counts.matched||0))+
        '</strong> movimentações correspondentes. Categoria proposta: '+esc(response.target.category)+' · '+esc(natureNames[response.target.nature])+'</p>'+
        '<ul>'+Object.entries(batchNames).map(([name,label])=>'<li>'+label+' · '+esc(countBR.format(response.counts[name]||0))+'</li>').join('')+'</ul>'+
        '<details><summary>Categorias e naturezas atuais</summary><ul>'+Object.entries(response.categories).map(([name,count])=>'<li>'+esc(name)+' · '+esc(countBR.format(count))+'</li>').join('')+
        Object.entries(response.natures).map(([name,count])=>'<li>'+esc(natureNames[name])+' · '+esc(countBR.format(count))+'</li>').join('')+'</ul></details>'+
        '<details><summary>Amostra de movimentações</summary><ul>'+response.sample.map(row=>'<li>'+esc(dateBR(row.date))+' · '+esc(row.description)+' · '+esc(batchNames[row.state])+' · '+
          esc(participationNames[row.previous?.participation]||'')+' → '+esc(participationNames[row.proposed?.participation]||'')+
          (row.proposed?.exclusion_reason?' · '+esc(row.proposed.exclusion_reason):'')+'</li>').join('')+
        '</ul></details>'+impactMarkup(response.impact)+financialPreviewSummary(simulation.adjusted,esc)+'<form><label class="of-history-choice"><input type="checkbox" required> Confirmo a classificação das movimentações alteráveis no intervalo acima</label>'+
        '<button type="submit" '+(!response.counts.apply||response.can_apply===false?'disabled':'')+'>Aplicar ao histórico</button></form>';
      dialogSubmit(box,target.querySelector('form'),async()=>{
        const result=await post('apply',{...body,digest:response.digest,financial_digest:simulation.financial_digest,confirmed:true});
        box.close();report(result.replayed?'Esta operação já foi concluída.':countBR.format(result.applied)+' movimentações classificadas.');reload();
      });
    });
  }
  async function showRules(){
    const query=queries.begin();
    manager.innerHTML='<p role="status">Carregando regras…</p>';
    try{
      const rules=await getCatalog();
      if(!query.current()||section.hidden)return;
      acceptCatalog(rules);
      const nativeRules=rules.native.map(rule=>'<li><span>'+esc(rule.result.category)+' · '+esc(rule.bank)+'</span><button type="button" class="quiet" data-native-rule="'+esc(rule.id)+'">'+(rule.enabled?'Desativar':'Ativar')+'</button></li>').join('');
      const customRules=rules.rules.map(rule=>'<li><div><strong>'+esc(rule.name)+'</strong><br><small>'+esc(matchNames[rule.conditions.match])+' · '+esc(rule.conditions.description)+' · prioridade '+esc(rule.priority)+' · '+(rule.archived?'Arquivada':rule.enabled?'Ativa':'Inativa')+'</small></div>'+
        (rule.archived?'':'<div class="actions"><button type="button" class="quiet" data-edit-rule="'+esc(rule.id)+'">Editar</button>'+
        '<button type="button" class="quiet" data-simulate-rule="'+esc(rule.id)+'">Simular histórico</button>'+
        '<button type="button" class="quiet" data-archive-rule="'+esc(rule.id)+'">Arquivar</button></div>')+'</li>').join('');
      manager.innerHTML='<h4>Regras personalizadas</h4><button type="button" data-new-rule>Criar regra</button>'+
        (rules.itau_connections?.length?'<div class="actions"><label>Conexão Itaú verificada<select data-seed-connection>'+
          rules.itau_connections.map(cid=>opt(cid,institutionName(catalog.connections.find(c=>c.id===cid)?.institution))).join('')+
          '</select></label><button type="button" data-seed-itau>Preparar regras Itaú desativadas</button></div>':'')+
        (customRules?'<ul class="of-category-list">'+customRules+'</ul>':'<p>Nenhuma regra personalizada.</p>')+
        '<details><summary>Regras nativas</summary><ul class="of-category-list">'+nativeRules+'</ul></details>';
      manager.onclick=async event=>{
        const button=event.target.closest('button');
        if(!button)return;
        const custom=rules.rules.find(rule=>[button.dataset.editRule,button.dataset.simulateRule,button.dataset.archiveRule].includes(rule.id));
        if(button.matches('[data-new-rule]'))ruleEditor();
        if(button.dataset.editRule)ruleEditor(custom);
        if(button.dataset.simulateRule)previewEditor(custom);
        if(button.matches('[data-seed-itau]')||button.dataset.archiveRule){
          if(button.dataset.archiveRule&&!window.confirm('Arquivar a regra e preservar as classificações anteriores?'))return;
          button.disabled=true;
          try{
            if(button.dataset.archiveRule){
              const {name,description,priority,prospective,conditions,result}=custom;
              await post('rule',{id:custom.id,revision:custom.revision,history:getScope().history==='1',archived:true,
                rule:{name,description,priority,prospective,conditions,result,enabled:false}});
            }else await post('seed',{connection_id:manager.querySelector('[data-seed-connection]').value});
            catalogPromise=null;showRules();
          }catch(error){report(message(error),true);button.disabled=false;}
        }
        if(button.dataset.nativeRule){
          const rule=rules.native.find(item=>item.id===button.dataset.nativeRule);
          if(!window.confirm((rule.enabled?'Desativar':'Ativar')+' a regra '+rule.result.category+'?'))return;
          button.disabled=true;
          try{
            await post('rule',{id:'native:'+rule.id,revision:rule.switch_revision,rule:{enabled:!rule.enabled}});
            catalogPromise=null;report('Preferência da regra nativa atualizada.');reload();showRules();
          }catch(error){report(message(error),true);button.disabled=false;}
        }
      };
    }catch(error){if(query.current())manager.innerHTML='<p role="alert">'+esc(message(error))+'</p>';}
  }
  async function showAudit(before){
    const query=queries.begin();
    manager.innerHTML='<p role="status">Carregando auditoria…</p>';
    try{
      const data=await api(endpoint+'audit'+(before?'?before='+before:''));
      if(!query.current()||section.hidden)return;
      const batches=data.batches.map(batch=>'<li><span>'+esc(dateBR(batch.created_at))+' · '+(batch.manual?(batch.bulk?'Classificação em massa':'Seleção manual')+' · '+esc(batch.applied_count)+' movimentos':
        esc(dateBR(batch.scope.start))+' a '+esc(dateBR(batch.scope.end))+' · '+esc(batch.scope.currency))+'</span><button type="button" class="quiet" data-reverse-batch="'+esc(batch.id)+'">Reverter lote</button></li>').join('');
      const events=data.events.map(event=>'<li><strong>'+esc(actionNames[event.action])+'</strong> · '+esc(dateBR(event.recorded_at))+' · '+esc(institutionName(catalog.connections.find(item=>item.id===event.connection_id)?.institution))+
        ' · Proprietário<small>'+esc(event.previous?.category||'Classificação automática / original')+' → '+esc(event.decision?.category||'Classificação automática / original')+'</small></li>').join('');
      const prospective=(data.prospective_events||[]).map(event=>{
        const decision=event.decision||{};
        const outcome=decision.state==='CLASSIFIED'?(decision.asset||decision.category):'Revisão necessária';
        return '<li>'+esc(dateBR(event.recorded_at))+' · '+esc(decision.rule_id)+' · revisão '+esc(decision.rule_revision)+
          ' · '+esc(outcome||'Classificação registrada')+'</li>';
      }).join('');
      const revisions=data.rules.map(rule=>'<li>'+esc(rule.definition.name||rule.definition.native_id)+' · revisão '+esc(rule.revision)+' · '+esc(dateBR(rule.recorded_at))+'</li>').join('');
      manager.innerHTML='<h4>Auditoria e reversão</h4><details open><summary>Operações em lote</summary>'+(batches?'<ul class="of-category-list">'+batches+'</ul>':'<p>Nenhum lote registrado.</p>')+
        '</details><details><summary>Histórico das decisões</summary><ul class="of-category-list">'+events+'</ul>'+(data.before?'<button type="button" class="quiet" data-more-audit>Ver registros anteriores</button>':'')+
        '</details><details><summary>Revisões de regras</summary><ul class="of-category-list">'+revisions+'</ul></details>'+
        (prospective?'<details><summary>Classificações na importação</summary><ul class="of-category-list">'+prospective+'</ul></details>':'');
      manager.onclick=async event=>{
        const button=event.target.closest('button');
        if(button?.matches('[data-more-audit]'))showAudit(data.before);
        if(!button?.dataset.reverseBatch)return;
        if(data.batches.some(batch=>batch.id===button.dataset.reverseBatch&&batch.bulk)){
          const box=dialog('Reverter classificação em massa','<div data-undo-result></div><button type="button" class="quiet" data-close-editor>Fechar</button>');
          try{await bulkUndo(box,box.querySelector('[data-undo-result]'),button.dataset.reverseBatch,async()=>{
            box.close();await showAudit();
          });}catch(error){report(message(error),true);}
          return;
        }
        if(!window.confirm('Reverter as classificações deste lote que não foram alteradas depois?'))return;
        button.disabled=true;
        try{
          const result=await post('undo',{id:button.dataset.reverseBatch,confirmed:true});
          report(countBR.format(result.restored||0)+' classificações restauradas · '+countBR.format(result.conflicts||0)+' conflitos preservados.');
          reload();showAudit();
        }catch(error){report(message(error),true);button.disabled=false;}
      };
    }catch(error){if(query.current())manager.innerHTML='<p role="alert">'+esc(message(error))+'</p>';}
  }
  function present(data){
    if(section.hidden||!data)return;
    lastCenter=data;
    const counts=data.counts||{},total=counts.total||0,classified=counts.classified||0;
    groupPanel.innerHTML='<p class="of-class-totals">'+esc(countBR.format(total))+' movimentações · '+esc(countBR.format(classified))+' classificadas · '+
      esc(countBR.format(counts.manual||0))+' manuais · '+esc(countBR.format((counts.native||0)+(counts.custom||0)))+' por regras · '+
      esc(countBR.format(counts.ignored||0))+' ignoradas · '+esc(countBR.format(counts.quality_contract||0))+' com lacunas · '+
      esc(countBR.format(total-classified))+' a revisar · '+esc(countBR.format(counts.conflict||0))+' em conflito</p>'+
      '<p>'+esc(countBR.format(data.group_count))+' grupos a revisar · Cobertura da classificação '+(total?esc(new Intl.NumberFormat('pt-BR',{style:'percent',maximumFractionDigits:1}).format(classified/total)):'indisponível')+'</p>'+
      (data.groups.length?'<ul class="of-category-list">'+data.groups.map((group,index)=>'<li><div><strong>'+esc(group.label)+'</strong><small>'+esc(institutionName(group.institution))+
        ' · '+esc(directionNames[group.direction]||'')+' · '+esc(dateBR(group.start))+' a '+esc(dateBR(group.end))+' · '+esc(countBR.format(group.count))+' ocorrências'+
        (group.suggestion?' · '+esc(group.suggestion):'')+'</small></div><button type="button" class="quiet" data-group-id="'+index+'">Revisar padrão</button></li>').join('')+'</ul>':'<p class="empty">Nenhum grupo a revisar neste recorte.</p>');
    groupPanel.onclick=event=>{
      const button=event.target.closest('[data-group-id]');
      if(button)edit(lastCenter.groups[Number(button.dataset.groupId)].sample);
    };
  }
  function toggle(force=false){
    section.hidden=!(force||section.hidden);
    if(!section.hidden){
      section.querySelector('[data-rules]').focus();
      reload();
      getCatalog().then(acceptCatalog).catch(()=>{});
    }else queries.cancel();
  }
  section.querySelector('[data-rules]').onclick=showRules;
  section.querySelector('[data-audit]').onclick=()=>showAudit();
  section.querySelector('[data-bulk]').onclick=showBulk;
  mountFinanceBatches({section,dialog,dialogSubmit,api,esc,catalog,getScope,reload,
    onRulesChanged:()=>{catalogPromise=null;}});
  host.addEventListener('of-tab-selected',event=>{if(event.detail!=='flow'){queries.cancel();closeEditor();}});
  const openQuick=row=>editSelection(row).catch(error=>report(message(error),true));
  selectionButton.onclick=()=>openQuick();
  section.querySelector('[data-subcategories]').onclick=()=>newSubcategory().catch(error=>report(message(error),true));
  return {edit,present,toggle,bindSelection,clearSelection,quick:openQuick,close:closeEditor,open:()=>!section.hidden,loading:()=>{if(!section.hidden)groupPanel.innerHTML='<p role="status">Consultando grupos…</p>';}};
}
