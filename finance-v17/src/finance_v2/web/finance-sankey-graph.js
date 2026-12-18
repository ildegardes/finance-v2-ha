import {bankMoney, privacyMode} from './privacy.js';

const palette = {
  income:['#e6f3eb','#4d9973','#124934'],
  saving:['#dcf4e6','#70ba91','#135238'],
  consumption:['#fcf0db','#dbab62','#75480c'],
  adjustment:['#f0eaf6','#a692bd','#503967'],
  pending:['#eef1ef','#9ba9a2','#3d4e46'],
  alert:['#f8e9e7','#d99a94','#782f29'],
};
const glyphs = {
  leaf:'M5 15c0-8 8-10 15-10 0 7-2 15-10 15m-5 0 10-10',
  money:'M3 6h18v12H3z M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z',
  briefcase:'M3 7h18v13H3z M8 7V4h8v3 M3 12c5 4 13 4 18 0 M12 13v4',
  coins:'M3 7c0-4 13-4 13 0S3 11 3 7Zm0 0v5c0 4 13 4 13 0V7M3 12v5c0 4 13 4 13 0v-5m3-3c4 1 4 8 0 10',
  cart:'M3 4h2l3 11h10l3-8H6 M9 20h.01 M18 20h.01',
  save:'M4 10l3-4h9l4 4v6h-3l-1 3h-3v-3h-3l-1 3H6v-4H4z M15 9h.01',
  check:'M4 13l5 5 11-11',
  switch:'M4 7h16m-4-4 4 4-4 4 M20 17H4m4-4-4 4 4 4',
  bars:'M4 20v-7m5 7V9m5 11V5m5 15V3',
  arrowIn:'M4 18 18 4m-8 0h8v8M4 14v6h6',
  arrowOut:'M5 5l14 14m0-8v8h-8M5 10V5h5',
  clock:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 4v5l3 2',
  target:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 5a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z',
  home:'m3 11 9-8 9 8M5 10v10h14V10m-9 10v-6h4v6',
  fork:'M5 3v7m3-7v7m3-7v7c0 3-6 3-6 0m3 2v9M18 3c-2 3-3 7-2 10h4M20 3v18',
  transit:'M4 16V8l2-3h12l2 3v8H4Zm0 0v3m16-3v3M4 10h16M8 14h.01m8 0h.01',
  book:'M12 6c-3-2-6-2-9-1v14c3-1 6-1 9 1 3-2 6-2 9-1V5c-3-1-6-1-9 1Zm0 0v14',
  heart:'M12 20 4 12C-1 6 7 2 12 8c5-6 13-2 8 4Z',
  tag:'M3 4h9l9 9-8 8-10-10Zm4 4h.01',
  dots:'M5 12h.01m7 0h.01m7 0h.01',
};
const iconPath=(kind,stroke='currentColor')=>`<path d="${glyphs[kind]||glyphs.tag}" fill="none" stroke="${stroke}" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.65"/>`;
export const flowIcon=(kind)=>`<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">${iconPath(kind)}</svg>`;
const semantic = {
  salary:'briefcase', family_contribution:'coins', other_income:'coins', proceeds:'bars', withdrawals:'arrowOut', capital_returns:'switch',
  consumption:'cart', contributions:'save', adjustment_incoming:'switch', adjustment_outgoing:'switch',
  pending_incoming:'clock', pending_outgoing:'clock', effective_income:'coins', adjusted_incoming:'arrowIn',
  adjusted_outgoing:'arrowOut', saving_capacity:'save', available_result:'target', funding:'arrowIn',
  consumption_credit:'switch', others:'dots',
};
export function nodeIcon(node){
  if(semantic[node.id])return semantic[node.id];
  const label=node.label.normalize('NFD').replace(/\p{Diacritic}/gu,'').toLowerCase();
  return /habitac|moradia|aluguel|condominio/.test(label)?'home':
    /alimenta|restaurante|mercado|padaria/.test(label)?'fork':
    /mobilidade|transporte|combustivel/.test(label)?'transit':
    /educac|ensino|curso/.test(label)?'book':/saude|farmacia|bem.estar/.test(label)?'heart':'tag';
}
const colors = tone => palette[tone] || palette.income;
const proportion = n => new Intl.NumberFormat('pt-BR',{style:'percent',maximumFractionDigits:2}).format(Number(n));
const layoutValue = n => Number(n) || 0;

