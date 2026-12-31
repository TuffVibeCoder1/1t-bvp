// The Templates Bot page: ready-made bots.
(()=>{
const view=document.querySelector('[data-view=kits]');
let data={bots:[],kits:[]},bot='';
function button(text,fn,cls){const b=el('button',text,cls);b.type='button';b.onclick=fn;return b}
function card(title,note,...nodes){const c=el('div','','card');c.append(el('h3',title));if(note)c.append(el('p',note,'dim'));c.append(...nodes);return c}
function row(...nodes){const r=el('div','','row');r.append(...nodes);return r}
async function load(){const d=await api('api/kits');if(!d)return;data=d;if(!d.bots.some(b=>b.id===bot))bot=d.bots[0]?.id||'';draw()}
async function send(body,done){const d=await api('api/kits',{bot,...body});if(d){toast(done);load()}}
function status(b,kit){
  const link=el('input');link.readOnly=true;link.value=b.claim;
  const copy=button('Copy',async()=>{try{await navigator.clipboard.writeText(b.claim);toast('Copied')}catch{link.select();toast('Press and hold to copy')}},'mini');
  const welcome=el('textarea');welcome.rows=3;welcome.dir='auto';welcome.value=b.welcome;welcome.placeholder=kit.welcome;
  const owner=b.owner
    ?[el('p','👑 You are connected as the owner.','dim'),button('Change owner',()=>send({kind:'owner'},'Open the new link to claim it'),'mini')]
    :[el('p','👑 Open this link in Telegram and press Start to become the owner:','dim'),link,row(copy,button('Open',()=>window.open(b.claim,'_blank'),'mini'),button('🔃 Check',load,'mini'))];
  const stats=`${b.people} people`+(kit.key==='music'?` · ${b.songs} songs`:'')+(b.done?` · ${b.done} files made`:'');
  return card(`${kit.icon} ${kit.name}`,(b.paused?'⚠️ This bot is paused, so it will not answer. ':'')+(b.on?'Running. ':'Turned off. ')+stats,
    row(button(b.on?'⛔ Turn off':'▶️ Turn on',()=>send({kind:'power',on:!b.on},b.on?'Off':'On'),b.on?'':'go')),...owner,
    el('p','Greeting (empty = the usual one)','dim'),welcome,button('Save greeting',()=>send({kind:'welcome',text:welcome.value},'Saved'),'mini'));
}
function draw(){
  const y=scrollY,head=[el('h1','Templates Bot'),el('p','Ready-made bots. Pick one of your bots, tap a template and it works at once.','dim')];
  if(!data.bots.length){view.replaceChildren(...head,card('No bots yet','Add a bot on the Bots page first.'));return}
  const pick=el('select');pick.dataset.title='Bot';data.bots.forEach(b=>pick.append(new Option(b.name+(b.on?' · template on':''),b.id)));pick.value=bot;pick.onchange=()=>{bot=pick.value;draw()};
  const b=data.bots.find(x=>x.id===bot),active=data.kits.find(k=>k.key===b.kit);
  const grid=el('div','','kits');
  data.kits.forEach(k=>{
    const mine=k.key===b.kit;
    const use=button(mine?'✓ In use':'Use this',e=>{
      const t=e.target;if(b.kit&&t.textContent!=='Tap again to switch'){t.textContent='Tap again to switch';return}
      send({kind:'use',kit:k.key},k.name+' is on');scrollTo(0,0);
    },mine?'':'go');
    use.disabled=mine;
    const c=card(`${k.icon} ${k.name}`,k.about,use);if(mine)c.classList.add('using');grid.append(c);
  });
  view.replaceChildren(...head,card('🤖 Bot','While a template is on, it answers private chats instead of Bot Builder. Groups and channels work as before.',pick),
    ...(active?[status(b,active)]:[]),grid);
  scrollTo(0,y);
}
document.querySelector('[data-page=kits]').addEventListener('click',load);
})();
