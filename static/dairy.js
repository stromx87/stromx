(() => {
const tabs=[...document.querySelectorAll('.tab')], panels=[...document.querySelectorAll('.panel')];
const validTab=id=>panels.some(p=>p.id===id);

function activate(id){if(!validTab(id))return;tabs.forEach(t=>t.classList.toggle('active',t.dataset.tab===id));panels.forEach(p=>p.classList.toggle('active',p.id===id));document.querySelectorAll('[data-bottom-tab]').forEach(t=>t.classList.toggle('active',t.dataset.bottomTab===id));history.replaceState(null,'','#'+id)}
tabs.forEach(t=>t.addEventListener('click',()=>activate(t.dataset.tab)));
document.querySelectorAll('[data-bottom-tab]').forEach(t=>t.addEventListener('click',()=>{const id=t.dataset.bottomTab;activate(id);if(id==='parties'&&window.matchMedia('(max-width: 760px)').matches){setTimeout(()=>document.getElementById('add-customer-form')?.scrollIntoView({behavior:'smooth',block:'start'}),80)}}));
document.querySelectorAll('[data-go]').forEach(b=>b.addEventListener('click',()=>activate(b.dataset.go)));
if(location.hash){const id=location.hash.slice(1);if(validTab(id))activate(id)}
const reportFilter=document.getElementById('report-filter');
if(reportFilter){
 const period=document.getElementById('report-period');
 const syncReportFields=()=>{document.getElementById('days-field').hidden=period.value!=='days';document.getElementById('from-field').hidden=period.value!=='custom';document.getElementById('to-field').hidden=period.value!=='custom';};
 period.addEventListener('change',syncReportFields);syncReportFields();
 reportFilter.addEventListener('submit',()=>{const url=new URL(reportFilter.action,location.href);url.hash='reports';reportFilter.action=url.pathname+url.search+url.hash;});
}
// Keep all app navigation working even if a button is added later.
document.addEventListener('click',e=>{
 const tab=e.target.closest('[data-tab]');
 const go=e.target.closest('[data-go]');
 const bottom=e.target.closest('[data-bottom-tab]');
 if(tab)activate(tab.dataset.tab);
 else if(go)activate(go.dataset.go);
 else if(bottom){activate(bottom.dataset.bottomTab);if(bottom.dataset.bottomTab==='parties'&&matchMedia('(max-width:760px)').matches)document.getElementById('add-customer-form')?.scrollIntoView({behavior:'smooth',block:'start'});}
});
// OPTIC interaction 1 — OTP Fusion: one-time-code style focus progression for quick entry.
document.querySelectorAll('input[inputmode="numeric"][data-otp]').forEach((input,i,all)=>input.addEventListener('input',()=>{if(input.value.length&&all[i+1])all[i+1].focus()}));
// OPTIC interaction 2 — Liquid Tabs: smooth active indicator via the tab transition.
tabs.forEach(t=>t.addEventListener('click',()=>{t.animate([{transform:'translateY(2px)'},{transform:'translateY(0)'}],{duration:220})}));
// OPTIC interaction 3 — Reaction Dock: quick reaction feedback on long-press/click.
document.querySelectorAll('.stat-icon').forEach(el=>el.addEventListener('click',()=>{el.animate([{transform:'scale(1)'},{transform:'scale(1.25) rotate(-8deg)'},{transform:'scale(1)'}],{duration:360})}));
// OPTIC interaction 4 — Face ID Unlock: local confirmation animation, not biometric authentication.
document.querySelectorAll('[data-face-unlock]').forEach(el=>el.addEventListener('click',()=>{el.classList.toggle('unlocked');el.textContent=el.classList.contains('unlocked')?'✓ Unlocked':'Face ID'}));
// OPTIC interaction 5 — Liquid Rating: FAT/SNF quality fields get live visual rating.
document.querySelectorAll('input[name="fat"],input[name="snf"]').forEach(el=>el.addEventListener('input',()=>{el.title='Quality value: '+el.value}));
// OPTIC interaction 6 — Split Confirm: confirm before saving financial entries.
document.querySelectorAll('form[action="/ledger"],form[action="/expenses"]').forEach(form=>form.addEventListener('submit',e=>{if(!confirm('Save this financial entry?'))e.preventDefault()}));
// OPTIC interaction 7 — Live Download: export link shows immediate feedback.
document.querySelectorAll('a[href="/export.csv"]').forEach(a=>a.addEventListener('click',()=>toast('Preparing your CSV report…')));
// OPTIC interaction 8 — Magnetic Save: submit buttons gently attract pointer movement.
document.querySelectorAll('.primary-btn').forEach(btn=>{btn.addEventListener('pointermove',e=>{const r=btn.getBoundingClientRect();btn.style.transform='translate('+(e.clientX-r.left-r.width/2)*.035+'px,'+(e.clientY-r.top-r.height/2)*.08+'px)'});btn.addEventListener('pointerleave',()=>btn.style.transform='')});
// OPTIC interaction 9 — Dynamic Call: phone values can be tapped to call when displayed.
document.querySelectorAll('[data-phone]').forEach(el=>el.addEventListener('click',()=>{const n=el.dataset.phone.replace(/[^+0-9]/g,'');if(n)location.href='tel:'+n}));
function toast(msg){const el=document.getElementById('toast');if(!el)return;el.textContent=msg;el.classList.add('show');setTimeout(()=>el.classList.remove('show'),1800)}

 // DairyDesk milk pricing: FAT-only chart rate (FAT × ₹9); SNF is stored for records.
 const milkForm=document.querySelector('form[action="/milk"]');
 if(milkForm){
   const litres=milkForm.querySelector('[name="litres"]');
   const fat=milkForm.querySelector('[name="fat"]');
   const snf=milkForm.querySelector('[name="snf"]');
   const rate=milkForm.querySelector('[name="rate"]');
   const ratePreview=document.getElementById('milk-rate-preview');
   const amountPreview=document.getElementById('milk-amount-preview');
   const updateMilkTotal=()=>{
     const l=Math.max(0,Number(litres.value)||0);
     const f=Math.max(0,Number(fat.value)||0);
     const r=Math.round((f*9+Number.EPSILON)*100)/100;
     const total=Math.round((l*r+Number.EPSILON)*100)/100;
     rate.value=r.toFixed(2);
     if(ratePreview)ratePreview.textContent='₹'+r.toFixed(2)+'/L';
     if(amountPreview)amountPreview.textContent='₹'+total.toFixed(2);
   };
   [litres,fat,snf].forEach(el=>el.addEventListener('input',updateMilkTotal));
   updateMilkTotal();
 }

})();
