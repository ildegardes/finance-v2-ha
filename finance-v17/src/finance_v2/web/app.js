import {createNavigation,isNavigationCancelled} from './navigation.js';
import {coverageFailureCode} from './open-finance-errors.js';
import {icon} from './icons.js';
import {bankMoney,money,installPrivacy,privacyMode} from './privacy.js';
import {createOpenFinance} from './open-finance.js';
import {mountAdjusted} from './open-finance-adjusted.js';
import {mountSankey} from './finance-sankey.js';
import {showFinancialInstitutions} from './financial-institutions.js';
import {completion} from './completion.js';
import {errorText,humanAudit,financialAmount} from './presentation.js';
let context,pendingSuccess=false;const view=document.querySelector('#view'),status=document.querySelector('#status');
const navigation=createNavigation(()=>{
 const hash=location.hash;
 const [section,search]=hash.split('?');
 return section==='#open-finance'&&new URLSearchParams(search).get('view')==='sankey'?'#open-finance?view=sankey':hash;
}),openFinanceState={};
window.addEventListener('unhandledrejection',event=>{if(isNavigationCancelled(event.reason))event.preventDefault()});
installPrivacy();
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const flowMoney=(kind,value)=>financialAmount(kind,value,money);
const labels={PENDING:'Pendente',OVERDUE:'Atrasada',PAID:'Paga',CANCELLED:'Cancelada',SUPERSEDED:'Substituída',ACTIVE:'Ativa',ENDED:'Encerrada',OPEN:'Aberta',CLOSED:'Fechada',RECEIVED:'Recebida',MANUAL:'Manual',AUTO_DEBIT:'Débito automático',PIX:'Pix',DEBIT:'Débito',CASH:'Dinheiro',BANK_SLIP:'Boleto',BANK_TRANSFER:'Transferência bancária',CREDIT_CARD:'Cartão de crédito',WEEKLY:'Semanal',BIWEEKLY:'Quinzenal',MONTHLY:'Mensal',BIMONTHLY:'Bimestral',QUARTERLY:'Trimestral',SEMIANNUAL:'Semestral',ANNUAL:'Anual',SAME_DAY:'Mesmo dia da ocorrência',INVOICE:'Conforme fatura do cartão'};
const label=v=>labels[v]||v||'—',dateBR=v=>v?new Intl.DateTimeFormat('pt-BR',{timeZone:'UTC'}).format(new Date(v.length===10?v+'T12:00:00Z':v)):'—';
function centsBR(v){const n=Number(String(v).trim().replace(/\./g,'').replace(',','.'));if(!Number.isFinite(n)||n<=0)throw new Error('Informe um valor positivo em reais.');return Math.round(n*100)}
async function api(path,{method='GET',body,idempotent=false,signal}={},scope=null){
 const headers={Accept:'application/json'},key=idempotent?(typeof idempotent==='string'?idempotent:crypto.randomUUID()+crypto.randomUUID()):null;
 if(body!==undefined){headers['Content-Type']='application/json';headers['X-CSRF-Token']=context?.csrf_token||''}
 if(key)headers['Idempotency-Key']=key;
 const request=()=>fetch('/api/v2'+path,{method,headers,body:body===undefined?undefined:JSON.stringify(body),credentials:'same-origin',signal});
 let response;
 try{response=await request()}catch(e){if(!key)throw e;response=await request()}
 scope?.check();
 if(response.status===401){location.href='/app/unlock';throw new Error('Sessão expirada')}
 let data;
 try{data=await response.json()}catch(error){
  scope?.check();
  throw Object.assign(new Error('Não foi possível ler a resposta do servidor.'),{code:'HTTP_RESPONSE_UNAVAILABLE',status:response.status});
 }
 scope?.check();
 if(!response.ok){
  const code=['/open-finance/coverage-sync','/open-finance/domain-sync'].includes(path)
    ?(coverageFailureCode(data)||data?.error?.code):data?.error?.code||data?.error_code;
  throw Object.assign(new Error(errorText(data?.error)),{code,status:response.status,diagnostic:data?.diagnostic});
 }
 if(method!=='GET')pendingSuccess=true;
 return data;
}
function busy(b,p){b.disabled=true;const t=b.textContent;b.textContent='Processando…';return p.finally(()=>{b.disabled=false;b.textContent=t})}function showError(e){if(isNavigationCancelled(e))return;view.querySelector('[data-navigation-loading]')?.remove();status.innerHTML=`<p class="attention">${esc(e.message||'Não foi possível concluir.')}</p>`;return status.firstElementChild}function renderHeading(t,s='',a=''){view.onclick=null;view.innerHTML=`<div class="page-header"><div><h1>${esc(t)}</h1>${s?`<p class="muted">${esc(s)}</p>`:''}</div><div class="actions">${a}</div></div>`;status.innerHTML=pendingSuccess?'<p class="status success">Operação concluída.</p>':'';pendingSuccess=false}
const opts=(xs,n='Selecione')=>`<option value="">${n}</option>`+xs.filter(x=>x.active).map(x=>`<option value="${x.id}">${esc(x.name)}</option>`).join('');
let selectedMonth;
const monthName=value=>{const [year,month]=value.split('-').map(Number);return new Intl.DateTimeFormat('pt-BR',{month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(Date.UTC(year,month-1,1))).replace(/^./,c=>c.toUpperCase())};
const monthRange=value=>{const [year,month]=value.split('-').map(Number),end=new Date(Date.UTC(year,month,0)).getUTCDate();return {start:`${value}-01`,end:`${value}-${String(end).padStart(2,'0')}`}};
function shiftMonth(delta){const [year,month]=selectedMonth.split('-').map(Number),next=new Date(Date.UTC(year,month-1+delta,1));selectedMonth=`${next.getUTCFullYear()}-${String(next.getUTCMonth()+1).padStart(2,'0')}`;renderCompetence();route()}
function renderCompetence(){const host=document.querySelector('#competence');if(!host||!selectedMonth)return;host.innerHTML=`<div><span class="eyebrow">Competência selecionada</span><strong>${monthName(selectedMonth)}</strong></div><div class="month-switcher"><button class="quiet icon-button" data-month="-1" aria-label="Competência anterior">${icon('left')}</button><button class="month-current" type="button" title="Voltar ao mês atual">${monthName(selectedMonth)}</button><button class="quiet icon-button" data-month="1" aria-label="Próxima competência">${icon('right')}</button></div>`;host.querySelectorAll('[data-month]').forEach(button=>button.onclick=()=>shiftMonth(+button.dataset.month));host.querySelector('.month-current').onclick=()=>{selectedMonth=context.system_date.slice(0,7);renderCompetence();route()};window.financeCompetenceRange=()=>({...monthRange(selectedMonth),month:selectedMonth})}
const statusClass=value=>value==='PAID'||value==='RECEIVED'?'success':value==='OVERDUE'?'danger':value==='PENDING'||value==='OPEN'?'warning':'neutral';
function active(r){
 const mode=new URLSearchParams(location.hash.split('?')[1]).get('view');
 document.documentElement.toggleAttribute('data-pilot',r==='dashboard'&&!mode||r==='open-finance'&&!mode&&(openFinanceState.selectedTab||'overview')==='overview');
 if(r==='open-finance'&&mode==='sankey')r+='?view=sankey';
 const b=r.startsWith('expense')?'expenses':r.startsWith('card-')?'cards':r.startsWith('invoice-')?'invoices':r.startsWith('recurring-')?'recurring':r.startsWith('installment-')?'installments':r.startsWith('revenue-series')?'recurring':r.startsWith('revenue')?'revenues':r;document.querySelectorAll('nav a,#pilot-dock a').forEach(a=>a.classList.toggle('active',a.hash===`#${b}`))}
function auditTimeline(d){const rows=[...(d.events||[]),...(d.payments||[]),...(d.receipts||[]),...(d.revisions||[])];return rows.map(x=>{const h=humanAudit(x,d,{money,dateBR,label});return `<article class="audit"><strong>${esc(h.title)}</strong><div>${dateBR(h.date)}</div><p>${esc(h.description)}</p></article>`}).join('')||'<p class="empty">Nenhum evento.</p>'}
Object.assign(labels,{'':'Todos',need_pay:'Preciso pagar',paid:'Pagas',overdue:'Atrasadas',auto_debit:'Débito automático',OFFSET:'Dias de diferença',DAY_OF_MONTH:'Dia fixo do mês'});
const requestApi=api,reportError=showError;
const menu=document.querySelector('#menu-toggle'),layout=document.querySelector('#layout');if(menu)menu.onclick=()=>{const o=layout.classList.toggle('menu-open');menu.setAttribute('aria-expanded',String(o))};document.querySelector('nav')?.addEventListener('click',()=>layout.classList.remove('menu-open'));
function createRoutes(scope){
 let dashboard,expenses,expenseForm,expenseDetail,catalogs,cards,cardDetail,invoices,invoiceDetail,recurring,recurringForm,recurringDetail,installments,installmentDetail;
 const api=(path,options={})=>{
  const {queryScope,...request}=options,owner=queryScope||scope;
  if(queryScope&&request.method&&request.method!=='GET')throw new Error('QUERY_SCOPE_READ_ONLY');
  return owner.run(()=>{scope.check();return requestApi(path,{...request,signal:!request.method||request.method==='GET'?owner.signal:undefined},{check(){scope.check();owner.check()}})});
 };
 const heading=(...args)=>{scope.check();renderHeading(...args)};
 const showError=error=>{if(scope.current())return reportError(error)};
 async function historyView(type,id){heading('Histórico','Registros imutáveis em ordem cronológica.');const d=await api(`/${type==='expense'?'expenses':'invoices'}/${id}/audit`);view.insertAdjacentHTML('beforeend',`<section class="panel" aria-label="Linha do tempo de auditoria">${auditTimeline(d)}</section>`)}
async function cardForm(){heading('Novo cartão','Configure o ciclo da fatura.');const c=await api('/catalogs');view.insertAdjacentHTML('beforeend',`<form id="card-form" class="form-card"><section class="form-section"><h2>Dados do cartão</h2><div class="form-grid"><label class="span-2">Nome<input name="name" required></label><label>Pagamento<select name="payment_mode"><option value="MANUAL">Manual</option><option value="AUTO_DEBIT">Débito automático</option></select></label><label>Conta para débito<select name="payment_account_id">${opts(c.accounts)}</select></label><label>Válido a partir de<input name="effective_from" type="date" value="${context.system_date}" required><span class="help">Data em que o calendário passa a valer.</span></label><label>Dia de fechamento<input name="closing_day" type="number" min="1" max="31" required></label><label>Dia de vencimento<input name="due_day" type="number" min="1" max="31" required></label></div></section><button>Criar cartão</button></form>`);const f=document.querySelector('#card-form');f.onsubmit=e=>{e.preventDefault();const v=Object.fromEntries(new FormData(f));busy(f.querySelector('button'),api('/cards',{method:'POST',body:{name:v.name,payment_mode:v.payment_mode,payment_account_id:v.payment_mode==='AUTO_DEBIT'?+v.payment_account_id:null,effective_from:v.effective_from,closing_day:+v.closing_day,due_day:+v.due_day}}).then(x=>location.hash=`card-${x.id}`)).catch(showError)}}
async function installmentForm(){
 heading('Novo parcelamento','Uma obrigação dividida em parcelas mensais; o pagamento é registrado separadamente.');
 const c=await api('/catalogs'),calendars=await Promise.all(c.cards.filter(x=>x.active).map(x=>api(`/cards/${x.id}`)));
 view.insertAdjacentHTML('beforeend',`<form id="installment-form" class="form-card"><section class="form-section"><h2>Dados do parcelamento</h2><div class="form-grid"><label class="span-2">Descrição<input name="description" required></label><label>Valor total (R$)<input name="total" required></label><label>Quantidade de parcelas<input name="count" type="number" min="1" required></label><label>Primeira competência<input name="purchase_date" type="date" value="${context.system_date}" required></label><label>Forma de pagamento<select name="payment_method">${['CREDIT_CARD','AUTO_DEBIT','PIX','BANK_TRANSFER','BANK_SLIP','DEBIT','CASH'].map(x=>`<option value="${x}">${label(x)}</option>`).join('')}</select></label><label id="installment-card">Cartão<select name="card_id">${opts(c.cards)}</select></label><label id="installment-account">Conta<select name="account_id">${opts(c.accounts,'Nenhuma (boleto opcional)')}</select></label><label id="installment-due">Primeiro vencimento<input name="first_due_date" type="date" value="${context.system_date}"></label><label>Categoria<select name="category_id" required>${opts(c.categories)}</select></label><label>Etiquetas<select name="tag_ids" multiple>${c.tags.filter(x=>x.active).map(x=>`<option value="${x.id}">${esc(x.name)}</option>`).join('')}</select></label></div><p id="installment-help" class="muted"></p></section><button>Criar parcelamento</button></form>`);
 const f=document.querySelector('#installment-form');
 f.elements.count.max=60;f.elements.count.oninput=()=>f.elements.count.setCustomValidity(+f.elements.count.value>60?'A quantidade máxima permitida é de 60 parcelas.':'');
 function syncCoverage(){const m=f.elements.payment_method.value,card=m==='CREDIT_CARD',cash=m==='CASH',d=calendars.find(d=>d.card.id===+f.elements.card_id.value),first=card?d?.calendar_versions[0]?.effective_from:null;
 document.querySelector('#installment-card').hidden=!card;document.querySelector('#installment-account').hidden=card||cash;document.querySelector('#installment-due').hidden=card;
 f.elements.card_id.required=card;f.elements.account_id.required=['AUTO_DEBIT','PIX','BANK_TRANSFER','DEBIT'].includes(m);f.elements.first_due_date.required=!card;
 f.elements.account_id.options[0].textContent=m==='BANK_SLIP'?'Nenhuma (boleto opcional)':'Selecione a conta';
 f.elements.purchase_date.min=first||'';f.elements.purchase_date.setCustomValidity(first&&f.elements.purchase_date.value<first?'A data da compra deve ser igual ou posterior à vigência do cartão.':'');
 document.querySelector('#installment-help').textContent=card?'As parcelas seguem as faturas do cartão.':'Cada parcela tem vencimento mensal próprio, sem fatura. O total em centavos é preservado.';}
 for(const n of ['payment_method','card_id','purchase_date'])f.elements[n].onchange=syncCoverage;syncCoverage();
 f.onsubmit=e=>{e.preventDefault();try{const data=new FormData(f),v=Object.fromEntries(data),card=v.payment_method==='CREDIT_CARD';busy(f.querySelector('button'),api('/installment-series',{method:'POST',idempotent:true,body:{description:v.description,total_cents:centsBR(v.total),count:+v.count,purchase_date:v.purchase_date,payment_method:v.payment_method,card_id:card?+v.card_id:null,account_id:card||v.payment_method==='CASH'?null:+v.account_id||null,first_due_date:card?null:v.first_due_date,category_id:+v.category_id,tag_ids:data.getAll('tag_ids').map(Number)}}).then(x=>location.hash=`installment-${x.id}`)).catch(showError)}catch(err){showError(err)}};
}

recurringForm=async()=>{heading('Nova despesa recorrente','Deixe o término em branco para manter a recorrência sem prazo definido.');const c=await api('/catalogs');view.insertAdjacentHTML('beforeend',`<form id="series-form" class="form-card"><section class="form-section"><h2>Recorrência</h2><div class="form-grid"><label class="span-2">Descrição<input name="description" required></label><label>Valor (R$)<input name="amount" required></label><label>Frequência<select name="frequency">${['WEEKLY','BIWEEKLY','MONTHLY','BIMONTHLY','QUARTERLY','SEMIANNUAL','ANNUAL'].map(x=>`<option value="${x}">${label(x)}</option>`).join('')}</select></label><label>Início<input name="start_date" type="date" value="${context.system_date}"></label><label>Data de término (opcional)<input name="end_date" type="date"></label><label id="base-label">Dia base<input name="base_day" type="number" min="1" max="31" value="${+context.system_date.slice(8)}"></label><label>Categoria<select name="category_id">${opts(c.categories)}</select></label></div></section><section class="form-section"><h2>Pagamento e vencimento</h2><div class="form-grid"><label>Forma<select name="payment_method">${['PIX','DEBIT','CASH','BANK_SLIP','AUTO_DEBIT','CREDIT_CARD'].map(x=>`<option value="${x}">${label(x)}</option>`).join('')}</select></label><label>Regra<select name="due_rule"><option value="SAME_DAY">Mesmo dia da ocorrência</option><option value="OFFSET">Dias antes/depois</option><option value="DAY_OF_MONTH">Dia fixo do mês</option><option value="INVOICE">Conforme fatura do cartão</option></select></label><label id="offset-label">Dias de diferença<input name="due_offset_days" type="number" min="0" value="0"></label><label id="day-label">Dia do vencimento<input name="due_day" type="number" min="1" max="31"></label><label id="series-account">Conta<select name="account_id">${opts(c.accounts)}</select></label><label id="series-card">Cartão<select name="card_id">${opts(c.cards)}</select></label></div></section><button>Criar recorrência</button></form>`);const f=document.querySelector('#series-form');function sync(){const p=f.elements.payment_method.value,card=p==='CREDIT_CARD',weekly=['WEEKLY','BIWEEKLY'].includes(f.elements.frequency.value);if(card)f.elements.due_rule.value='INVOICE';else if(f.elements.due_rule.value==='INVOICE')f.elements.due_rule.value='SAME_DAY';const r=f.elements.due_rule.value;document.querySelector('#base-label').hidden=weekly;document.querySelector('#series-account').hidden=card||p==='CASH';document.querySelector('#series-card').hidden=!card;document.querySelector('#offset-label').hidden=r!=='OFFSET';document.querySelector('#day-label').hidden=r!=='DAY_OF_MONTH'}for(const n of ['payment_method','frequency','due_rule'])f.elements[n].onchange=sync;sync();f.onsubmit=e=>{e.preventDefault();try{const v=Object.fromEntries(new FormData(f));if(v.end_date&&v.end_date<v.start_date)throw new Error('O término deve ser igual ou posterior ao início.');const weekly=['WEEKLY','BIWEEKLY'].includes(v.frequency);busy(f.querySelector('button'),api('/recurring-series',{method:'POST',body:{description:v.description,amount_cents:centsBR(v.amount),start_date:v.start_date,end_date:v.end_date||null,frequency:v.frequency,base_day:weekly?null:+v.base_day,category_id:+v.category_id,payment_method:v.payment_method,due_rule:v.due_rule,account_id:['PIX','DEBIT','AUTO_DEBIT','BANK_SLIP'].includes(v.payment_method)?+v.account_id||null:null,card_id:v.payment_method==='CREDIT_CARD'?+v.card_id:null,due_offset_days:v.due_rule==='OFFSET'?+v.due_offset_days:null,due_day:v.due_rule==='DAY_OF_MONTH'?+v.due_day:null}}).then(()=>location.hash='recurring')).catch(showError)}catch(err){showError(err)}}};

async function overview(month){
  const today=context.system_date, range=monthRange(month);
  if(range.start>today)return {message:'Competência futura. Ainda sem resultado observado.'};
  const end=range.end<today?range.end:today;
  const [year,m]=month.split('-').map(Number);
  const months=Array.from({length:6},(_,i)=>new Date(Date.UTC(year,m-6+i,1)).toISOString().slice(0,7));
  let data;
  try{
    data=await api('/open-finance/adjusted/overview?'+new URLSearchParams({start:range.start,end,currency:'BRL'}));
  }catch(error){
    scope.check();
    return {message:'Projeção indisponível. Consulte a Financeira ajustada.'};
  }
  const series=data.months;
  return {end,partial:end!==range.end,totals:data.currencies.BRL,months,series,
    categories:data.hierarchy.categories.filter(x=>x.currency==='BRL'&&x.group==='consumption'),
    truncated:data.hierarchy.categories_truncated,coverage:data.coverage.state};
}
function financialPanel(data){
  const {totals:t,months,series}=data;
  const visible=privacyMode()==='visible';
  const amount=v=>v==null?'Indisponível':bankMoney(v,'BRL');
  const rate=t?.saving_rate?.value;
  const metrics=[['Capacidade de poupança','saving_capacity'],['Receitas efetivas','effective_income'],
    ['Consumo líquido','net_consumption'],['Resultado ajustado','available_result']];
  const rows=months?.map(month=>({month,...series?.find(x=>x.currency==='BRL'&&x.month===month)?.totals}))||[];
  const keys=['effective_income','net_consumption'];
  const max=Math.max(1,...rows.flatMap(x=>keys.map(k=>Math.abs(Number(x[k]??0)))));
  const bars=rows.map(x=>`<div><div class="pilot-pair">${keys.map(k=>x[k]==null?'<span>–</span>':
    `<i style="--level:${100*Math.abs(Number(x[k]))/max}%"></i>`).join('')}</div>
    <small>${new Date(x.month+'-15').toLocaleString('pt-BR',{month:'short'}).replace('.','')}</small></div>`).join('');
  const percent=v=>Number(v).toLocaleString('pt-BR',{style:'percent',maximumFractionDigits:1});
  const categories=(data.categories||[]).map(x=>{
    const share=Number(t?.net_consumption)>0?Number(x.amount)/Number(t.net_consumption):null;
    const ratio=visible&&share!=null&&Number.isFinite(share);
    return `<div class="pilot-category"><span>${esc(x.category||'Sem categoria')}</span>
      ${ratio?`<small>${percent(share)}</small>`:''}<b>${amount(x.amount)}</b>
      ${ratio&&share>=0&&share<=1?`<i aria-hidden="true" style="width:${share*100}%"></i>`:''}</div>`;
  }).join('');
  return `<section class="pilot-results"><div class="pilot-heading"><h2>Resultado financeiro</h2>
    <small>${data.message||`Projeção ajustada em BRL até ${dateBR(data.end)}${data.partial?' · mês parcial':''} · ${data.coverage==='UNPROVEN'?'Cobertura não comprovada':'Cobertura parcial ou não comprovada'}`}</small></div>
    <div class="pilot-kpis">${metrics.map(([title,key])=>`<article><span>${title}</span><strong>${amount(t?.[key])}</strong>
      ${key==='saving_capacity'&&rate!=null&&visible?`<small>${percent(rate)} da receita</small>`:''}</article>`).join('')}</div>
    <p class="pilot-note">Pendentes de classificação · Entradas ${amount(t?.pending_incoming)} · Saídas ${amount(t?.pending_outgoing)} · <a href="#dashboard?view=adjusted">Ver detalhes</a></p>
    <div class="pilot-charts"><article><div class="pilot-heading"><h3>Evolução em 6 meses</h3><a href="#open-finance?view=sankey">Análises de fluxo →</a></div>
    ${!series?'Série indisponível':!visible?'Gráfico oculto':`<p class="pilot-legend"><span>Receitas efetivas</span><span>Consumo líquido</span></p><div aria-hidden="true" class="pilot-bars finance-chart">${bars}</div>
      <details><summary>Valores absolutos no gráfico · ver dados com sinal</summary>${rows.map(x=>`<p>${x.month} · ${amount(x.effective_income)} / ${amount(x.net_consumption)}</p>`).join('')}</details>`}
    </article><article><h3>Consumo por categoria</h3><strong class="pilot-total">${amount(t?.net_consumption)}</strong>
    ${categories||'Sem categorias disponíveis'}
    ${data.truncated?'Relação parcial':''}</article></div></section>
    <div class="pilot-heading"><h2>Compromissos do mês</h2><small data-dashboard-scope>Os compromissos do controle local ficam separados do <a href="#dashboard?view=adjusted">resultado ajustado</a>.</small></div>`;
}
dashboard=async()=>{heading('Visão geral',`Panorama de ${monthName(selectedMonth)}.`,`<a class="button" href="#expenses-new">${icon('plus')}Nova despesa</a><a class="button secondary" href="#revenue-new">${icon('plus')}Nova receita</a><a class="button secondary" href="#dashboard?view=adjusted">Financeira ajustada</a>`);const [d,financial]=await Promise.all([api(`/dashboard?month=${selectedMonth}`),overview(selectedMonth)]);
scope.check();
const a=d.summary,metrics=[['expense','Despesas do mês',a.expense_recognized_cents,`Pendentes ${money(a.expense_pending_cents)}`,''],['card','Faturas em aberto',a.invoice_open_cents,'Ciclos desta competência',''],['alert','Total vencido',a.expense_overdue_cents,'Obrigações em atraso','negative']];view.insertAdjacentHTML('beforeend',`${financialPanel(financial)}<section class="summary-grid" aria-label="Compromissos locais">${metrics.map(x=>`<article class="summary-card"><div class="summary-icon">${icon(x[0])}</div><div><span>${x[1]}</span><strong class="${x[4]}">${flowMoney(x[0]==='revenue'?'REVENUE':'EXPENSE',x[2])}</strong><small>${x[3]}</small></div></article>`).join('')}</section><div class="dashboard-grid"><section class="panel span-7 section-card"><div class="section-heading"><div>${icon('calendar')}<h2>Próximos vencimentos</h2></div><a href="#expenses">Ver despesas</a></div><div class="visual-list">${d.upcoming.map(x=>`<a href="#expense-${x.id}" class="visual-row"><time>${dateBR(x.due_date).slice(0,5)}</time><span><strong>${esc(x.description)}</strong><small>${esc(x.category_name)}</small></span><b>${flowMoney('EXPENSE',x.amount_cents)}</b><em class="status warning">Pendente</em></a>`).join('')||'<p class="empty">Nenhum vencimento nesta competência.</p>'}</div></section><section class="panel span-5 section-card"><div class="section-heading"><div>${icon('invoice')}<h2>Faturas dos cartões</h2></div><a href="#invoices">Ver faturas</a></div><div class="invoice-mini-grid">${d.invoices.map(x=>`<a href="#invoice-${x.id}" class="invoice-mini"><span>${esc(x.card_name)}</span><strong>${flowMoney('EXPENSE',x.amount_cents)}</strong><small>Vence ${dateBR(x.due_date)} · ${label(x.state)}</small></a>`).join('')||'<p class="empty">Nenhuma fatura nesta competência.</p>'}</div></section><section class="panel span-5 section-card"><div class="section-heading"><div>${icon('repeat')}<h2>Recorrências</h2></div><a href="#recurring">Gerenciar</a></div><div class="icon-list">${d.recurring.map(x=>`<a href="#${x.kind==='REVENUE'?'revenue-series':'recurring'}-${x.id}">${icon(x.kind==='REVENUE'?'revenue':'expense',x.kind==='REVENUE'?'Receita recorrente':'Despesa recorrente')}<span><strong>${esc(x.description)}</strong><small>${label(x.frequency)} · ${dateBR(x.next_due_date||x.next_occurrence)} · ${esc(x.association_name||'Sem conta vinculada')}</small></span><b class="${x.kind==='REVENUE'?'positive':'negative'}">${flowMoney(x.kind,x.amount_cents)}</b></a>`).join('')||'<p class="empty">Nenhuma recorrência.</p>'}</div></section><section class="panel span-7 section-card"><div class="section-heading"><div>${icon('activity')}<h2>Lançamentos da competência</h2><small>Competência · não são pagamentos</small></div><div><a href="#expenses">Ver todas as despesas</a> · <a href="#revenues">Ver todas as receitas</a></div></div><div class="icon-list">${d.recent.map(x=>`<a href="#${x.kind==='REVENUE'?'revenue':'expense'}-${x.id}">${icon(x.kind==='REVENUE'?'revenue':'expense')}<span><strong>${esc(x.description)}${x.is_recurring?`<span class="recurrence-origin" title="${x.kind==='REVENUE'?'Receita recorrente':'Despesa recorrente'}" aria-label="${x.kind==='REVENUE'?'Receita recorrente':'Despesa recorrente'}"> ↻</span>`:''}</strong><small>${dateBR(x.event_date)} · ${esc(x.category_name)}</small></span><b class="${x.kind==='REVENUE'?'positive':'negative'}">${flowMoney(x.kind,x.amount_cents)}</b></a>`).join('')||'<p class="empty">Sem lançamentos nesta competência.</p>'}</div></section></div>`)};



const completed=completion({api,view,heading,navigation:scope,money,flowMoney,esc,label,dateBR,statusClass,centsBR,auditTimeline,showError,context:()=>context,month:()=>selectedMonth,range:()=>monthRange(selectedMonth),monthName});

({expenses,expenseForm,expenseDetail,catalogs,cards,cardDetail,invoices,invoiceDetail,recurring,recurringDetail,installments,installmentDetail}=completed);
const openFinance=createOpenFinance({api,view,heading,esc,navigation:scope,state:openFinanceState,today:()=>context.system_date});
return async function dispatch(r){
 const requested=new URLSearchParams(location.hash.split('?')[1]||'').get('view');
 if(r==='open-finance'&&requested==='sankey'){await mountSankey({api,view,esc,navigation:scope,today:context.system_date});return}
 if(r==='dashboard'&&requested==='adjusted'){
   heading('Painel · Financeira ajustada','', '<a class="button secondary" href="#dashboard">Voltar ao painel</a> <a class="button secondary" href="#open-finance?view=diagnostics">Diagnóstico Open Finance</a>');
   const catalog=await api('/open-finance/catalogs');
   scope.check();
   const panel=document.createElement('div');view.append(panel);
   document.querySelector('#competence').hidden=true;
   const range=monthRange(selectedMonth);
   if(range.start<=context.system_date&&range.end>context.system_date)range.end=context.system_date;
   const state={...range,currency:'BRL',period:range.end===monthRange(selectedMonth).end?'month':'custom'};
   const adjusted=mountAdjusted({panel,api,esc,navigation:scope,catalog,state,today:context.system_date});
   adjusted.open();return;
 }
 if(r==='financial-institutions'){await showFinancialInstitutions({api,view,heading,navigation:scope});return}if(r==='open-finance'){await openFinance(requested);return}if(completed.revenueRoute&&await completed.revenueRoute(r))return;if(r==='dashboard')await dashboard();else if(r==='expenses')await expenses();else if(r==='expenses-new')await expenseForm();else if(r.startsWith('expense-'))await expenseDetail(r.slice(8));else if(r==='cards')await cards();else if(r==='cards-new')await cardForm();else if(r.startsWith('card-'))await cardDetail(r.slice(5));else if(r==='invoices')await invoices();else if(r.startsWith('invoice-'))await invoiceDetail(r.slice(8));else if(r==='recurring')await recurring();else if(r==='recurring-new')await recurringForm();else if(r.startsWith('recurring-'))await recurringDetail(r.slice(10));else if(r==='installments')await installments();else if(r==='installments-new')await installmentForm();else if(r.startsWith('installment-'))await installmentDetail(r.slice(12));else if(r==='catalogs')await catalogs();else await dashboard()};
}
document.addEventListener('finance-privacy-changed',()=>{
  if(context&&['','#dashboard'].includes(location.hash))route();
});
async function route(){const scope=navigation.begin(),r=(location.hash.slice(1)||'dashboard').split('?')[0];active(r);document.querySelector('#competence').hidden=['open-finance','financial-institutions'].includes(r);view.onclick=null;view.innerHTML='<p role="status" data-navigation-loading>Carregando…</p>';status.replaceChildren();try{await createRoutes(scope)(r)}catch(error){if(scope.current())showError(error)}}
document.querySelectorAll('[data-icon]').forEach(element=>element.innerHTML=icon(element.dataset.icon));
(async()=>{try{context=await api('/context');selectedMonth=context.system_date.slice(0,7);renderCompetence();window.addEventListener('hashchange',route);await route()}catch(e){showError(e)}})();
