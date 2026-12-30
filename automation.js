// The Automation page, and a nicer list for every drop-down in the panel.
(()=>{
const view=document.querySelector('[data-view=automation]');
let data={channels:[],bots:[],posts:[],allowed:null},chat='',squad=new Set(),post='',auto=new Set(DEFAULTS),texts={},failed=[];
const TEXTS=[['signature','Added under each song or media post'],['reply_audio','Reply after a song or voice message'],['reply_media','Reply after a photo, video or GIF']];
function button(text,fn,cls){const b=el('button',text,cls);b.type='button';b.onclick=fn;return b}
function card(title,note,...nodes){const c=el('div','','card');c.append(el('h3',title));if(note)c.append(el('p',note,'dim'));c.append(...nodes);return c}
function row(...nodes){const r=el('div','','row');r.append(...nodes);return r}
async function load(){
  const d=await api('/api/automation?chat='+encodeURIComponent(chat));if(!d)return;
  data=d;
  if(!d.channels.some(c=>c.chat===chat)&&d.channels.length){chat=d.channels[0].chat;squad=new Set();return load()}
  const here=d.bots.filter(b=>b.settings);
  if(!squad.size)squad=new Set(here.map(b=>b.id));
  const s=here[0]?.settings||{};
  auto=new Set(s.emojis||DEFAULTS);TEXTS.forEach(([k])=>texts[k]=s[k]||'');
  draw();
}
async function send(body,done){
  const d=await api('/api/automation',{chat,bots:[...squad],...body});
  if(!d)return;
  failed=d.failed;toast(`${done}: ${d.done} bot${d.done===1?'':'s'}`+(d.failed.length?`, ${d.failed.length} failed`:''));
  return d;
}
function grid(isOn,tap){
  const g=el('div','','emoji-grid');
  CHOICES.filter(e=>!data.allowed||data.allowed.includes(e)).forEach(e=>g.append(button(e,()=>tap(e),isOn(e)?'on':'')));
  return g;
}
function channelCard(){
  const pick=el('select');pick.dataset.title='Channel';
  data.channels.forEach(c=>pick.append(new Option(`${c.title} · ${c.bots.length} bot${c.bots.length===1?'':'s'}`,c.chat)));
  pick.value=chat;pick.onchange=()=>{chat=pick.value;squad=new Set();post='';failed=[];load()};
  const name=el('input');name.placeholder='@channelname or -100… ID';name.autocapitalize='none';
  const more=el('details');more.open=!data.channels.length;
  more.append(el('summary','＋ Add a channel'),el('p','Make the bots admins of the channel, pick them below, then connect.','dim'),row(name,button('Connect',async()=>{
    const d=await send({kind:'connect',chat:name.value},'Connected');if(d?.chat){chat=d.chat;load()}else draw();
  },'go')));
  return card('📢 Channel',null,...(data.channels.length?[pick]:[el('p','No channel yet.','dim')]),more);
}
function botCard(){
  const list=el('div','','squad');
  data.bots.forEach(b=>{
    const on=squad.has(b.id),state=b.paused?'paused':!b.settings?'not connected here':b.settings.react?'auto reacting':'connected';
    const c=button('',()=>{on?squad.delete(b.id):squad.add(b.id);draw()},on?'on':'');c.append(el('b',(on?'✓ ':'')+b.name),el('small',state));list.append(c);
  });
  const join=data.bots.filter(b=>squad.has(b.id)&&!b.settings);
  return card('🤖 Bots',`${squad.size} of ${data.bots.length} chosen. Everything below uses the chosen bots.`,
    row(button('All',()=>{data.bots.forEach(b=>squad.add(b.id));draw()},'mini'),button('None',()=>{squad.clear();draw()},'mini')),list,
    ...(join.length&&chat?[button(`Connect ${join.length} to this channel`,async()=>{await send({kind:'connect',bots:join.map(b=>b.id)},'Connected');load()},'go')]:[]),
    ...failed.map(x=>el('div','⚠️ '+x,'item')));
}
function nowCard(){
  const link=el('input');link.placeholder='Post link or number';link.value=post;link.oninput=()=>post=link.value;link.autocapitalize='none';
  const recent=el('div','','postlist');
  data.posts.forEach(p=>{const b=button('',()=>{post=String(p.id);draw()},post===String(p.id)?'on':'');b.append(el('small','#'+p.id),el('span',p.text));b.dir='auto';recent.append(b)});
  const react=async e=>{if(!post){toast('Choose a post first');return}await send({kind:'react',post,emoji:e},e?e+' sent':'Reactions removed');draw()};
  return card('⚡ React now','Choose a post, then tap an emoji. The chosen bots put it under that post at once.',
    ...(data.posts.length?[recent]:[el('p','New posts show up here. For older ones, paste the link.','dim')]),link,grid(()=>false,react),button('Remove their reactions',()=>react(''),'mini'));
}
function autoCard(){
  return card('🎲 Automatic reactions','Each chosen bot reacts to every new post with one of these.',
    grid(e=>auto.has(e),e=>{auto.has(e)?auto.delete(e):auto.add(e);draw()}),
    row(button('Turn on',async()=>{await send({kind:'auto',on:true,emojis:[...auto].join(' ')},'Auto reactions on');load()},'go'),
      button('Turn off',async()=>{await send({kind:'auto',on:false},'Auto reactions off');load()})));
}
function textCard(){
  const boxes=TEXTS.map(([k,label])=>{const l=el('label','','field'),t=el('textarea');t.value=texts[k]||'';t.dir='auto';t.rows=2;t.oninput=()=>texts[k]=t.value;l.append(label,t);return l});
  return card('✍️ Captions and replies','Saved to the chosen bots. Each post is still edited and answered only once. Empty means off.',...boxes,
    button('Save texts',async()=>{await send({kind:'texts',...texts},'Saved');load()},'go'));
}
function draw(){
  const y=scrollY;
  view.replaceChildren(el('h1','Automation'),channelCard(),botCard(),...(chat&&data.channels.length?[nowCard(),autoCard(),textCard()]:[]));
  scrollTo(0,y);
}
document.querySelector('[data-page=automation]').addEventListener('click',load);

// ---------- drop-downs: a large sheet instead of the phone's small grey list ----------
const sheet=document.createElement('dialog');sheet.className='chooser';document.body.append(sheet);
sheet.onclick=e=>{if(e.target===sheet)sheet.close()};
function open(select){
  const label=select.dataset.title||select.closest('label')?.firstChild?.textContent?.trim()||select.closest('.item')?.querySelector('span')?.textContent||'Choose one';
  const list=el('div','','options');
  [...select.options].forEach((o,i)=>{
    const b=button(o.text,()=>{
      sheet.close();if(select.selectedIndex===i)return;
      select.selectedIndex=i;['input','change'].forEach(t=>select.dispatchEvent(new Event(t,{bubbles:true})));
    },i===select.selectedIndex?'on':'');
    b.disabled=o.disabled;b.dir='auto';list.append(b);
  });
  sheet.replaceChildren(el('b',label),list,button('Cancel',()=>sheet.close()));
  if(!sheet.open)sheet.showModal();
  list.querySelector('.on')?.scrollIntoView({block:'nearest'});
}
const target=e=>e.target.closest?.('select:not([multiple]):not(:disabled)');
let start=null;
document.addEventListener('touchstart',e=>start=e.touches[0],{passive:true,capture:true});
document.addEventListener('touchend',e=>{
  const s=target(e),t=e.changedTouches[0];
  if(s&&start&&Math.hypot(t.clientX-start.clientX,t.clientY-start.clientY)<10){e.preventDefault();open(s)}
},{passive:false,capture:true});
document.addEventListener('mousedown',e=>{const s=target(e);if(s){e.preventDefault();open(s)}},true);
document.addEventListener('keydown',e=>{const s=target(e);if(s&&['Enter',' ','ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();open(s)}},true);
})();
