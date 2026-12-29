// The Groups page: what the bots do inside your groups.
(()=>{
const view=document.querySelector('[data-view=groups]');
let groups=[],botList=[],here='',draft={},tab='features';
const key=g=>g.bot+':'+g.chat;
const current=()=>groups.find(g=>key(g)===here);
function button(text,fn,cls){const b=el('button',text,cls);b.type='button';b.onclick=fn;return b}
function card(title,note,...nodes){const c=el('div','','card');if(title)c.append(el('h3',title));if(note)c.append(el('p',note,'dim'));c.append(...nodes);return c}
function field(label,node){const l=el('label','','field');l.append(label,node);return l}
function toggle(k,label){
  const l=el('label','','switch'),box=el('input');box.type='checkbox';box.checked=!!draft[k];box.onchange=()=>draft[k]=box.checked;
  l.append(box,' '+label);return l;
}
function input(k,attrs){const e=el(attrs.rows?'textarea':'input');Object.assign(e,attrs);e.value=draft[k]??'';e.dir='auto';e.oninput=()=>draft[k]=e.value;return e}
const number=(k,label)=>field(label,input(k,{type:'number',min:0}));
async function load(){
  const d=await api('/api/groups');if(!d)return;
  groups=d.groups;botList=d.bots;
  if(!current())here=groups[0]?key(groups[0]):'';
  draft={...current()?.settings};draw();
}
async function send(body,done){
  const g=current(),d=await api('/api/groups',{bot:g?.bot,chat:g?.chat,...body});
  if(d){toast(d.warning||done);load()}
  return d;
}
// a picture, GIF or video to go with a welcome or goodbye
function media(k){
  const wrap=el('div','','row');
  if(draft[k]){wrap.append(el('span','📎 '+draft[k].name),button('✕ Remove',()=>{draft[k]=null;draw()},'mini'));return wrap}
  const label=el('label','🖼 Add a photo, GIF or video','switch'),file=el('input');file.type='file';file.accept='.gif,.mp4,.mov,.jpg,.jpeg,.png,.webp';
  file.onchange=async()=>{
    const form=new FormData();form.append('file',file.files[0]);toast('Uploading…');
    let d;try{d=await(await fetch('/api/builder/media',{method:'POST',headers:{'X-Panel':'1'},body:form})).json()}catch{d={error:'Upload failed. The limit is 50 MB.'}}
    if(d.error){toast(d.error);return}
    if(!['photo','video','animation'].includes(d.kind)){toast('Choose a photo, GIF or video');return}
    draft[k]=d;draw();toast('Added. Press Save.');
  };
  label.append(file);wrap.append(label);return wrap;
}
const WORDS=['name','full_name','username','id','group','members_amount','joined_time','joined_date','time','date','warns'];
// tap a word to drop it into the text
function words(box,k){
  const row=el('div','','chips');
  WORDS.forEach(w=>row.append(button(`{${w}}`,()=>{box.setRangeText(`{${w}}`,box.selectionStart,box.selectionEnd,'end');draft[k]=box.value;box.focus()},'mini')));
  return row;
}
function writer(k,label,attrs){const box=input(k,attrs),wrap=el('div');wrap.append(field(label,box),words(box,k));return wrap}
function recommended(){
  Object.assign(draft,{welcome_on:true,clean_service:true,captcha:true,flood:true,repeat:true,newbie_hours:24,tidy:true,notify:true});
  draw();toast('Recommended settings filled in. Press Save.');
}
function features(){
  return [
    card('👋 Welcome','Tap a word to add it. You can also style text: <b>bold</b>, <i>italic</i>, <code>code</code>.',toggle('welcome_on','Welcome new members'),writer('welcome','Welcome text',{rows:3}),media('welcome_media'),toggle('clean_service','Delete “joined” and “left” notices')),
    card('🚪 Goodbye',null,toggle('goodbye_on','Say goodbye'),writer('goodbye','Goodbye text',{rows:2}),media('goodbye_media')),
    card('🔗 Buttons','Shown under the welcome, rules and announcement. One per line: title = https://link',input('buttons',{rows:3,placeholder:'Our website = https://example.com'})),
    card('📢 Join a channel to talk','Members who have not joined cannot write. Make this bot an admin of the channel. Up to 3 channels, one per line: @channel, or for a private one: -100… https://t.me/+invite',
      toggle('join_on','Require joining'),field('Channels',input('join_channels',{rows:3,placeholder:'@mychannel',autocapitalize:'none'})),writer('join_text','What the bot says',{rows:2})),
    card('🤖 Human check','New members cannot write until they tap a button. Stops most spam bots.',toggle('captcha','Check new members'),number('captcha_minutes','Remove them if not tapped after (minutes, 0 = never)'),toggle('auto_approve','Approve join requests automatically'),toggle('no_bots','Remove bots added by members')),
    card('📣 Repeating announcement','Posted again and again; the old one is removed.',writer('announce','Text',{rows:3}),number('announce_hours','Every (hours, 0 = off)')),
    card('🎉 Community','Thank-you points (reply “thanks” or +), /rank, /top, /afk, /dice, /coin, /roll.',toggle('community','Turn on')),
    card('📜 Rules','Members send /rules to read them.',writer('rules','Rules',{rows:5,placeholder:'1. Be kind\n2. No ads'})),
    card('💬 Saved replies','One per line: word = answer. The words in {…} work here too.',input('replies',{rows:4,placeholder:'price = Our prices are in the pinned message'})),
    card('⌨️ Commands in the group','Everyone: /rules, /warns, /report, /id, /info, /admins. Admins: /warn, /unwarn, /mute 30, /unmute, /kick, /ban, /unban, /trust, /untrust, /pin, /unpin, /del, /purge, /lock, /unlock, /link, /stats.')];
}
function protection(){
  return [
    card('🤬 Banned words','One per line or separated by commas. Whole words only; add * to match inside words too.',input('words',{rows:5,placeholder:'badword\nspam*'})),
    card('🚧 Block',null,toggle('links','Links'),toggle('forwards','Forwarded messages'),toggle('stickers','Stickers'),toggle('gifs','GIFs'),toggle('caps','Shouting in capital letters'),
      toggle('as_channel','Messages sent as a channel'),number('newbie_hours','No links from members newer than (hours, 0 = off)'),number('max_length','Longest message allowed (characters, 0 = no limit)')),
    card('🖼 Block media',null,toggle('photos','Photos'),toggle('videos','Videos'),toggle('voices','Voice and video messages'),toggle('files','Files'),toggle('contacts','Contacts'),toggle('locations','Locations'),toggle('polls','Polls')),
    card('🌊 Activity detection',null,toggle('flood','Stop flooding'),number('flood_count','Messages'),number('flood_secs','Within (seconds)'),toggle('repeat','Stop the same message sent 3 times')),
    card('🌙 Night mode','Messages from members are deleted during these hours (the server’s clock). No warnings.',toggle('night','Close the group at night'),
      field('From',input('night_from',{type:'time'})),field('To',input('night_to',{type:'time'})))];
}
function warnings(g){
  const how=el('select');[['mute','Mute them'],['kick','Remove them (can rejoin)'],['ban','Ban them']].forEach(([v,t])=>how.append(new Option(t,v)));how.value=draft.punishment;how.onchange=()=>draft.punishment=how.value;
  const list=g.warns.map(w=>{const row=el('div','','item row');row.append(el('span',`${w.name} · ${w.count} of ${g.settings.warn_limit}`),button('Clear',()=>send({kind:'reset',user:w.id},'Warnings cleared'),'mini'));return row});
  return [
    card('⚠️ Warn system','Every broken rule deletes the message and gives one warning.',number('warn_limit','Warnings before action'),field('Then',how),number('mute_minutes','Mute length (minutes)'),number('warn_days','Warnings expire after (days, 0 = never)'),
      toggle('tidy','Delete the bot’s notices after a while'),toggle('notify','Tell me on the Admin-Bot when someone is punished')),
    card('People with warnings',null,...(list.length?list:[el('p','Nobody. Good group.','dim')])),
    card('Recent actions',null,...(g.log.length?g.log.map(x=>el('div',`${new Date(x.at*1000).toLocaleString()} · ${x.text}`,'item')):[el('p','Nothing yet.','dim')]))];
}
function connectBox(){
  const d=el('details'),bot=el('select'),name=el('input');
  botList.forEach(b=>bot.append(new Option(b.name,b.id)));name.placeholder='@groupname or -100… ID';name.autocapitalize='none';
  d.open=!groups.length;
  d.append(el('summary','＋ Add a group'),el('p','Add your bot to the group as an admin with “Delete messages” and “Ban users”. The group then shows up here by itself after the next message. You can also connect it by name.','dim'),
    field('Bot',bot),name,button('Connect',async()=>{const r=await api('/api/groups',{kind:'connect',bot:bot.value,chat:name.value});if(r){here=bot.value+':'+r.chat;toast('Group connected');load()}},'go'));
  return d;
}
function draw(){
  const g=current(),list=el('div','','chlist');
  groups.forEach(x=>{
    const c=button('',()=>{here=key(x);draft={...x.settings};draw()},key(x)===here?'on':''),text=el('span');
    text.append(el('b',x.title),el('small',x.botname));c.append(el('i',Array.from(x.title)[0]||'?','avatar'),text);list.append(c);
  });
  const top=card('',null,list,connectBox(),button('🔃 Refresh',load,'mini'));
  view.replaceChildren(el('h1','Groups'),top);
  if(!g){view.append(card('No groups yet','Add a bot to a group to start.'));return}
  const tabs=el('div','','tabs');
  [['features','🧰 Features'],['protection','🛡 Protection'],['warnings','⚠️ Warnings']].forEach(([k,t])=>tabs.append(button(t,()=>{tab=k;draw()},tab===k?'on':'')));
  const actions=el('div','','card row');
  actions.append(button('💾 Save',()=>send({kind:'save',settings:draft},'Saved'),'go'),button('✨ Recommended',recommended),
    button('Forget group',e=>{const b=e.target;if(b.textContent!=='Sure?'){b.textContent='Sure?';return}here='';send({kind:'remove'},'Removed from the panel')},'danger'));
  view.append(tabs,...(tab==='features'?features():tab==='protection'?protection():warnings(g)),actions);
}
document.querySelector('[data-page=groups]').addEventListener('click',load);
})();
