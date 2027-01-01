(function(){
  const saved=localStorage.getItem('fo-theme');
  if(saved)document.documentElement.setAttribute('data-bs-theme',saved);
  document.addEventListener('DOMContentLoaded',function(){
    const t=document.getElementById('themeToggle');
    if(t)t.addEventListener('click',function(){
      const next=document.documentElement.getAttribute('data-bs-theme')==='dark'?'light':'dark';
      document.documentElement.setAttribute('data-bs-theme',next);localStorage.setItem('fo-theme',next);
    });
    const b=document.getElementById('sidebarToggle'),s=document.getElementById('sidebar');
    if(b&&s)b.addEventListener('click',()=>s.classList.toggle('show'));
    // nav-scroll-fix-v1: close the mobile menu after choosing a page
    if(s)s.querySelectorAll('a.nav-link').forEach(a=>a.addEventListener('click',()=>s.classList.remove('show')));
    // Repayment form: show cash vs orange fields
    const type=document.getElementById('id_repayment_type');
    if(type){
      const toggle=()=>{
        const orange=type.value==='orange';
        ['id_amount'].forEach(id=>{const el=document.getElementById(id);if(el)el.closest('.col-md-6,.mb-3')?.classList.toggle('d-none',orange);});
        ['id_quantity_kg','id_price_per_kg'].forEach(id=>{const el=document.getElementById(id);if(el)el.closest('.col-md-6,.mb-3')?.classList.toggle('d-none',!orange);});
        calc();
      };
      const calc=()=>{
        const q=parseFloat(document.getElementById('id_quantity_kg')?.value||0);
        const p=parseFloat(document.getElementById('id_price_per_kg')?.value||0);
        const out=document.getElementById('orangeValue');
        if(out)out.textContent=(q*p).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
      };
      type.addEventListener('change',toggle);
      ['id_quantity_kg','id_price_per_kg'].forEach(id=>document.getElementById(id)?.addEventListener('input',calc));
      toggle();
    }
    // Sale total preview
    const sq=document.getElementById('id_quantity_kg'),sp=document.getElementById('id_price_per_kg'),st=document.getElementById('saleTotal');
    if(sq&&sp&&st){const c=()=>st.textContent=((parseFloat(sq.value)||0)*(parseFloat(sp.value)||0)).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});sq.addEventListener('input',c);sp.addEventListener('input',c);c();}
    // Truck register preview: buying total, selling total, profit
    const tb=document.getElementById('truckBuying');
    if(tb){
      const v=id=>parseFloat(document.getElementById(id)?.value)||0;
      const fmt=n=>n.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
      const c=()=>{
        const buying=v('id_regular_kg')*v('id_buying_regular_price')+v('id_small_kg')*v('id_buying_small_price');
        const selling=v('id_regular_kg')*v('id_selling_regular_price')+v('id_small_kg')*v('id_selling_small_price');
        tb.textContent=fmt(buying);
        document.getElementById('truckSelling').textContent=fmt(selling);
        document.getElementById('truckProfit').textContent=fmt(selling-buying);
      };
      ['id_regular_kg','id_small_kg','id_buying_regular_price','id_buying_small_price',
       'id_selling_regular_price','id_selling_small_price'].forEach(id=>document.getElementById(id)?.addEventListener('input',c));
      c();
    }
  });
})();
