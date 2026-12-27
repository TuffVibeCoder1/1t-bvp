(()=>{
const view=document.querySelector('[data-view=builder]');
view.innerHTML=`<h1>Bot Builder</h1>
<div class="card"><label class="field">Bot<select id="b-bot"></select></label><label><input type="checkbox" id="b-on"> Reply to people with this setup</label>
<p class="dim">Do not turn this on for a bot that already runs somewhere else.</p><div class="row"><button class="go" id="b-save">Save</button><button id="b-example">Load an example</button></div></div>
<div class="tabs" id="b-tabs"></div>
<div id="b-body"></div>`;
let cfg=null,users=[],total=0,tab='chat',picked=null,dirty=false;
const uid=()=>Math.random().toString(36).slice(2,10);
const touch=()=>{dirty=true;$('b-save').textContent='Save changes';const s=document.querySelector('.bigbar .go');if(s)s.textContent='Save changes'};
const node=(tag,text,cls,props)=>Object.assign(el(tag,text,cls),props||{});
const input=(value,set,props)=>node('input','','',{value:value??'',oninput:e=>{set(e.target.value);touch()},...props});
const select=(options,value,set)=>{const s=el('select');options.forEach(([v,t])=>s.append(new Option(t,v)));s.value=value??'';s.onchange=()=>{set(s.value);touch()};return s};
const field=(label,child)=>{const l=el('label',label,'field');l.append(child);return l};
const button=(text,fn,cls)=>node('button',text,cls,{type:'button',onclick:fn});
const box=(...kids)=>{const c=el('div','','card');c.append(...kids);return c};
const messages=(first='Choose a message')=>[['',first],...Object.entries(cfg.actions).map(([k,a])=>[k,a.name])];

// the editor looks like the chat: what you see there is what people get
let here=null,pressed='/start',history=[],extraOpen=false,botName='';
const newMessage=(name,text)=>{const k=uid();cfg.actions[k]={name,text,buttons:[],wait:0};return k};
// pick a photo, song or video and keep it on the server
function attach(current,set){
  const wrap=el('div','','tg-file');
  if(current){wrap.append(el('span','📎 '+current.name),button('✕ Remove',()=>set(null)));return wrap}
  const label=el('label','📎 Add photo, song or video'),file=node('input','','',{type:'file',accept:'image/*,video/*,.mp3,.m4a,.ogg',hidden:true});
  file.onchange=async()=>{
    const form=new FormData();form.append('file',file.files[0]);toast('Uploading…');
    let d;
    try{d=await(await fetch('/api/builder/media',{method:'POST',headers:{'X-Panel':'1'},body:form})).json()}
    catch{d={error:'Upload failed. The limit is 50 MB.'}}
    if(d.error){toast(d.error);return}
    toast('Attached');set(d);
  };
  label.append(file);wrap.append(label);return wrap;
}
const everyButton=()=>[...cfg.menu.flat(),...Object.values(cfg.actions).flatMap(a=>a.buttons.flat())];
function newName(){let n=1;const used=everyButton().map(b=>b.text);while(used.includes('Button '+n))n++;return 'Button '+n}
function goTo(key,said){if(here&&here!==key)history.push([here,pressed]);here=key;pressed=said;draw()}
function prepare(){
  if(!cfg.actions[cfg.start])cfg.start=Object.keys(cfg.actions)[0]||newMessage('Welcome','Hello {name} 👋\nPick a button below.');
  if(!cfg.actions[here]){here=cfg.start;pressed='/start';history=[]}
}
const icon=(text,fn,label)=>node('button',text,'tg-icon',{type:'button',onclick:fn,ariaLabel:label,title:label});

function keys(rows,inline){
  const pad=el('div','',inline?'tg-inline':'tg-keys');
  const add=row=>{
    const name=newName(),b={text:name,go:newMessage(name,'Write the reply for this button')};
    row.push(b);if(!rows.includes(row))rows.push(row);picked=b;touch();
    if(inline)draw();else goTo(b.go,name);
  };
  rows.forEach(row=>{
    const line=el('div','','kline');
    row.forEach(b=>line.append(node('button',(b.text||'…')+(b.url!==undefined?' ↗':b.app!==undefined?' 📱':b.copy!==undefined?' 📋':b.alert!==undefined?' 💬':''),`key s-${b.style||'none'}${picked===b?' on':''}`,{type:'button',dir:'auto',onclick:()=>{
      picked=b;if(!inline&&cfg.actions[b.go])goTo(b.go,b.text);else draw()}})));
    if(row.length<(inline?4:3))line.append(button('+',()=>add(row),'plus'));
    pad.append(line);
    if(row.includes(picked))pad.append(sheet(rows,inline));
  });
  pad.append(button(inline?'+ Button under this message':'+ Menu button',()=>add([]),'plus'));
  return pad;
}

// the settings of the tapped button, right under its row
const KINDS_={url:'🔗 Open a link',app:'📱 Open a mini app',copy:'📋 Copy a text',alert:'💬 Show a popup'};
const HINTS={url:['Link','https://'],app:['Web page to open inside Telegram','https://'],copy:['Text to copy','Card number, code…'],alert:['Popup text','Up to 200 letters']};
function sheet(rows,inline){
  const box_=el('div','','sheet'),b=picked,r=rows.findIndex(x=>x.includes(b)),i=rows[r].indexOf(b);
  const change=()=>{for(let n=rows.length-1;n>=0;n--)if(!rows[n].length)rows.splice(n,1);touch();draw()};
  const side=step=>{const j=i+step;if(j>=0&&j<rows[r].length){rows[r].splice(i,1);rows[r].splice(j,0,b);change()}};
  const vertical=step=>{
    let to=rows[r+step];
    if(!to){if(rows[r].length<2)return;to=[];step<0?rows.unshift(to):rows.push(to)}
    rows.find(x=>x.includes(b)).splice(i,1);to.splice(Math.min(i,to.length),0,b);change();
  };
  const rename=v=>{
    const target=cfg.actions[b.go];if(target&&target.name===b.text&&v)target.name=v;
    if(pressed===b.text)pressed=v;
    b.text=v;const on=$('b-body').querySelector('.key.on');if(on)on.textContent=v||'…';
  };
  const name=input(b.text,rename,{dir:'auto'}),faces=el('div','','faces');
  ['🎁','🛒','👤','💰','🏆','⭐','🔥','📢','❓','⚙️','✅','🔙'].forEach(x=>faces.append(button(x,()=>{rename(x+' '+b.text);name.value=b.text;touch()})));
  const colours=el('div','','colours');
  [['','Default'],['primary','Blue'],['success','Green'],['danger','Red']].forEach(([v,t])=>colours.append(button(t,()=>{if(v)b.style=v;else delete b.style;touch();draw()},'s-'+(v||'none')+((b.style||'')===v?' chosen':''))));
  const kind=Object.keys(KINDS_).find(k=>b[k]!==undefined)||b.go;
  const what=select([...messages(),['+','➕ A new message'],...(inline?Object.entries(KINDS_):[])],kind,v=>{
    Object.keys(KINDS_).forEach(k=>delete b[k]);delete b.go;
    if(KINDS_[v])b[v]=v==='url'||v==='app'?'https://':'';else b.go=v==='+'?newMessage(b.text,'Write the reply for this button'):v;
    if(!inline&&b.go)goTo(b.go,b.text);else draw();
  });
  box_.append(field('Button name',name),faces,field('Colour',colours),field('When tapped',what));
  if(HINTS[kind])box_.append(field(HINTS[kind][0],input(b[kind],v=>b[kind]=v,{placeholder:HINTS[kind][1],dir:'auto'})));
  const tools=el('div','','moves');
  tools.append(button('←',()=>side(-1)),button('→',()=>side(1)),button('↑',()=>vertical(-1)),button('↓',()=>vertical(1)));
  const acts=el('div','','row');
  acts.append(button('⧉ Copy',()=>{
    let label=b.text,n=2;if(!inline)while(cfg.menu.flat().some(x=>x.text===label))label=b.text+' '+n++;
    picked={...b,text:label};if(rows[r].length<(inline?4:3))rows[r].splice(i+1,0,picked);else rows.splice(r+1,0,[picked]);change()}),
    button('🗑 Delete',()=>{rows[r].splice(i,1);picked=null;change()},'danger'),button('✓ Done',()=>{picked=null;draw()},'go'));
  if(inline&&cfg.actions[b.go])box_.append(button('Edit its reply ➜',()=>{picked=null;goTo(b.go,b.text)}));
  box_.append(tools,acts);
  return box_;
}

// if / else-if / else: send a different message depending on what the person has
function conditions(a){
  const wrap=el('div','','rules');
  wrap.append(el('b','🔀 Conditions'));
  const rules=a.rules||[];
  if(!rules.length)wrap.append(el('p','Send a different message depending on coins, invited friends or luck.','dim'));
  rules.forEach((r,n)=>{
    const rule=el('div','','rule'),test=el('div','','test');
    test.append(select([...cfg.values.map(v=>[v.name,v.name]),['invites','invited friends'],['random','random 1–100']],r.value,v=>r.value=v),
      select([['>=','≥'],['<=','≤'],['>','>'],['<','<'],['=','='],['!=','≠']],r.op,v=>r.op=v),input(r.num,v=>r.num=v,{type:'number',step:'any'}));
    const others=messages().filter(([k])=>k!==here);
    const then=select([...others,['+','➕ A new message']],r.go,v=>{r.go=v==='+'?newMessage('Reply '+(Object.keys(cfg.actions).length+1),'Write this reply'):v;draw()});
    const row=el('div','','row');
    if(cfg.actions[r.go])row.append(button('Edit that message ➜',()=>{picked=null;goTo(r.go,cfg.actions[r.go].name)}));
    row.append(button('Remove',()=>{rules.splice(n,1);touch();draw()}));
    rule.append(el('b',n?'ELSE IF':'IF'),test,field('THEN send',then),row);
    wrap.append(rule);
  });
  if(rules.length)wrap.append(el('p','ELSE send the message written above.','dim'));
  wrap.append(button(rules.length?'+ Else if':'+ Add a condition',()=>{
    (a.rules=rules).push({value:cfg.values[0]?.name||'random',op:'>=',num:cfg.values.length?10:50,go:''});touch();draw()},'plus'));
  return wrap;
}

function chat(){
  const a=cfg.actions[here],phone=el('div','','phone');
  const head=el('div','','tg-head'),who=el('div');
  who.append(el('b',botName),el('small',here===cfg.start?'This is what /start sends':a.name));
  head.append(icon('←',()=>{const last=history.pop();picked=null;if(last){[here,pressed]=last}else{here=cfg.start;pressed='/start'}draw()},'Back'),
    el('i',botName.replace('@','').slice(0,1).toUpperCase()),who,
    icon('⌂',()=>{history=[];here=cfg.start;pressed='/start';picked=null;draw()},'Go to /start'));
  const talk=el('div','','tg-chat');
  const bubble=el('div','','tg-bot');
  const text=node('textarea','','',{value:a.text,dir:'auto',rows:2,ariaLabel:'Message text',placeholder:'Write the message'});
  const grow=()=>{text.style.height='auto';text.style.height=text.scrollHeight+'px'};
  text.oninput=()=>{a.text=text.value;touch();grow()};
  bubble.append(attach(a.media,m=>{if(m)a.media=m;else delete a.media;touch();draw()}),text);
  const wrap=(before,after)=>{const [s,e]=[text.selectionStart,text.selectionEnd];text.setRangeText(before+text.value.slice(s,e)+after,s,e,'end');text.oninput();text.focus()};
  const tools=el('div','','tg-tools');
  [['B','b'],['I','i'],['U','u']].forEach(([label,tag])=>tools.append(button(label,()=>wrap(`<${tag}>`,`</${tag}>`))));
  ['name','link','invites',...cfg.values.map(v=>v.name)].forEach(v=>tools.append(button('+'+v,()=>wrap(`{${v}}`,''))));
  talk.append(el('div',pressed,'tg-me'),bubble,keys(a.buttons,true),tools);
  requestAnimationFrame(grow);

  const c=a.change||(a.change={value:'',op:'+',num:1}),more=el('details','','tg-more'),math=el('div','','row');
  more.open=extraOpen;more.ontoggle=()=>extraOpen=more.open;
  math.append(select([['','No math'],...cfg.values.map(v=>[v.name,v.name])],c.value,v=>c.value=v),
    select([['+','+ add'],['-','− take'],['*','× multiply'],['/','÷ divide'],['=','= set to']],c.op,v=>c.op=v),input(c.num,v=>c.num=v,{type:'number',step:'any'}));
  more.append(el('summary','⚙️ Math and timer for this message'),math,
    el('p',cfg.values.length?'“Take” stops with a warning when the person does not have enough.':'Add coins or points under Values first.','dim'),
    field('Hours before the same person can use it again (0 = no limit)',input(a.wait,v=>a.wait=v,{type:'number',min:0,step:'any'})));
  if(here!==cfg.start)more.append(button('Delete this message',()=>{
    delete cfg.actions[here];
    const keep=rows=>rows.map(r=>r.filter(b=>b.go!==here)).filter(r=>r.length);
    cfg.menu=keep(cfg.menu);Object.values(cfg.actions).forEach(x=>x.buttons=keep(x.buttons));
    cfg.commands=cfg.commands.filter(x=>x.go!==here);
    Object.values(cfg.actions).forEach(x=>{if(x.rules)x.rules=x.rules.filter(r=>r.go!==here)});here=null;picked=null;touch();draw()},'danger'));
  talk.append(conditions(a),more);

  const bar=el('div','','tg-bar');bar.append(el('span','☺'),el('em','Message'),el('span','📎'),el('span','🎤'));
  phone.append(head,talk,bar,keys(cfg.menu,false));
  return phone;
}

function draw(){
  const body=$('b-body');body.replaceChildren();
  body.classList.toggle('big',big&&tab==='chat'&&!!cfg);
  all('#b-tabs button').forEach(b=>b.classList.toggle('on',b.dataset.b===tab));
  if(!cfg){body.append(box(el('p','Add a bot on the Bots page first.','dim')));return}
  $('b-on').checked=cfg.on;
  if(tab==='chat'){
    prepare();
    const jump=select(Object.entries(cfg.actions).map(([k,a])=>[k,k===cfg.start?'/start':a.name]),here,()=>{});
    jump.onchange=()=>{picked=null;goTo(jump.value,cfg.actions[jump.value].name)};
    const bar=el('div','','bigbar');
    bar.append(button(big?'✕ Close':'⛶ Full screen',()=>{big=!big;draw()}),button(dirty?'Save changes':'Save',()=>$('b-save').click(),'go'));
    body.append(bar,field('Message you are editing',jump),chat());
  }else if(tab==='grow'){
    const i=cfg.invite,j=cfg.join;
    body.append(box(el('h3','🏆 Invite friends'),el('p','Each person gets their own link. They are rewarded when someone new joins through it.','dim'),
      field('Reward them with',select([['','Nothing, only count them'],...cfg.values.map(v=>[v.name,v.name])],i.value,v=>i.value=v)),
      field('Amount for each friend',input(i.reward,v=>i.reward=v,{type:'number',min:0,step:'any'})),
      button('Add an Invite button to the menu',()=>{
        prepare();
        if(everyButton().some(b=>b.text==='🏆 Invite friends')){toast('It is already there');return}
        if(!cfg.values.length){cfg.values.push({name:'coins',start:0});i.value='coins';i.reward=5}
        const key=newMessage('Invite friends','Send this link to your friends:\n{link}\n\nFriends who joined: {invites}');
        cfg.menu.push([{text:'🏆 Invite friends',go:key}]);here=key;pressed='🏆 Invite friends';tab='chat';touch();draw();toast('Added. Press Save.');
      })),
      box(el('h3','📢 Join a channel first'),el('p','People must join your channel before the bot answers. Make the bot an admin of that channel. Leave empty to turn this off.','dim'),
        field('Channel',input(j.channel,v=>j.channel=v,{placeholder:'@yourchannel',autocapitalize:'none'})),
        field('Invite link (only for a private channel)',input(j.link,v=>j.link=v,{placeholder:'https://t.me/+…'})),
        field('What the bot says',input(j.text,v=>j.text=v,{placeholder:'Please join our channel first',dir:'auto'}))));
  }else if(tab==='cast'){
    const text=node('textarea','','',{value:cast.text,dir:'auto',placeholder:'Your message to everyone',oninput:e=>cast.text=e.target.value});
    const status=el('p',progress(),'dim');status.id='b-progress';
    const send=button('Send to everyone',async()=>{
      if(!send.textContent.startsWith('Confirm')){send.textContent=`Confirm: send to ${total} people`;return}
      send.textContent='Send to everyone';
      if(await api('/api/builder',{bot:$('b-bot').value,kind:'broadcast',text:cast.text,media:cast.media})){cast={text:'',media:null};draw();watch()}
    },'go');
    body.append(box(el('h3','📣 Broadcast'),el('p','Goes to everyone who started this bot and did not block it. <b>, <i> and <u> work.','dim'),
      text,attach(cast.media,m=>{cast.media=m;draw()}),send,status));
  }else if(tab==='commands'){
    const c=box(el('h3','Commands'),el('p','/start is always there.','dim'));
    cfg.commands.forEach((x,i)=>{const row=el('div','','item row');
      row.append(input(x.command,v=>x.command=v,{placeholder:'help'}),input(x.desc,v=>x.desc=v,{placeholder:'What it does'}),
        select(messages(),x.go,v=>x.go=v),button('Remove',()=>{cfg.commands.splice(i,1);touch();draw()},'mini'));c.append(row)});
    c.append(button('+ New command',()=>{cfg.commands.push({command:'',desc:'',go:''});touch();draw()}));
    body.append(c);
  }else if(tab==='values'){
    const c=box(el('h3','Values and currencies'),el('p','Each person has their own amount. Change them from a message’s Math part.','dim'));
    cfg.values.forEach((x,i)=>{const row=el('div','','item row');
      row.append(input(x.name,v=>x.name=v,{placeholder:'coins'}),input(x.start,v=>x.start=v,{type:'number',step:'any',placeholder:'Starting amount'}),
        button('Remove',()=>{cfg.values.splice(i,1);touch();draw()},'mini'));c.append(row)});
    c.append(button('+ New value',()=>{cfg.values.push({name:'',start:0});touch();draw()}));
    body.append(c);
  }else{
    const c=box(el('h3',`People (${total})`),el('p','Everyone who has messaged this bot while the panel was running. The newest 200 are shown.','dim'));
    users.forEach(u=>{
      const row=el('div','','item');
      row.append(el('b',u.name||'No name'),el('div',`${u.username?'@'+u.username+' · ':''}ID ${u.id}${(u.invites?` · invited ${u.invites}`:'')+(u.blocked?' · blocked the bot':'')}`,'dim'),
        el('div',`Joined ${new Date(u.first*1000).toLocaleDateString()} · last seen ${new Date(u.last*1000).toLocaleString()}`,'dim'));
      cfg.values.forEach(v=>{
        if(!(v.name in u.values))return;
        const amount=node('input','','',{type:'number',step:'any',value:u.values[v.name]});
        const line=el('div','','row');
        line.append(el('span',v.name),amount,button('Set',async()=>{
          if(await api('/api/builder',{bot:$('b-bot').value,kind:'value',user:u.id,name:v.name,amount:amount.value})){u.values[v.name]=amount.value;toast('Saved')}},'mini'));
        row.append(line);
      });
      c.append(row);
    });
    if(!users.length)c.append(el('p','Nobody yet. Send /start to your bot.','dim'));
    else c.append(button('Refresh',async()=>{await fetchUsers();draw()}));
    body.append(c);
  }
}
let cast={text:'',media:null},sent=null,watching;
const progress=()=>sent?`${sent.running?'Sending':'Finished'}: ${sent.sent} of ${sent.total} sent${sent.failed?`, ${sent.failed} failed`:''}`:'';
function watch(){
  clearInterval(watching);
  watching=setInterval(async()=>{await fetchUsers();const p=$('b-progress');if(p)p.textContent=progress();if(!sent?.running)clearInterval(watching)},1500);
}
let big=false;
const fetchBot=()=>api('/api/builder?bot='+encodeURIComponent($('b-bot').value));
async function fetchUsers(){const d=await fetchBot();if(d){users=d.users;total=d.total;sent=d.sending}}
async function load(keep){
  if(!keep){here=null;history=[];pressed='/start'}
  cfg=null;picked=null;dirty=false;$('b-save').textContent='Save';
  if($('b-bot').value){const d=await fetchBot();if(d){cfg=d.config;users=d.users;total=d.total;sent=d.sending;botName=$('b-bot').selectedOptions[0].text}}
  draw();
}
async function show(){
  const list=await api('/api/bots');if(!list)return;
  const old=$('b-bot').value;
  $('b-bot').replaceChildren(...list.map(b=>new Option(b.name,b.id)));
  if(list.some(b=>b.id===old))$('b-bot').value=old;
  if(!dirty||$('b-bot').value!==old)load();
}
[['chat','Chat'],['grow','Grow'],['cast','Broadcast'],['commands','Commands'],['values','Values'],['people','People']].forEach(([k,t])=>{
  const b=button(t,async()=>{tab=k;picked=null;if((k==='people'||k==='cast')&&cfg)await fetchUsers();draw();if(k==='cast'&&sent?.running)watch()});b.dataset.b=k;$('b-tabs').append(b)});
$('b-bot').onchange=()=>load();
$('b-on').onchange=()=>{if(cfg){cfg.on=$('b-on').checked;touch()}};
$('b-save').onclick=async()=>{
  if(!cfg)return;
  if(await api('/api/builder',{bot:$('b-bot').value,config:cfg})){toast(cfg.on?'Saved. Send /start to your bot.':'Saved. Tick “Reply to people” to make it live.');await load(true)}
};
$('b-example').onclick=()=>{
  if(!cfg)return;
  const b=$('b-example');
  if((dirty||cfg.menu.length||Object.keys(cfg.actions).length>1)&&!b.textContent.startsWith('Confirm')){b.textContent='Confirm: replace my setup';setTimeout(()=>b.textContent='Load an example',5000);return}
  b.textContent='Load an example';
  const msg=(name,text,more)=>({name,text,buttons:[],wait:0,...more});
  cfg={on:cfg.on,invite:{value:'coins',reward:5},join:cfg.join,start:'welcome',values:[{name:'coins',start:10}],
    actions:{welcome:msg('Welcome','Hello <b>{name}</b> 👋\nPick a button below.'),
      me:msg('My account','Your ID: {id}\nCoins: {coins}'),
      bonus:msg('Daily bonus','🎁 +5 coins. You now have {coins}.',{wait:24,change:{value:'coins',op:'+',num:5}}),
      shop:msg('Shop','You have {coins} coins.',{buttons:[[{text:'🎲 Lucky box (10 coins)',go:'box'}]]}),
      box:msg('Lucky box','🎉 You opened a box. Coins left: {coins}',{change:{value:'coins',op:'-',num:10}})},
    menu:[[{text:'🎁 Daily bonus',go:'bonus'}],[{text:'👤 My account',go:'me'},{text:'🛒 Shop',go:'shop'}]],
    commands:[{command:'account',desc:'My account',go:'me'}]};
  picked=here=null;history=[];touch();draw();toast('Example loaded. Press Save.');
};
document.querySelector('[data-page=builder]').addEventListener('click',show);
window.openBuilder=async(id,part='chat')=>{openPage('builder');await show();$('b-bot').value=id;tab=part;await load()};
new MutationObserver(()=>{if(view.hidden&&big){big=false;draw()}}).observe(view,{attributeFilter:['hidden']});
})();
