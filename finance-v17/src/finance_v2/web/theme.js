(() => {
  const root=document.documentElement;
  const key='finance-v17:theme';
  const system=matchMedia('(prefers-color-scheme: dark)');
  let preference='light';
  try {
    const saved=localStorage.getItem(key);
    if(['dark','system'].includes(saved))preference=saved;
  } catch {}
  const paint=()=>root.dataset.theme=preference==='system'?(system.matches?'dark':'light'):preference;
  paint();
  system.addEventListener('change',paint);
  document.addEventListener('DOMContentLoaded',()=>{
    const select=document.querySelector('#pilot-theme');
    if(!select)return;
    select.value=preference;
    select.onchange=()=>{
      preference=select.value;
      paint();
      try {localStorage.setItem(key,preference)} catch {}
    };
    document.querySelector('#pilot-menu').onclick=()=>document.querySelector('#menu-toggle').click();
  });
})();
