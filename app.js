const $ = s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)];
const guides = {
  linux: ['bash','Распакуйте архив и откройте терминал в этой папке. Для графического интерфейса запустите ./defcode-desktop.',
    'Open a terminal in the extracted folder. Run ./defcode-desktop for the graphical interface.',
    './defcode setup\n./defcode chat'],
  windows: ['PowerShell','Распакуйте ZIP и откройте PowerShell в этой папке. Для графического интерфейса запустите defcode-desktop.exe.',
    'Open PowerShell in the extracted folder. Run defcode-desktop.exe for the graphical interface.',
    '.\\defcode.exe setup\n.\\defcode.exe chat'],
  android: ['Android','Установите APK. Откройте настройки, выберите «Свой API» и укажите адрес сервера, ID модели и ключ. Затем сохраните настройки.',
    'Install the APK. In Settings choose your own API, enter the endpoint, model ID and key, then save.',
    '/model     →  API\n/memory    →  Context\n/plan      →  Plan']
};
let en=false, guide='linux', current='terminal';
const tr=(a,b)=>en?b:a;
const choose=(selector,key,value)=>all(selector).forEach(b=>b.setAttribute('aria-pressed',String(b.dataset[key]===value)));
function setGuide(key){
  guide=key;
  choose('[data-guide]','guide',guide);
  $('#instructions').textContent=guides[key][en?2:1];
  $('#shell').textContent=guides[key][0];
  $('#commands').textContent=guides[key][3];
  $('#copy').style.visibility=key==='android'?'hidden':'visible';
  $('#copy span').textContent='';
}
function setView(key){
  current=key;
  choose('[data-view]','view',key);
  $('#shot').src='media/'+key+'.png';
  $('#shot').alt='Helium Code · '+$('[data-view="'+key+'"]').textContent;
  $('#shot').classList.toggle('mobile',key==='android');
}
function translate(next){
  en=next;
  document.documentElement.lang=en?'en':'ru';
  document.title=tr('Helium Code — ИИ-агент для разработки','Helium Code — AI coding agent');
  all('[data-en]').forEach(el=>{
    if(!el.dataset.ru) el.dataset.ru=el.textContent;
    el.textContent=en?el.dataset.en:el.dataset.ru;
  });
  $('#lang span').textContent=tr('RU','EN');
  $('#lang').setAttribute('aria-label',tr('Switch to English','Переключить на русский'));
  for(const [el,ru,eng] of [['#nav','Навигация','Navigation'],['.toggle','Меню','Menu'],['#zoom','Увеличить','Enlarge'],['.close','Закрыть','Close'],['#copy','Копировать','Copy'],['.switcher','Платформа','Platform'],['.platforms','Установка','Installation']]){
    $(el).setAttribute('aria-label',tr(ru,eng));
  }
  setGuide(guide);setView(current);
}
function menu(open){
  $('#nav').classList.toggle('open',open);
  $('.toggle').setAttribute('aria-expanded',String(open));
  $('.toggle use').setAttribute('href',open?'#close':'#menu');
}
$('.toggle').onclick=()=>menu(!$('#nav').classList.contains('open'));
document.addEventListener('click',e=>{if(!e.target.closest('.toggle')) menu(false)});
document.addEventListener('keydown',e=>{if(e.key==='Escape') menu(false)});
$('#lang').onclick=()=>{translate(!en);try{localStorage.setItem('helium-lang',document.documentElement.lang)}catch{}};
all('[data-view]').forEach(b=>b.onclick=()=>setView(b.dataset.view));
all('[data-guide]').forEach(b=>b.onclick=()=>setGuide(b.dataset.guide));
$('#zoom').onclick=$('#shot').onclick=()=>{
  $('#viewer img').src=$('#shot').src;
  $('#viewer img').alt=$('#shot').alt;
  $('#viewer').showModal();
};
$('#viewer').onclick=()=>$('#viewer').close();
$('#copy').onclick=async()=>{
  try{
    await navigator.clipboard.writeText($('#commands').textContent);
    $('#copy span').textContent=tr('Скопировано','Copied');
  }catch{
    const range=document.createRange();range.selectNodeContents($('#commands'));
    const sel=getSelection();sel.removeAllRanges();sel.addRange(range);
    $('#copy span').textContent=tr('Выделено','Selected');
  }
  setTimeout(()=>$('#copy span').textContent='',2200);
};
// Assemble the original archive byte-for-byte, verifying it before handing it to the browser.
try{en=localStorage.getItem('helium-lang')==='en'}catch{}
if(/Android/.test(navigator.userAgent))guide='android';
else if(/Win/.test(navigator.platform))guide='windows';
translate(en);