export function graphScale(graphs){
  return Math.max(1,...graphs.filter(Boolean).flatMap(graph=>{
    const columns = new Map(), byNode = new Map();
    for(const link of graph.edges){
      const value = layoutValue(link.amount);
      const source = byNode.get(link.source) || [0,0], target = byNode.get(link.target) || [0,0];
      source[0] += value; target[1] += value;
      byNode.set(link.source,source); byNode.set(link.target,target);
    }
    for(const node of graph.nodes){
      columns.set(node.column,(columns.get(node.column) || 0) + Math.max(...(byNode.get(node.id) || [0,0])));
    }
    return [...columns.values()];
  }));
}

function splitLabel(value, limit){
  if(value.length<=limit)return [value];
  const space=value.lastIndexOf(' ',limit);
  const cut=space>limit/2?space:limit;
  const tail=value.slice(cut).trimStart();
  return [value.slice(0,cut),tail.length>limit?tail.slice(0,limit-1)+'…':tail];
}

export function renderGraph(graph,{esc,currency,scale=graphScale([graph]),title,prefix='sankey',variant='primary',selected=null}){
  if(!graph?.edges.length || privacyMode()==='full')return '';
  const masked=privacyMode()!=='visible';
  const attached=new Set(graph.edges.flatMap(edge=>[edge.source,edge.target]));
  const nodes=graph.nodes.filter(node=>attached.has(node.id));
  const columnCount=Math.max(2,...nodes.map(node=>node.column))+1;
  const paired=variant==='paired', context=variant==='context';
  const width=paired?960:1240, cardWidth=paired?175:columnCount===4?220:248;
  const unit=(paired?132:context?106:158)/scale, step=paired?8:9;
  const columns=Array.from({length:columnCount},(_,column)=>nodes.filter(node=>node.column===column));
  const positioned=new Map(), inputs=new Map(), outputs=new Map();
  for(const edge of graph.edges){
    const size=layoutValue(edge.amount)*unit;
    inputs.set(edge.target,(inputs.get(edge.target)||0)+size);
    outputs.set(edge.source,(outputs.get(edge.source)||0)+size);
  }
  const central=item=>['effective_income','adjusted_incoming'].includes(item.id)||item.id==='consumption'&&item.column===0;
  const heightOf=item=>Math.max(central(item)?(splitLabel(item.label,paired?19:22).length===2?136:112):
    splitLabel(item.label,paired?18:23).length===2?64:51,
    inputs.get(item.id)||0,outputs.get(item.id)||0);
  const colHeight=col=>col.reduce((sum,item)=>sum+heightOf(item),0)+Math.max(0,col.length-1)*step;
  const height=Math.max(context?180:paired?230:275,...columns.map(col=>colHeight(col)+14));
  columns.forEach((column,index)=>{
    let y=(height-colHeight(column))/2;
    const x=5+index*(width-cardWidth-10)/(columnCount-1);
    for(const item of column){
      const h=heightOf(item);
      positioned.set(item.id,{...item,x,y,h,inY:y+(h-(inputs.get(item.id)||0))/2,outY:y+(h-(outputs.get(item.id)||0))/2});
      y+=h+step;
    }
  });
  const grad=[], ribbons=[];
  graph.edges.forEach((edge,index)=>{
    const a=positioned.get(edge.source),b=positioned.get(edge.target),h=layoutValue(edge.amount)*unit;
    const x=a.x+cardWidth,y=a.outY,x2=b.x,y2=b.inY,mid=(x+x2)/2;
    a.outY+=h; b.inY+=h;
    grad.push(`<linearGradient id="${prefix}-edge-${index}"><stop stop-color="${colors(a.tone)[1]}" stop-opacity=".54"/><stop offset="1" stop-color="${colors(b.tone)[1]}" stop-opacity=".34"/></linearGradient>`);
    ribbons.push(`<path data-from="${esc(a.id)}" data-to="${esc(b.id)}" fill="url(#${prefix}-edge-${index})" d="M${x} ${y} C${mid} ${y} ${mid} ${y2} ${x2} ${y2} V${y2+h} C${mid} ${y2+h} ${mid} ${y+h} ${x} ${y+h} Z"/>`);
  });
  const cards=[...positioned.values()].map((item,index)=>{
    const {x,y,h}=item,[background,ink,fg]=colors(item.tone);
    const centre=central(item), active=item.id===selected;
    const text=centre?'#fff':fg, detail=centre?'#e5f4ea':fg;
    const label=splitLabel(item.label,centre?(paired?19:22):(paired?18:23));
    const value=masked?'••••••':bankMoney(item.amount,currency);
    const share=!masked&&item.ratio!=null&&item.denominator!==item.id?proportion(item.ratio):'';
    const tooltip=masked?item.label:`${item.label} · ${value}${share?' · '+share+' sobre '+bankMoney(item.denominator_amount,currency):''}`;
    const usable=!!(item.selection||item.calculation)||item.id==='others';
    const tx=centre?cardWidth/2:38, anchor=centre?'middle':'start';
    const labelFont=centre?23:paired?15:16, line=centre?24:14;
    const labelY=h/2-(label.length-1)*line/2-(centre?4:share?10:5);
    const amountY=labelY+(label.length-1)*line+(centre?25:16);
    const available=cardWidth-(centre?22:tx+8);
    const amountFont=Math.min(centre?26:paired?17:19,Math.floor(available/Math.max(1,value.length)*1.85));
    const fill=`${prefix}-tile-${index}`;
    grad.push(`<linearGradient id="${fill}" x2="82%" y2="100%"><stop stop-color="${centre?'#33785a':background}"/><stop offset="1" stop-color="${centre?'#15442f':'#ffffff'}" stop-opacity="${centre?'1':'.9'}"/></linearGradient>`);
    const markup=label.map((part,i)=>`<text x="${tx}" y="${labelY+i*line}" text-anchor="${anchor}" font-size="${labelFont}" fill="${text}">${esc(part)}</text>`).join('');
    const iconX=centre?(cardWidth-24)/2:9, iconY=centre?Math.max(4,labelY-46):(h-23)/2;
    return `<g class="sk-node" transform="translate(${x} ${y})" data-node="${esc(item.id)}" ${active?'data-selected="true"':''} ${usable?'tabindex="0" role="button"':''} aria-label="${esc(tooltip)}">
      <title>${esc(tooltip)}</title><rect width="${cardWidth}" height="${h}" rx="${centre?15:9}" fill="url(#${fill})" stroke="${centre?'#164831':ink}" stroke-opacity="${active?'.95':'.46'}" stroke-width="${active?2:1}"/>
      <g transform="translate(${iconX} ${iconY}) scale(.9)" aria-hidden="true">${iconPath(nodeIcon(item),text)}</g>
      ${markup}<text x="${tx}" y="${amountY}" text-anchor="${anchor}" fill="${text}" font-size="${amountFont}" font-weight="700">${esc(value)}</text>
      ${share?`<text x="${tx}" y="${amountY+12}" text-anchor="${anchor}" fill="${detail}" font-size="${centre?11:10.5}" font-family="system-ui,sans-serif">${esc(share)}</text>`:''}
    </g>`;
  });
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" class="sk-svg sk-svg-${variant}" data-chart="${prefix}" role="group" aria-label="${esc(title)}">
    <title>${esc(title)}</title><style>text{font-family:Georgia,serif;font-variant-numeric:tabular-nums}</style><defs>${grad.join('')}</defs>${ribbons.join('')}${cards.join('')}</svg>`;
}

export function bindGraph(panel, onNode){
  const charts=[...panel.querySelectorAll('.sk-svg')];
  for(const chart of charts){
    const highlight=id=>{
      chart.dataset.highlight=id||'';
      for(const path of chart.querySelectorAll('[data-from]')){
        path.classList.toggle('sk-related',path.dataset.from===id||path.dataset.to===id);
      }
    };
    for(const node of chart.querySelectorAll('[data-node]')){
      const id=node.dataset.node;
      node.onfocus=()=>highlight(id);
      node.onblur=()=>highlight('');
      node.onpointerenter=event=>{if(event.pointerType==='mouse')highlight(id)};
      node.onpointerleave=()=>{if(node!==document.activeElement)highlight('')};
      if(node.getAttribute('role')!=='button')continue;
      node.onclick=()=>onNode(id,chart.dataset.chart);
      node.onkeydown=event=>{
        if(event.key==='Enter'||event.key===' '){event.preventDefault();onNode(id,chart.dataset.chart)}
      };
    }
  }
}
