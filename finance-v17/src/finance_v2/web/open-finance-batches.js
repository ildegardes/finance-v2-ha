import {financialPreviewSummary} from './open-finance-adjusted.js';
import {countBR} from './open-finance-labels.js';
import {privacyMode} from './privacy.js';

const key=()=>'finv17-'+Array.from(crypto.getRandomValues(new Uint8Array(16)),value=>value.toString(16).padStart(2,'0')).join('');
const paths={reconciliation:'/open-finance/reconciliation/bulk/',rules:'/open-finance/classification/bulk-rules/',
  taxonomy:'/open-finance/classification/taxonomy/',
  catalogBatch:'/open-finance/classification/taxonomy/batch/',categoryPatch:'/open-finance/classification/category-patch/'};
const kinds={OWN_TRANSFER:'Transferência própria',BILL_PAYMENT:'Pagamento de fatura',REVERSAL:'Estorno',
  SALARY_PORTABILITY:'Portabilidade salarial',BILL_BASIS:'Base da fatura',MANUAL_IMPORT:'Vínculo com lançamento manual',
  CROSS_CURRENCY_TRANSFER:'Remessa entre moedas',EXTERNAL_BALANCE_TRANSFER:'Transferência de saldo externo'};

export function mountFinanceBatches({section,dialog,dialogSubmit,api,esc,catalog,getScope,reload,onRulesChanged}){
  const request=(type,action,body)=>api(paths[type]+action,{method:'POST',body});
  const html=(tag,value)=>'<'+tag+'>'+esc(value)+'</'+tag+'>';
  const source=ref=>Array.isArray(ref)?ref.join(' / '):'';
  const insertion=section.querySelector('.actions');
  for(const [label,open] of [['Conciliar em massa',openReconciliation],['Associar instrumentos',openInstruments],['Cadastrar regras em massa',openRules],
    ['Organizar categorias',openTaxonomy],['Cadastrar taxonomia em lote',()=>openBulkEdit('catalogBatch','Cadastrar taxonomia em lote')],
    ['Corrigir somente categorias',()=>openBulkEdit('categoryPatch','Corrigir somente categorias')],
    ['Revisar finalidades',openPurposeReview]]){
    const button=document.createElement('button');
    button.type='button';
    button.className='quiet';
    button.textContent=label;
    button.onclick=open;
    insertion.append(button);
  }

  async function preview(box,node,type,body,undo=false,valid=()=>true){
    const prefix=undo?'undo-':body.proposals?.every(item=>item.manual_evidence)?'evidence-':'';
    const data=await request(type,prefix+'preview',body);
    if(!box.open||!valid())return;
    node.innerHTML='<p>'+countBR.format(data.counts.ELIGIBLE||0)+' elegíveis · '+
      countBR.format(data.counts.REJECTED||0)+' rejeitadas · '+countBR.format(data.counts.EXCLUDED||0)+' excluídas</p>'+
      '<ul class="of-category-list">'+data.items.map(item=>html('li',[
        item.rule?.name||kinds[item.proposal?.kind]||item.id||item.position+1,
        item.rule?.result?.category,
        item.proposal?.left?source(item.proposal.left)+' → '+source(item.proposal.right):'',
        item.effective_source_per_destination,
        item.manual_impact?'Diferença apurada '+item.manual_impact.difference+' '+item.manual_impact.currency:'',
        item.external_coverage==='PARTIAL_BANK_SIDE_ONLY'?'Cobertura parcial do saldo externo':'',
        item.state,item.reason,
        item.observed?Object.entries(item.observed).map(([status,total])=>status+' '+countBR.format(total)).join(', '):'',
      ].filter(Boolean).join(' · '))).join('')+'</ul>'+
      (data.details_truncated?'<div class="actions"><button type="button" data-preview-prev '+
        (!body.detail_offset?'disabled':'')+'>Anterior</button><button type="button" data-preview-next '+
        (data.next_detail_offset==null?'disabled':'')+'>Próximos vínculos</button></div>':'')+
      (data.financial_findings?.length?'<ul>'+data.financial_findings.map(finding=>html('li',
        'Pagamento '+finding.link_id+' voltaria às pendências em '+finding.payment_returning_to_pending+
        ' '+finding.currency+' após o estorno. Revise a composição da fatura.')).join('')+'</ul>':'')+
      financialPreviewSummary(data.adjusted,esc)+(data.confirmable?
        '<form><label><input type="checkbox" required> Confirmo a seleção e o impacto apresentados.</label>'+
        '<button type="submit">'+(undo?'Confirmar reversão':'Confirmar lote')+'</button></form>':'');
    for(const [control,offset] of [['prev',Math.max(0,(body.detail_offset||0)-50)],['next',data.next_detail_offset]]){
      const button=node.querySelector('[data-preview-'+control+']');
      if(button)button.onclick=()=>preview(box,node,type,{...body,detail_offset:offset},undo,valid)
        .catch(error=>{node.textContent=error.code||'A prévia precisa ser refeita.';});
    }
    if(!data.confirmable)return;
    const proof={request:body,digest:data.digest,confirmation_token:data.confirmation_token,confirmed:true,
      idempotency_key:key(),...(data.financial_digest?{financial_digest:data.financial_digest}:{})};
    dialogSubmit(box,node.querySelector('form'),async()=>{
      if(!valid())return;
      box.querySelector('[data-find-batch]').elements.id.value=proof.idempotency_key;
      const result=await request(type,prefix+'confirm',proof);
      if(type==='rules')onRulesChanged();
      reload();
      if(box.open)await audit(box,node,type,result.id);
    });
  }

  async function audit(box,node,type,id,offset=0,picked=new Set()){
    const data=await request(type,'result',{...(id.startsWith('finv17-')?{idempotency_key:id}:{id}),offset,limit:20});
    if(!box.open)return;
    if(data.state==='NOT_RECORDED'){node.textContent='Nenhuma confirmação foi registrada para esta chave.';return;}
    node.innerHTML=html('p','Lote '+data.id+' · '+data.state+' · '+countBR.format(data.count))+
      '<ul class="of-category-list">'+data.items.map(item=>'<li>'+
        (type==='reconciliation'&&item.current_state==='CONFIRMED'?'<label><input type="checkbox" data-audit-key="'+esc(item.id)+'" '+
          (picked.has(item.id)?'checked':'')+'> '+esc(item.id)+'</label>':'')+
        html('span',[item.rule?.name,kinds[item.link?.kind],item.revision,item.current_state||item.state].filter(Boolean).join(' · '))+'</li>').join('')+'</ul>'+
      (data.next_offset!=null?'<button type="button" data-next-batch>Mais eventos</button>':'')+
      (data.state==='CONFIRMED'?'<form><label>Motivo da reversão<input name="reason" maxlength="500" '+
        (type==='reconciliation'?'required':'hidden')+'></label><button type="submit">Simular reversão</button></form>':'')+
      '<div data-review-undo></div>';
    node.querySelectorAll('[data-audit-key]').forEach(input=>input.onchange=()=>{
      if(input.checked)picked.add(input.dataset.auditKey);else picked.delete(input.dataset.auditKey);
      node.querySelector('[data-review-undo]').replaceChildren();
    });
    const next=node.querySelector('[data-next-batch]');
    if(next)next.onclick=()=>audit(box,node,type,id,data.next_offset,picked)
      .catch(error=>{node.textContent=error.code||'A auditoria está indisponível.';});
    const form=node.querySelector('form');
    if(form)dialogSubmit(box,form,async()=>{
      const body=type==='rules'?{id}:{ids:[...picked],reason:form.elements.reason.value.trim()};
      await preview(box,node.querySelector('[data-review-undo]'),type,body,true);
    });
  }

  function auditForm(box,node,type){
    const form=box.querySelector('[data-find-batch]');
    dialogSubmit(box,form,()=>audit(box,node,type,form.elements.id.value.trim()));
  }

  const lookup='<form data-find-batch><label>ID do lote ou chave de confirmação<input name="id" required pattern="(finv17-)?[0-9a-f]{32}"></label>'+
    '<button type="submit">Consultar lote</button></form>';
  const close='<button type="button" class="quiet" data-close-editor>Fechar</button>';

  function openInstruments(){
    const path='/open-finance/reconciliation/instruments';
    const box=dialog('Evidências de instrumentos',
      '<p>Comprove a titularidade, a identidade e a vigência do instrumento antes de associá-lo.</p>'+
      '<form data-instrument class="form-grid"><label>Ação<select name="action"><option value="ATTEST">Associar</option>'+
      '<option value="REVOKE">Revogar associação</option></select></label>'+
      '<fieldset data-attest><legend>Instrumentos e vigência</legend><label>Tipo<select name="instrument">'+
      '<option value="BANK">Conta bancária</option><option value="CREDIT">Cartão</option></select></label>'+
      '<label>Instrumento local<select name="local_id" required></select></label>'+
      '<label>Instrumento importado<select name="provider" required></select></label>'+
      '<label>Início<input type="date" name="valid_from" required></label><label>Término<input type="date" name="valid_to"></label>'+
      '<label><input type="checkbox" name="owner_attested" required> Conferi a titularidade e o instrumento no comprovante.</label>'+
      '</fieldset><fieldset data-revoke hidden disabled><legend>Associação</legend>'+
      '<label>ID da associação<input name="association_id" pattern="[0-9a-f]{32}" required></label></fieldset>'+
      '<label>Referência ou motivo<input name="evidence" maxlength="240" required></label>'+
      '<button type="submit">Revisar proposta</button>'+close+'</form>'+
      '<div data-instrument-review></div><details><summary>Histórico de evidências</summary>'+
      '<button type="button" data-load-instruments>Consultar histórico</button><div data-instrument-history></div></details>');
    const form=box.querySelector('[data-instrument]'), review=box.querySelector('[data-instrument-review]');
    const imported=catalog.accounts||[];
    let local={},generation=0,historyGeneration=0;
    const option=(value,label)=>'<option value="'+esc(value)+'">'+esc(label)+'</option>';
    const renderOptions=()=>{
      const type=form.elements.instrument.value;
      form.elements.local_id.innerHTML=(local[type==='BANK'?'accounts':'cards']||[]).filter(row=>row.active)
        .map(row=>option(String(row.id),row.name)).join('');
      form.elements.provider.innerHTML=imported.map((row,index)=>row.type===type?
        option(String(index),[row.institution,row.name||row.external_id].filter(Boolean).join(' · ')):'').join('');
    };
    api('/catalogs').then(data=>{if(box.open){local=data;renderOptions();}})
      .catch(()=>{if(box.open)review.textContent='Catálogo local indisponível.';});
    form.oninput=event=>{
      generation++;review.replaceChildren();
      const revoke=form.elements.action.value==='REVOKE';
      for(const [name,hidden] of [['attest',revoke],['revoke',!revoke]]){
        const fields=form.querySelector('[data-'+name+']');
        fields.hidden=hidden;fields.disabled=hidden;
      }
      if(event.target===form.elements.instrument)renderOptions();
    };
    dialogSubmit(box,form,async()=>{
      const current=++generation, values=new FormData(form);
      const data={action:values.get('action'),evidence:values.get('evidence')};
      let label=data.action==='REVOKE'?'Revogar '+values.get('association_id'):'';
      if(data.action==='REVOKE')data.association_id=values.get('association_id');
      else{
        const provider=imported[Number(values.get('provider'))];
        if(!provider||!values.get('local_id'))throw {code:'ASSOCIATION_INSTRUMENT_UNAVAILABLE'};
        Object.assign(data,{instrument:values.get('instrument'),local_id:Number(values.get('local_id')),
          connection_id:provider.connection_id,provider_ref:provider.external_id,owner_attested:true,
          valid_from:values.get('valid_from'),...(values.get('valid_to')?{valid_to:values.get('valid_to')}:{})});
        label=[form.elements.local_id.selectedOptions[0]?.textContent,provider.name||provider.external_id,
          data.valid_from,data.valid_to].filter(Boolean).join(' · ');
      }
      const prepared=await api(path+'/preview',{method:'POST',body:data});
      if(!box.open||current!==generation)return;
      review.innerHTML=html('p',label)+'<form><label><input type="checkbox" required> Confirmo a evidência revisada.</label>'+
        '<button type="submit">Confirmar evidência</button></form>';
      dialogSubmit(box,review.querySelector('form'),async()=>{
        if(current!==generation)return;
        const result=await api(path+'/confirm',{method:'POST',body:{request:data,digest:prepared.digest,
          confirmation_token:prepared.confirmation_token,confirmed:true,idempotency_key:key()}});
        if(!box.open)return;
        review.textContent='Evidência registrada · '+result.event.association_id;
        reload();
      });
    });
    const list=box.querySelector('[data-instrument-history]');
    async function history(before){
      const generation=++historyGeneration;
      const result=await api(path+(before?'?before='+encodeURIComponent(before):''));
      if(!box.open||generation!==historyGeneration)return;
      list.innerHTML=result.items.length?'<ul>'+result.items.map(row=>html('li',[
        row.action==='REVOKE'?'Revogada':'Atestada',row.association_id,row.valid_from,row.valid_to
      ].filter(Boolean).join(' · '))).join('')+'</ul>':'<p>Sem evidências registradas.</p>';
      if(result.before){
        const next=document.createElement('button');next.type='button';next.textContent='Mais eventos';
        next.onclick=()=>history(result.before).catch(()=>{list.textContent='Histórico indisponível.';});
        list.append(next);
      }
    }
    box.querySelector('[data-load-instruments]').onclick=()=>history().catch(()=>{list.textContent='Histórico indisponível.';});
  }

  function openBulkEdit(type,title){
    const box=dialog(title,'<form data-plan><label>Solicitação no formato JSON<textarea name="proposal" rows="8" required></textarea></label>'+
      '<button type="submit">Simular alterações</button>'+close+'</form><div data-plan-result></div>');
    const form=box.querySelector('[data-plan]'),node=box.querySelector('[data-plan-result]');
    let revision=0;
    form.oninput=()=>{revision++;node.replaceChildren();};
    dialogSubmit(box,form,async()=>{
      const current=revision;
      let body;
      try{body=JSON.parse(form.elements.proposal.value);}catch{throw {code:'CLASSIFICATION_INVALID'};}
      const data=await request(type,'preview',body);
      if(!box.open||current!==revision)return;
      node.innerHTML=html('p',countBR.format(data.eligible??data.count)+' itens na prévia')+
        '<ul>'+((data.items||data.groups)||[]).map(item=>html('li',item.name?
          [item.name,item.kind,item.action].join(' · '):'Categoria '+item.category_id+' · '+item.applied+' registros')).join('')+'</ul>'+
        financialPreviewSummary(data.adjusted,esc)+(data.confirmation_token?
        '<form><label><input type="checkbox" required> Confirmo as alterações da prévia.</label>'+
        '<button type="submit">Confirmar alterações</button></form>':'');
      if(!data.confirmation_token)return;
      const proof={request:body,digest:data.digest,confirmation_token:data.confirmation_token,confirmed:true};
      if(type==='catalogBatch')proof.idempotency_key=key();
      if(data.financial_digest)proof.financial_digest=data.financial_digest;
      dialogSubmit(box,node.querySelector('form'),async()=>{
        if(current!==revision)return;
        const result=await request(type,'confirm',proof);
        node.textContent=result.event?'Evento '+result.event+' registrado.':'Lote '+result.id+' registrado.';
        onRulesChanged();
        reload();
      });
    });
  }

  function openPurposeReview(){
    const box=dialog('Revisar finalidades','<form><label>Situação<select name="resolution"><option value="">Todas</option>'+
      '<option value="PROVISIONAL">Provisória</option><option value="PROBABLE">Provável</option>'+
      '<option value="LEGACY_GENERIC">Categoria genérica anterior</option></select></label>'+
      '<button type="submit">Consultar</button>'+close+'</form><div data-purpose></div>');
    const form=box.querySelector('form'),node=box.querySelector('[data-purpose]');
    const {start,end}=getScope();
    let offset=0;
    async function load(){
      const resolution=form.elements.resolution.value;
      const data=await api('/open-finance/classification/bulk/purpose-review',{method:'POST',body:{
        scope:{...(start?{start}:{}),...(end?{end}:{})},offset,limit:20,...(resolution?{resolution}:{})}});
      if(!box.open||form.elements.resolution.value!==resolution)return;
      node.innerHTML=html('p',countBR.format(data.total)+' registros')+'<ul class="of-category-list">'+
        data.items.map(item=>html('li',[item.description,item.previous.category,
          item.previous.currency,item.previous.date].filter(Boolean).join(' · '))).join('')+'</ul>'+
        (data.next_offset==null?'':'<button type="button" data-next-purpose>Mais registros</button>');
      const next=node.querySelector('[data-next-purpose]');
      if(next)next.onclick=()=>{offset=data.next_offset;load().catch(error=>{node.textContent=error.code||'Consulta indisponível.';});};
    }
    dialogSubmit(box,form,()=>{offset=0;return load();});
    form.requestSubmit();
  }

  function openTaxonomy(){
    const box=dialog('Organizar categorias e subcategorias',
      '<form data-taxonomy-list><input type="hidden" name="offset" value="0">'+
      '<button type="submit">Carregar categorias</button>'+close+'</form><div data-taxonomy-items></div>'+
      '<form data-taxonomy-edit class="form-grid"><label>Tipo<select name="kind"><option value="category">Categoria</option>'+
      '<option value="subcategory">Subcategoria</option></select></label>'+
      '<label>ID<input name="id" type="number" min="1" required></label>'+
      '<label>Novo nome<input name="name" maxlength="120"></label>'+
      '<label>Situação<select name="active"><option value="">Preservar</option>'+
      '<option value="true">Ativa</option><option value="false">Arquivada</option></select></label>'+
      '<label>Ordem<input name="display_order" type="number" min="0" max="100000"></label>'+
      '<label>Evento a reverter<input name="reverse_event" type="number" min="1"></label>'+
      '<button type="submit">Simular alteração</button></form><div data-taxonomy-review></div>');
    const list=box.querySelector('[data-taxonomy-list]'),items=box.querySelector('[data-taxonomy-items]');
    const edit=box.querySelector('[data-taxonomy-edit]'),node=box.querySelector('[data-taxonomy-review]');
    let revision=0;
    edit.oninput=()=>{revision++;node.replaceChildren();};
    dialogSubmit(box,list,async()=>{
      const data=await request('taxonomy','list',{offset:Number(list.elements.offset.value),limit:20});
      if(!box.open)return;
      items.innerHTML='<ul class="of-category-list">'+data.items.map((item,index)=>'<li><button type="button" data-taxonomy-id="'+index+'">'+
        esc(item.name+' · '+item.id+' · '+(item.active?'Ativa':'Arquivada'))+'</button></li>').join('')+'</ul>'+
        (data.next_offset==null?'':'<button type="button" data-taxonomy-next>Mais categorias</button>');
      items.querySelectorAll('[data-taxonomy-id]').forEach(button=>button.onclick=()=>{
        const item=data.items[Number(button.dataset.taxonomyId)];
        edit.reset();edit.elements.kind.value=item.kind;edit.elements.id.value=item.id;edit.oninput();
      });
      const next=items.querySelector('[data-taxonomy-next]');
      if(next)next.onclick=()=>{list.elements.offset.value=data.next_offset;list.requestSubmit();};
    });
    dialogSubmit(box,edit,async()=>{
      const current=revision,values=new FormData(edit),body={kind:values.get('kind'),id:Number(values.get('id'))};
      for(const field of ['name','active','display_order','reverse_event']){
        const value=values.get(field);
        if(value!=='')body[field]=field==='name'?value:field==='active'?value==='true':Number(value);
      }
      const data=await request('taxonomy','preview',body);
      if(!box.open||current!==revision)return;
      node.innerHTML=html('p',[data.before.name,data.before.active?'Ativa':'Arquivada',data.before.display_order].join(' · ')+' → '+
        [data.after.name,data.after.active?'Ativa':'Arquivada',data.after.display_order].join(' · '))+
        html('p',Object.entries(data.references).map(([name,total])=>name+' '+countBR.format(total)).join(' · '))+
        (data.confirmable?'<form><label><input type="checkbox" required> Confirmo esta alteração.</label>'+
          '<button type="submit">Confirmar alteração</button></form>':'');
      if(!data.confirmable)return;
      const proof={request:body,digest:data.digest,confirmation_token:data.confirmation_token,confirmed:true,idempotency_key:key()};
      dialogSubmit(box,node.querySelector('form'),async()=>{
        if(current!==revision)return;
        const result=await request('taxonomy','confirm',proof);
        node.textContent='Evento '+result.event+' registrado.';
        onRulesChanged();
        reload();
        list.requestSubmit();
      });
    });
    list.requestSubmit();
  }

  function openRules(){
    const box=dialog('Cadastro de regras prospectivas em massa',
      '<form data-edit-rules><label>Regras no formato do contrato JSON<textarea name="rules" rows="9" required></textarea></label>'+
      '<button type="submit">Simular regras</button>'+close+'</form>'+lookup+'<div data-batch-review></div>');
    const node=box.querySelector('[data-batch-review]'),form=box.querySelector('[data-edit-rules]');
    let revision=0;
    form.oninput=()=>{revision++;node.replaceChildren();};
    dialogSubmit(box,form,async()=>{
      const current=revision;
      let rules;
      try{rules=JSON.parse(form.elements.rules.value);}catch{throw {code:'CLASSIFICATION_INVALID'};}
      await preview(box,node,'rules',{rules},false,()=>current===revision);
    });
    auditForm(box,node,'rules');
  }

  function openReconciliation(){
    const accounts=catalog.accounts||[],scope=getScope();
    const ownerAccounts=accounts.map((account,index)=>['BANK','CREDIT'].includes(account.type)?
      '<label><input type="checkbox" name="owned" value="'+index+'"> '+esc(account.name||account.external_id)+'</label>':'').join('');
    const box=dialog('Conciliação financeira em massa',
      '<form data-candidates class="form-grid"><label>Modalidade<select name="kind"><option value="">Todas</option>'+
      Object.entries(kinds).slice(0,4).map(([stored,label])=>'<option value="'+stored+'">'+esc(label)+'</option>').join('')+
      '</select></label><label>Ordenação<select name="order"><option value="date">Data</option><option value="amount">Valor na moeda</option>'+
      '<option value="status">Elegibilidade</option></select></label>'+
      '<label>Tolerância em dias<input type="number" name="days" min="0" max="7" value="2" required></label>'+
      '<details><summary>Contas e cartões de mesma titularidade</summary>'+ownerAccounts+'</details>'+
      '<div class="actions"><button type="submit">Consultar candidatos</button>'+close+'</div></form>'+
      '<div data-candidate-items></div><details><summary>Auditoria histórica e novas ocorrências</summary>'+
      '<p>Use os filtros do período para buscar pares manuais/importados, divergências e outros sinais de conciliação.</p>'+
      '<label>Modalidade da auditoria<select data-consistency-kind><option value="">Todas</option>'+
      Object.entries(kinds).filter(([kind])=>kind!=='BILL_BASIS'&&kind!=='CROSS_CURRENCY_TRANSFER'&&kind!=='EXTERNAL_BALANCE_TRANSFER')
        .concat([['INVESTMENT','Investimentos e remessas']])
        .map(([kind,label])=>'<option value="'+kind+'">'+esc(label)+'</option>').join('')+
      '</select></label><button type="button" data-consistency-audit>Consultar auditoria</button>'+
      '<div data-consistency-items aria-live="polite"></div></details>'+
      '<details><summary>Informar contrapartidas e evidências</summary>'+
      '<form data-manual-links><label>Propostas de vínculo no formato JSON<textarea name="proposals" rows="6" required></textarea></label>'+
      '<button type="submit">Simular propostas informadas</button></form></details>'+lookup+'<div data-batch-review></div>');
    const list=box.querySelector('[data-candidate-items]'),node=box.querySelector('[data-batch-review]'),form=box.querySelector('[data-candidates]');
    const selected=new Map();
    let revision=0,query,offset=0;
    form.oninput=()=>{revision++;selected.clear();list.replaceChildren();node.replaceChildren();};
    async function page(){
      const current=revision,data=await request('reconciliation','groups',{...query,offset,limit:20});
      if(!box.open||revision!==current)return;
      list.innerHTML=html('p',countBR.format(data.total)+' candidatos')+'<ul class="of-category-list">'+data.items.map((item,index)=>
        '<li>'+(item.proposal?'<label><input type="checkbox" data-candidate="'+index+'" '+
          (selected.has(JSON.stringify(item.proposal))?'checked':'')+'> '+esc(item.description)+'</label>':html('span',item.description))+
        html('small',[kinds[item.kind],item.date,item.reason,
          item.unallocated_amount?'Excedente '+item.unallocated_amount+' '+item.currency:'',
          item.context_evidence?'Aplicação posterior em '+item.context_evidence.date:'',
        ].filter(Boolean).join(' · '))+'</li>').join('')+'</ul>'+
        '<div class="actions"><button type="button" data-prev '+(!offset?'disabled':'')+'>Anterior</button>'+
        '<button type="button" data-next '+(offset+20>=data.total?'disabled':'')+'>Próxima</button>'+
        '<button type="button" data-review>Simular vínculos selecionados</button></div>';
      list.querySelectorAll('[data-candidate]').forEach(input=>input.onchange=()=>{
        const proposal=data.items[Number(input.dataset.candidate)].proposal,id=JSON.stringify(proposal);
        if(input.checked)selected.set(id,proposal);else selected.delete(id);
        revision++;node.replaceChildren();
      });
      function navigate(step){
        offset+=step;
        page().catch(error=>{list.textContent=error.code||'A consulta aos candidatos está indisponível.';});
      }
      list.querySelector('[data-prev]').onclick=()=>navigate(-20);
      list.querySelector('[data-next]').onclick=()=>navigate(20);
      list.querySelector('[data-review]').onclick=async()=>{
        if(!selected.size){node.textContent='Selecione os vínculos a simular.';return;}
        const current=revision;
        try{await preview(box,node,'reconciliation',{proposals:[...selected.values()],scope:period},false,()=>current===revision);}
        catch(error){node.textContent=error.code||'A prévia precisa ser refeita.';}
      };
    }
    const period={...(scope.start?{start:scope.start}:{}),...(scope.end?{end:scope.end}:{})};
    const auditNode=box.querySelector('[data-consistency-items]');
    const auditButton=box.querySelector('[data-consistency-audit]');
    const auditKind=box.querySelector('[data-consistency-kind]');
    let auditSnapshot, auditPage=1, auditGeneration=0;
    const auditSelected=new Map();
    async function auditPageLoad(){
      const generation=++auditGeneration;
      const describe=item=>privacyMode()==='visible'?(item.source.description||item.source.origin):item.source.origin;
      const params=new URLSearchParams({start:period.start||'0001-01-01',end:period.end||'9999-12-31',
        page:String(auditPage),page_size:'25',...(scope.currency?{currency:scope.currency}:{})});
      if(auditKind.value)params.set('kind',auditKind.value);
      if(auditSnapshot)params.set('snapshot',auditSnapshot);
      try{
        const data=await api('/open-finance/reconciliation/audit?'+params);
        if(!box.open||generation!==auditGeneration)return;
        auditSnapshot=data.snapshot;
        auditNode.innerHTML=html('p',countBR.format(data.pagination.total)+' ocorrências · Cobertura parcial ou não comprovada')+
          '<ul class="of-category-list">'+data.items.map((item,index)=>'<li>'+
            (item.proposal?'<label><input type="checkbox" data-consistency-item="'+index+'" '+
             (auditSelected.has(item.id)?'checked':'')+'> '+esc(describe(item))+'</label>':
             html('span',describe(item)))+
            html('small',[kinds[item.proposal?.kind||item.kind],item.status,item.reason,item.source.date,item.source.currency].filter(Boolean).join(' · '))+'</li>').join('')+'</ul>'+
          '<div class="actions"><button type="button" data-consistency-prev '+(auditPage<=1?'disabled':'')+'>Anterior</button>'+
          '<button type="button" data-consistency-next '+(data.pagination.has_more?'':'disabled')+'>Próxima</button>'+
          '<button type="button" data-consistency-preview>Simular vínculos da auditoria</button></div>';
        auditNode.querySelectorAll('[data-consistency-item]').forEach(input=>input.onchange=()=>{
          const selectedItem=data.items[Number(input.dataset.consistencyItem)];
          if(input.checked)auditSelected.set(selectedItem.id,selectedItem.proposal);else auditSelected.delete(selectedItem.id);
          revision++;node.replaceChildren();
        });
        for(const [direction,step] of [['prev',-1],['next',1]]){
          auditNode.querySelector('[data-consistency-'+direction+']').onclick=()=>{auditPage+=step;return auditPageLoad();};
        }
        auditNode.querySelector('[data-consistency-preview]').onclick=async()=>{
          if(!auditSelected.size){node.textContent='Selecione os vínculos a simular.';return;}
          const current=++revision;
          try{await preview(box,node,'reconciliation',{proposals:[...auditSelected.values()],scope:period},
            false,()=>current===revision);}
          catch(error){if(box.open)node.textContent=error.code||'A prévia precisa ser refeita.';}
        };
      }catch(error){
        if(box.open&&generation===auditGeneration)auditNode.textContent=error.status===409?
          'O snapshot mudou. Selecione Consultar auditoria para reiniciar.':'A auditoria está indisponível.';
      }
    }
    function resetAudit(){
      auditSnapshot=null;auditPage=1;auditSelected.clear();auditGeneration++;revision++;
      auditNode.replaceChildren();node.replaceChildren();
    }
    auditKind.onchange=resetAudit;
    auditButton.onclick=()=>{resetAudit();return auditPageLoad();};
    const manual=box.querySelector('[data-manual-links]');
    manual.oninput=()=>{revision++;node.replaceChildren();};
    dialogSubmit(box,manual,async()=>{
      const current=revision;
      let proposals;
      try{proposals=JSON.parse(manual.elements.proposals.value);}catch{throw {code:'PROJECTION_INVALID'};}
      await preview(box,node,'reconciliation',{proposals,scope:period},false,()=>current===revision);
    });
    dialogSubmit(box,form,async()=>{
      const values=new FormData(form),declared=values.getAll('owned').map(index=>accounts[Number(index)]);
      const refs=type=>declared.filter(account=>account.type===type)
        .map(account=>({connection_id:account.connection_id,account_id:account.external_id}));
      query={own_accounts:refs('BANK'),own_cards:refs('CREDIT'),order:values.get('order'),tolerance_days:Number(values.get('days')),
        ...(values.get('kind')?{kind:values.get('kind')}:{}),...period};
      selected.clear();offset=0;revision++;node.replaceChildren();await page();
    });
    auditForm(box,node,'reconciliation');
    form.requestSubmit();
  }
}
