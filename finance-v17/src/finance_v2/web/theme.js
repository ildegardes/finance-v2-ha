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
    // Scroll the tab strip only. Keep the user's page position.
    function revealTab(){
      const tab=document.querySelector('.of-tabs [aria-selected=true]');
      if(!tab)return;
      const strip=tab.parentElement;
      const bounds=strip.getBoundingClientRect(), item=tab.getBoundingClientRect();
      if(item.left<bounds.left)strip.scrollLeft+=item.left-bounds.left;
      else if(item.right>bounds.right)strip.scrollLeft+=item.right-bounds.right;
    }
    document.addEventListener('of-tab-selected',revealTab,true);
    window.addEventListener('resize',revealTab);
    select.value=preference;
    select.onchange=()=>{
      preference=select.value;
      paint();
      try {localStorage.setItem(key,preference)} catch {}
    };
    document.querySelector('#pilot-menu').onclick=()=>document.querySelector('#menu-toggle').click();
  });
})();
