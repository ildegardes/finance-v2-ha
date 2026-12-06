import {bankMoney, privacyMode} from './privacy.js';

const palette = {
  income:['#e6f3eb','#4d9973','#124934'],
  saving:['#dcf4e6','#70ba91','#135238'],
  consumption:['#fcf0db','#dbab62','#75480c'],
  adjustment:['#f0eaf6','#a692bd','#503967'],
  pending:['#eef1ef','#9ba9a2','#3d4e46'],
  alert:['#f8e9e7','#d99a94','#782f29'],
};
const colors = tone => palette[tone] || palette.income;
const output = (n, currency) => n == null ? 'Indisponível' : bankMoney(n,currency);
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

function splitLabel(value, max){
  if(value.length <= max)return [value];
  const gap=value.lastIndexOf(' ',max);
  if(gap > max/2)return [value.slice(0,gap),value.slice(gap+1,max+gap-1)+(value.length>max+gap-1?'…':'')];
  return [value.slice(0,max-1)+'…'];
}

export function renderGraph(graph, {esc, currency, scale=graphScale([graph]), title, prefix='sankey'}){
  if(!graph?.edges.length || privacyMode()==='full')return '';
  const masked=privacyMode()!=='visible', attached=new Set(graph.edges.flatMap(edge=>[edge.source,edge.target]));
  const nodes=graph.nodes.filter(node=>attached.has(node.id));
  const columnCount=Math.max(2,...nodes.map(node=>node.column))+1;
  const width=columnCount===4?1240:1100, cardWidth=columnCount===4?194:220, unit=126/scale;
  const columns=Array.from({length:columnCount},(_,column)=>nodes.filter(node=>node.column===column));
  const positioned=new Map(), inputs=new Map(), outputs=new Map();
  for(const edge of graph.edges){
    const size=layoutValue(edge.amount)*unit;
    inputs.set(edge.target,(inputs.get(edge.target)||0)+size);
    outputs.set(edge.source,(outputs.get(edge.source)||0)+size);
  }
  const heightOf=node=>Math.max(39,inputs.get(node.id)||0,outputs.get(node.id)||0);
  const colHeight=col=>col.reduce((sum,node)=>sum+heightOf(node),0)+Math.max(0,col.length-1)*7;
  const height=Math.max(218,...columns.map(col=>colHeight(col)+18));
  columns.forEach((column,index)=>{
    let y=(height-colHeight(column))/2;
    const x=12+index*(width-cardWidth-24)/(columnCount-1);
    for(const item of column){
      const h=heightOf(item);
      positioned.set(item.id,{...item,x,y,h,inY:y+(h-(inputs.get(item.id)||0))/2,outY:y+(h-(outputs.get(item.id)||0))/2});
      y+=h+7;
    }
  });
  const grad=[], ribbons=[];
  graph.edges.forEach((edge,index)=>{
    const a=positioned.get(edge.source),b=positioned.get(edge.target),h=layoutValue(edge.amount)*unit;
    const x=a.x+cardWidth,y=a.outY,x2=b.x,y2=b.inY,mid=(x+x2)/2;
    a.outY+=h; b.inY+=h;
    grad.push(`<linearGradient id="${prefix}-${index}"><stop stop-color="${colors(a.tone)[1]}" stop-opacity=".46"/><stop offset="1" stop-color="${colors(b.tone)[1]}" stop-opacity=".23"/></linearGradient>`);
    ribbons.push(`<path data-from="${esc(a.id)}" data-to="${esc(b.id)}" fill="url(#${prefix}-${index})" d="M${x} ${y} C${mid} ${y} ${mid} ${y2} ${x2} ${y2} V${y2+h} C${mid} ${y2+h} ${mid} ${y+h} ${x} ${y+h} Z"/>`);
  });
  const cards=[...positioned.values()].map(item=>{
    const {x,y,h}=item,[background,ink,fg]=colors(item.tone);
    const centre=item.kind==='junction' && ['effective_income','adjusted_incoming','consumption'].includes(item.id)
      || item.id==='consumption'&&item.column===0;
    const text=centre?'#fff':fg, label=splitLabel(item.label,centre?22:26);
    const value=masked?'••••••':output(item.amount,currency);
    const tooltip=masked?item.label:`${item.label} · ${value}${item.ratio!=null?' · '+proportion(item.ratio)+' sobre '+output(item.denominator_amount,currency):''}`;
    const usable=!!item.selection || item.id==='others';
    const tx=centre?cardWidth/2:30, anchor=centre?'middle':'start', font=centre?22:14;
    const labelY=h/2-(label.length>1?15:6);
    const markup=label.map((line,i)=>`<text x="${tx}" y="${labelY+i*14}" text-anchor="${anchor}" font-size="${font}" fill="${text}">${esc(line)}</text>`).join('');
    return `<g class="sk-node" transform="translate(${x} ${y})" data-node="${esc(item.id)}" ${usable?'tabindex="0" role="button"':''} aria-label="${esc(tooltip)}">
      <title>${esc(tooltip)}</title><rect width="${cardWidth}" height="${h}" rx="${centre?15:9}" fill="${centre?'#216044':background}" stroke="${centre?'#164831':ink}" stroke-opacity=".35"/>
      ${centre?'':`<path d="M14 ${h/2-3} h9 m-9 4 h7 m-7 4 h5" fill="none" stroke="${fg}" stroke-width="1.5" stroke-linecap="round"/>`}
      ${markup}<text x="${tx}" y="${labelY+(label.length-1)*14+19}" text-anchor="${anchor}" fill="${text}" font-size="${centre?20:15}" font-weight="700" textLength="${value.length>23?cardWidth-38:0}" ${value.length>23?'lengthAdjust="spacingAndGlyphs"':'data-natural-size=""'}>${esc(value)}</text>
    </g>`.replace(' textLength="0" data-natural-size=""','');
  });
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" class="sk-svg" data-chart="${prefix}" role="group" aria-label="${esc(title)}">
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
