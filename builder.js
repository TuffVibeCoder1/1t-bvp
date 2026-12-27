(()=>{
const view=document.querySelector('[data-view=builder]');
view.innerHTML=`<h1>Bot Builder</h1>
<div class="card"><label class="field">Bot<select id="b-bot"></select></label><label><input type="checkbox" id="b-on"> Reply to people with this setup</label>
<p class="dim">Do not turn this on for a bot that already runs somewhere else.</p><div class="row"><button class="go" id="b-save">Save</button><button id="b-example">Load an example</button></div></div>
<div class="tabs" id="b-tabs"></div>
<div id="b-body"></div>`;
let cfg=null,users=[],total=0,tab='menu',picked=null,open_=null,dirty=false;
const uid=()=>Math.random().toString(36).slice(2,10);
const touch=()=>{dirty=true;$('b-save').textContent='Save changes'};
const node=(tag,text,cls,props)=>Object.assign(el(tag,text,cls),props||{});
const input=(value,set,props)=>node('input','','',{value:value??'',oninput:e=>{set(e.target.value);touch()},...props});
const select=(options,value,set)=>{const s=el('select');options.forEach(([v,t])=>s.append(new Option(t,v)));s.value=value??'';s.onchange=()=>{set(s.value);touch()};return s};
const field=(label,child)=>{const l=el('label',label,'field');l.append(child);return l};
const button=(text,fn,cls)=>node('button',text,cls,{type:'button',onclick:fn});
const box=(...kids)=>{const c=el('div','','card');c.append(...kids);return c};
const messages=(first='Choose a message')=>[['',first],...Object.entries(cfg.actions).map(([k,a])=>[k,a.name])];

// a keyboard laid out like in Telegram: tap a button to edit or move it
function board(rows,links){
  const wrap=el('div'),pad=el('div','','pad');
  const change=()=>{for(let i=rows.length-1;i>=0;i--)if(!rows[i].length)rows.splice(i,1);touch();draw()};
  rows.forEach((row,r)=>{
    const line=el('div','','kline');
    row.forEach((b,i)=>line.append(button(b.text||'…',()=>{picked=b;draw()},picked===b?'key on':'key')));
    if(row.length<8)line.append(button('+',()=>{row.push(picked={text:'New button'});change()},'add'));
    pad.append(line);
  });
  pad.append(button('+ New row',()=>{rows.push([picked={text:'New button'}]);change()},'add wide_'));
  wrap.append(pad);
  const r=rows.findIndex(row=>row.includes(picked));
  if(r<0)return wrap;
  const i=rows[r].indexOf(picked),tools=el('div','','row');
  const move=(row,at)=>{rows[r].splice(i,1);row.splice(at,0,picked);change()};
  const side=step=>{const j=i+step;if(j>=0&&j<rows[r].length)move(rows[r],j)};
  const vertical=step=>{
    let to=rows[r+step];
    if(!to){if(rows[r].length<2)return;to=[];step<0?rows.unshift(to):rows.push(to)}
    rows.find(x=>x.includes(picked)).splice(i,1);to.splice(Math.min(i,to.length),0,picked);change();
  };
  tools.append(button('←',()=>side(-1)),button('→',()=>side(1)),button('↑',()=>vertical(-1)),button('↓',()=>vertical(1)),
    button('Remove',()=>{rows[r].splice(i,1);picked=null;change()},'danger'));
  const name=input(picked.text,v=>{picked.text=v;pad.querySelector('.key.on').textContent=v||'…'});
  wrap.append(field('Button name',name),field('When tapped, send',select(messages(),picked.go,v=>{picked.go=v;delete picked.url})));
  if(links)wrap.append(field('Or open this link',input(picked.url,v=>picked.url=v,{placeholder:'https://'})));
  wrap.append(tools);
  return wrap;
}

function draw(){
  const body=$('b-body');body.replaceChildren();
  all('#b-tabs button').forEach(b=>b.classList.toggle('on',b.dataset.b===tab));
  if(!cfg){body.append(box(el('p','Add a bot on the Bots page first.','dim')));return}
  $('b-on').checked=cfg.on;
  if(tab==='menu'){
    body.append(box(el('h3','Chat menu'),el('p','These buttons sit under the message box. Tap one to change what it does or move it.','dim'),
      field('/start sends',select(messages(),cfg.start,v=>cfg.start=v)),board(cfg.menu,false)));
  }else if(tab==='messages'){
    const list=box(el('h3','Messages'),el('p','Write {name}, {id} or a value like {coins} to show it. <b>bold</b>, <i>italic</i> and <u>underline</u> work.','dim'));
    Object.entries(cfg.actions).forEach(([k,a])=>list.append(button(a.name||'Unnamed',()=>{open_=k;picked=null;draw()},open_===k?'mini go':'mini')));
    list.append(button('+ New message',()=>{open_=uid();cfg.actions[open_]={name:'New message',text:'Hello {name}',buttons:[],wait:0};touch();draw()},'mini'));
    body.append(list);
    const a=cfg.actions[open_];if(!a)return;
    const text=node('textarea','','',{value:a.text,oninput:e=>{a.text=e.target.value;touch()}});
    const c=a.change||(a.change={value:'',op:'+',num:1});
    const math=el('div','','row');
    math.append(select([['','Change nothing'],...cfg.values.map(v=>[v.name,v.name])],c.value,v=>c.value=v),
      select([['+','+ add'],['-','− take'],['*','× multiply'],['/','÷ divide'],['=','= set to']],c.op,v=>c.op=v),input(c.num,v=>c.num=v,{type:'number',step:'any'}));
    body.append(box(field('Name (only you see it)',input(a.name,v=>a.name=v)),field('Text',text),
      el('h3','Math'),math,el('p','“Take” stops with a warning when the person does not have enough.','dim'),
      field('Hours before the same person can use it again (0 = no limit)',input(a.wait,v=>a.wait=v,{type:'number',min:0,step:'any'})),
      el('h3','Buttons under this message'),board(a.buttons,true),
      button('Delete this message',()=>{
        delete cfg.actions[open_];
        const keep=rows=>rows.map(r=>r.filter(b=>b.go!==open_)).filter(r=>r.length);
        cfg.menu=keep(cfg.menu);Object.values(cfg.actions).forEach(x=>x.buttons=keep(x.buttons));
        cfg.commands=cfg.commands.filter(x=>x.go!==open_);if(cfg.start===open_)cfg.start='';
        open_=picked=null;touch();draw()},'danger')));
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
      row.append(el('b',u.name||'No name'),el('div',`${u.username?'@'+u.username+' · ':''}ID ${u.id}${u.blocked?' · blocked the bot':''}`,'dim'),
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
const fetchBot=()=>api('/api/builder?bot='+encodeURIComponent($('b-bot').value));
async function fetchUsers(){const d=await fetchBot();if(d){users=d.users;total=d.total}}
async function load(){
  cfg=null;picked=open_=null;dirty=false;$('b-save').textContent='Save';
  if($('b-bot').value){const d=await fetchBot();if(d){cfg=d.config;users=d.users;total=d.total}}
  draw();
}
async function show(){
  const list=await api('/api/bots');if(!list)return;
  const old=$('b-bot').value;
  $('b-bot').replaceChildren(...list.map(b=>new Option(b.name,b.id)));
  if(list.some(b=>b.id===old))$('b-bot').value=old;
  if(!dirty||$('b-bot').value!==old)load();
}
[['menu','Chat menu'],['messages','Messages'],['commands','Commands'],['values','Values'],['people','People']].forEach(([k,t])=>{
  const b=button(t,async()=>{tab=k;picked=null;if(k==='people'&&cfg)await fetchUsers();draw()});b.dataset.b=k;$('b-tabs').append(b)});
$('b-bot').onchange=load;
$('b-on').onchange=()=>{if(cfg){cfg.on=$('b-on').checked;touch()}};
$('b-save').onclick=async()=>{
  if(!cfg)return;
  if(await api('/api/builder',{bot:$('b-bot').value,config:cfg})){toast('Saved. Send /start to your bot.');const keep=open_;await load();open_=keep;draw()}
};
$('b-example').onclick=()=>{
  if(!cfg)return;
  const b=$('b-example');
  if(Object.keys(cfg.actions).length&&!b.textContent.startsWith('Confirm')){b.textContent='Confirm: replace my setup';setTimeout(()=>b.textContent='Load an example',5000);return}
  b.textContent='Load an example';
  const msg=(name,text,more)=>({name,text,buttons:[],wait:0,...more});
  cfg={on:cfg.on,start:'welcome',values:[{name:'coins',start:10}],
    actions:{welcome:msg('Welcome','Hello <b>{name}</b> 👋\nPick a button below.'),
      me:msg('My account','Your ID: {id}\nCoins: {coins}'),
      bonus:msg('Daily bonus','🎁 +5 coins. You now have {coins}.',{wait:24,change:{value:'coins',op:'+',num:5}}),
      shop:msg('Shop','You have {coins} coins.',{buttons:[[{text:'🎲 Lucky box (10 coins)',go:'box'}]]}),
      box:msg('Lucky box','🎉 You opened a box. Coins left: {coins}',{change:{value:'coins',op:'-',num:10}})},
    menu:[[{text:'🎁 Daily bonus',go:'bonus'}],[{text:'👤 My account',go:'me'},{text:'🛒 Shop',go:'shop'}]],
    commands:[{command:'account',desc:'My account',go:'me'}]};
  picked=open_=null;touch();draw();toast('Example loaded. Press Save.');
};
document.querySelector('[data-page=builder]').addEventListener('click',show);
})();
