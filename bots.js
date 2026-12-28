(()=>{
const board=$('board'),page=$('bot-page');
let list=[],open_=null,tip=null,only=false,query='',tab='parts',people=[],find='',writing=null,synced='';
const btn=(text,fn,cls)=>Object.assign(el('button',text,cls),{type:'button',onclick:fn});
const div=(cls,...kids)=>{const d=el('div','',cls);d.append(...kids);return d};
const dot=state=>el('i','','dot '+state);

// every part of a bot, with its health
function parts(b){
  const p=[
    {icon:'🔌',name:'Connection',state:b.error?'bad':b.paused?'warn':'ok',text:b.error||(b.paused?'Paused: no replies or reactions':'Running')},
    {icon:'💬',name:'Bot Builder replies',state:b.builder?'ok':'off',text:b.builder?'Answering people':'Off'},
    {icon:'📢',name:'Join a channel first',state:b.join?'ok':'off',text:b.join||'Off'},
    {icon:'🏆',name:'Invite rewards',state:b.invite?'ok':'off',text:b.invite?'On':'Off'},
    {icon:'📣',name:'Broadcast',state:!b.sending?'off':b.sending.running||b.sending.failed?'warn':'ok',text:b.sending?`${b.sending.sent} of ${b.sending.total} sent, ${b.sending.failed} failed`:'Nothing sent since the panel started'},
  ];
  Object.values(b.channels).forEach(c=>{
    const on=[c.react&&'reactions',c.signature&&'caption text',(c.reply_audio||c.reply_media)&&'auto reply'].filter(Boolean);
    p.push({icon:'#',name:c.title,state:on.length?'ok':'off',text:on.length?'Channel: '+on.join(', '):'Channel connected, no automation'});
  });
  return p;
}
const health=b=>b.error?'bad':b.paused?'warn':'ok';

function drawBoard(){
  const count=s=>list.filter(b=>health(b)===s).length,total=list.length||1;
  const stat=(title,value,note,split)=>{const c=div('card',el('small',title),el('div',value,'num'),el('small',note));
    if(split){const m=div('meter');split.forEach(([s,n])=>{const i=el('i','',s);i.style.width=n/total*100+'%';m.append(i)});c.append(m)}return c};
  const sum=key=>list.reduce((n,b)=>n+key(b),0);
  const top=div('bar',div('',el('h1','Bots'),el('small',synced?'Updated '+synced:'')),btn('↻ Update',()=>load()));
  const stats=div('sum',
    stat('BOTS',list.length+' / 20',`${count('ok')} running · ${count('warn')} paused · ${count('bad')} error`,[['ok',count('ok')],['warn',count('warn')],['bad',count('bad')]]),
    stat('CHANNELS',sum(b=>Object.keys(b.channels).length),'connected'),
    stat('PEOPLE',sum(b=>b.people),`${sum(b=>b.banned)} blocked by you · ${sum(b=>b.left)} left`),
    stat('REPLYING',sum(b=>+b.builder),'bots with Builder on'));
  const search=Object.assign(el('input'),{placeholder:'Search bot or channel…',value:query,oninput:e=>{query=e.target.value;drawGrid()}});
  const check=Object.assign(el('input'),{type:'checkbox',checked:only,onchange:e=>{only=e.target.checked;drawGrid()}});
  const label=el('label');label.append(check,' Show only problems');
  board.replaceChildren(top,stats,div('bar',search,label),div('grid2'));
  drawGrid();
}
function drawGrid(){
  const words=query.trim().toLowerCase();
  const shown=list.filter(b=>(!only||b.error||b.paused)&&[b.name,...Object.values(b.channels).map(c=>c.title)].join(' ').toLowerCase().includes(words));
  const grid=board.querySelector('.grid2');
  grid.replaceChildren(...shown.map(b=>{
    const title=el('b');title.append(dot(health(b)),b.name);
    const c=div('card',div('bar',title,btn('Manage ➜',()=>manage(b.id),'mini go')),el('small',`${Object.keys(b.channels).length} channels · ${b.people} people`));
    const all_=parts(b),tiles=div('tiles');
    all_.forEach((p,i)=>{const key=b.id+':'+i;tiles.append(Object.assign(btn(p.icon,()=>{tip=tip===key?null:key;drawGrid()},`tile ${p.state}${tip===key?' on':''}`),{title:p.name,ariaLabel:p.name}))});
    c.append(tiles);
    const p=tip?.startsWith(b.id+':')&&all_[+tip.split(':')[1]];
    if(p){const t=div('tip',el('b',p.name),el('div',p.text,'dim'));c.append(t)}
    return c}));
  if(!shown.length)grid.append(el('p',list.length?'Nothing matches.':'No bots yet. Paste a token below to add one.','dim'));
}

// ---------- one bot ----------
async function manage(id){open_=id;tab='parts';writing=null;find='';await fetchPeople();drawPage();window.scrollTo(0,0)}
async function fetchPeople(){const d=await api('/api/builder?bot='+encodeURIComponent(open_));people=d?d.users:[]}
async function change(url,body,done){if(await api(url,body)){toast(done||'Done');await load()}}
function drawPage(){
  const b=list.find(x=>x.id===open_);
  board.hidden=$('bot-tools').hidden=!!b;page.hidden=!b;
  if(!b){open_=null;return}
  const title=el('h3');title.append(dot(health(b)),b.name);
  const tabs=div('tabs');
  [['parts','Parts'],['channels','Channels'],['people',`People (${b.people})`],['danger','Remove']].forEach(([k,t])=>tabs.append(btn(t,async()=>{tab=k;if(k==='people')await fetchPeople();drawPage()},tab===k?'on':'')));
  const card=div('card');
  page.replaceChildren(div('bar',btn('← All bots',()=>{open_=null;drawPage()}),title),tabs,card);
  if(tab==='parts'){
    const row=(p,...buttons)=>{const name=el('b');name.append(dot(p.state),p.icon+' '+p.name);return div('part',div('',name,el('div',p.text,'dim')),...buttons)};
    const [link,replies,join,invite,cast]=parts(b),build=part=>()=>openBuilder(b.id,part);
    card.append(row(link,btn(b.paused?'▶ Resume':'⏸ Pause',()=>change('/api/bots/pause',{bot:b.id,paused:!b.paused}))),
      row(replies,b.ready?btn(b.builder?'Turn off':'Turn on',()=>change('/api/builder',{bot:b.id,kind:'toggle',on:!b.builder})):'',btn('Edit bot',build('chat'),'go')),
      row(join,btn('Edit',build('grow'))),row(invite,btn('Edit',build('grow'))),row(cast,btn('Write one',build('cast'))),
      el('p','Pausing stops replies and reactions. Scheduled posts are still sent.','dim'));
  }else if(tab==='channels'){
    Object.entries(b.channels).forEach(([id,c],i)=>{
      const p=parts(b)[5+i],name=el('b');name.append(dot(p.state),c.title);
      card.append(div('part',div('',name,el('div',p.text,'dim')),
        btn(c.react?'Reactions: on':'Reactions: off',()=>change('/api/action',{kind:'react',bot:b.id,chat:id,value:c.react?'off':'on'}),c.react?'go':''),
        btn('All settings ➜',()=>{$('bot').value=b.id;fill();$('chat').value=id;mark();openPage('channels')})));
    });
    if(!card.children.length)card.append(el('p','No channels yet. Connect one on the Channels page.','dim'),btn('Open Channels',()=>{$('bot').value=b.id;fill();openPage('channels')},'go'));
  }else if(tab==='people'){
    const search=Object.assign(el('input'),{placeholder:'Search name, @username or ID',value:find,oninput:e=>{find=e.target.value;drawPeople()}});
    card.append(search,div('rows'));
    const drawPeople=()=>{
      const words=find.trim().toLowerCase(),box=card.querySelector('.rows');
      const shown=people.filter(u=>`${u.name} @${u.username} ${u.id}`.toLowerCase().includes(words));
      box.replaceChildren(...shown.map(u=>{
        const name=el('b');name.append(dot(u.banned?'bad':u.blocked?'warn':'ok'),u.name||'No name');
        const note=[u.username&&'@'+u.username,'ID '+u.id,u.banned&&'blocked by you',u.blocked&&'blocked the bot',u.invites&&'invited '+u.invites,...Object.entries({...u.values,...u.answers}).map(([k,v])=>`${k}: ${v}`)].filter(Boolean).join(' · ');
        const row=div('part',div('',name,el('div',note,'dim')),
          btn('✉ Message',()=>{writing=writing===u.id?null:u.id;drawPeople()},'mini'),
          btn(u.banned?'Unblock':'Block',async()=>{if(await api('/api/builder',{bot:b.id,kind:'ban',user:u.id,on:!u.banned})){u.banned=!u.banned;drawPeople();load()}},'mini'+(u.banned?'':' danger')));
        if(writing===u.id){
          const text=Object.assign(el('textarea'),{placeholder:'Message to '+(u.name||u.id),dir:'auto'});
          row.append(text,btn('Send',async()=>{if(await api('/api/builder',{bot:b.id,kind:'send',user:u.id,text:text.value})){writing=null;toast('Sent');drawPeople()}},'go'));
        }
        return row}));
      if(!shown.length)box.append(el('p',people.length?'Nothing matches.':'Nobody has messaged this bot yet.','dim'));
    };
    drawPeople();
  }else{
    const x=btn('Remove this bot',async()=>{
      if(x.textContent==='Remove this bot'){x.textContent='Confirm removal';return}
      if(await api('/api/action',{kind:'remove',bot:b.id})){open_=null;toast('Removed');refresh()}},'danger');
    card.append(el('p','Removing deletes its channels, its Builder setup and its list of people from this panel. The bot itself stays in Telegram.','dim'),x);
  }
}
async function load(){
  const d=await api('/api/bots');if(!d)return;
  list=d;synced=new Date().toLocaleTimeString();drawBoard();drawPage();
}
window.drawBots=load;
document.querySelector('[data-page=bots]').addEventListener('click',load);
load();
})();
