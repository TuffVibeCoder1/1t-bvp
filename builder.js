(()=>{
const view=document.querySelector('[data-view=builder]');
view.innerHTML=`<h1>Bot Builder</h1>
<div class="card"><label class="field">Bot<select id="b-bot"></select></label><label><input type="checkbox" id="b-on"> Reply to people with this setup</label>
<p class="dim">Do not turn this on for a bot that already runs somewhere else.</p><div class="row"><button class="go" id="b-save">🚀 Publish</button><button id="b-example">Load an example</button><button id="b-discard" hidden>↩ Discard changes</button></div><p class="dim" id="b-state"></p></div>
<div class="tabs" id="b-tabs"></div>
<div id="b-body"></div>`;
let cfg=null,users=[],total=0,tab='flow',picked=null,dirty=false;
const uid=()=>Math.random().toString(36).slice(2,10);
// every change is kept as a draft by itself; only Publish makes it live
let unpublished=false,timer_,saving=Promise.resolve(),saveNote='',hook='',dev=false;
function status(){
  const e=$('b-state');if(!e)return;
  e.textContent=saveNote||(unpublished?'📝 Draft saved. People still get the published setup.':cfg?'✓ Published. Changes save by themselves as you edit.':'');
  $('b-discard').hidden=!unpublished;
}
const touch=()=>{dirty=true;unpublished=true;saveNote='Saving…';status();clearTimeout(timer_);timer_=setTimeout(saveDraft,1200)};
function saveDraft(){
  clearTimeout(timer_);
  if(!dirty||!cfg)return saving;
  dirty=false;
  const body=JSON.stringify({bot:editing,kind:'draft',config:cfg});
  return saving=saving.then(async()=>{
    try{const r=await fetch('/api/builder',{method:'POST',headers:{'Content-Type':'application/json'},body});if(!r.ok)throw 0;saveNote=''}
    catch{dirty=true;saveNote='⚠ Could not save the draft. Check your connection.'}
    status();
  });
}
let editing='';
addEventListener('pagehide',()=>{if(dirty&&cfg)fetch('/api/builder',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json'},body:JSON.stringify({bot:editing,kind:'draft',config:cfg})})});
const node=(tag,text,cls,props)=>Object.assign(el(tag,text,cls),props||{});
const input=(value,set,props)=>node('input','','',{value:value??'',oninput:e=>{set(e.target.value);touch()},...props});
const select=(options,value,set)=>{const s=el('select');options.forEach(([v,t])=>s.append(new Option(t,v)));s.value=value??'';s.onchange=()=>{set(s.value);touch()};return s};
const field=(label,child)=>{const l=el('label',label,'field');l.append(child);return l};
const button=(text,fn,cls)=>node('button',text,cls,{type:'button',onclick:fn});
const box=(...kids)=>{const c=el('div','','card');c.append(...kids);return c};
const messages=(first='Choose a message')=>[['',first],...Object.entries(cfg.actions).map(([k,a])=>[k,a.name])];

// the editor looks like the chat: what you see there is what people get
let here=null,pressed='/start',history=[],extraOpen=false,botName='';
const newMessage=(name,text)=>{const k=uid();cfg.actions[k]={type:'send',name,text,buttons:[],wait:0};return k};
// pick a photo, song or video and keep it on the server
function attach(current,set){
  const wrap=el('div','','tg-file');
  if(current){wrap.append(el('span','📎 '+current.name),button('✕ Remove',()=>set(null)));return wrap}
  const label=el('label','📎 Add photo, song, video or file'),file=node('input','','',{type:'file',accept:'image/*,video/*,.mp3,.m4a,.ogg,.pdf,.zip,.txt,.docx,.xlsx,.csv',hidden:true});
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
const everyButton=()=>[...cfg.menu.flat(),...Object.values(cfg.menus).flatMap(m=>m.rows.flat()),...Object.values(cfg.actions).flatMap(a=>a.buttons.flat())];
function newName(){let n=1;const used=everyButton().map(b=>b.text);while(used.includes('Button '+n))n++;return 'Button '+n}
function goTo(key,said){
  if(here&&here!==key)history.push([here,pressed]);here=key;pressed=said;
  if(cfg.actions[key]?.menu)menuView=cfg.actions[key].menu;
  if(tab==='flow')sel='a:'+key;draw()}
// open the workflow that runs a block
function showBlock(then,key){const f=flows().find(f=>reach(f.get()).includes(key));if(!f){toast('No workflow reaches that block');return}openIt(f.key);then();draw();centre('a:'+key)}
let menuView='main';
const rowsOf=id=>id==='main'||!cfg.menus[id]?cfg.menu:cfg.menus[id].rows;
const menuNames=()=>[['main','Main menu'],...Object.entries(cfg.menus).map(([k,m])=>[k,m.name])];
// a new menu starts with a way back to the main one
function addMenu(){
  let back=Object.keys(cfg.actions).find(k=>cfg.actions[k].menu==='main'&&cfg.actions[k].name==='Back to main');
  if(!back){back=newMessage('Back to main','Main menu 👇');cfg.actions[back].menu='main'}
  const id=uid();let n=1;const used=Object.values(cfg.menus).map(m=>m.name);while(used.includes('Menu '+n))n++;
  cfg.menus[id]={name:'Menu '+n,rows:[[{text:'🔙 Back',go:back}]]};touch();return id;
}
// every place a block points at another; fn gives the new key, or '' to drop the link
function relink(a,fn){
  a.buttons=a.buttons.map(r=>r.filter(b=>{if(b.go===undefined)return true;b.go=fn(b.go);return !!b.go})).filter(r=>r.length);
  if(a.rules)a.rules=a.rules.filter(r=>{if(!r.go)return true;r.go=fn(r.go);return !!r.go});
  if(a.else&&!(a.else=fn(a.else)))delete a.else;
  if(a.next&&!(a.next.go=fn(a.next.go)))delete a.next;
  if(a.ask)['go','fail','late','cancelgo'].forEach(k=>{if(a.ask[k])a.ask[k]=fn(a.ask[k])});
}
function removeMessage(key){
  delete cfg.actions[key];delete cfg.pos['a:'+key];
  const keep=rows=>rows.map(r=>r.filter(b=>b.go!==key)).filter(r=>r.length);
  cfg.menu=keep(cfg.menu);Object.values(cfg.menus).forEach(m=>m.rows=keep(m.rows));
  Object.values(cfg.actions).forEach(x=>relink(x,k=>k===key?'':k));
  cfg.commands=cfg.commands.filter(x=>x.go!==key);cfg.triggers=cfg.triggers.filter(x=>x.go!==key);if(cfg.start===key)cfg.start='';
}
// a list of blocks to choose from, with "new block" at the end
const choose=(value,set,first='Nothing',self)=>select([['',first],...messages().slice(1).filter(([k])=>k!==self),['+','➕ A new block']],value||'',v=>{
  set(v==='+'?newMessage('Step '+(Object.keys(cfg.actions).length+1),'Write this step'):v);touch();draw()});
function check(label,on,set){const l=el('label'),c=el('input');c.type='checkbox';c.checked=!!on;c.onchange=()=>{set(c.checked);touch();draw()};l.append(c,' '+label);return l}

// ---------- preview with sample values ----------
const SAMPLES={text:'Hello',number:'42',email:'john@example.com',phone:'+1 555 0100',date:'2027-01-15',choice:'',multi:'',location:'35.7, 51.4',contact:'+1 555 0100',file:'file'};
function samples(){
  const w={name:'John',user_name:'John',username:'john',id:'123456789',user_id:'123456789',invites:3,random:57,answer:'Hello',
    date:new Date().toISOString().slice(0,10),time:'12:30',link:'https://t.me/'+botName.replace('@','')+'?start=ref123',hook:'New payment'};
  Object.values(cfg.actions).forEach(a=>{
    if(a.ask)w[a.ask.save]=a.ask.choices?.split(',')[0].trim()||((a.ask.type||'text')==='text'&&a.ask.save.includes('name')?'John Smith':SAMPLES[a.ask.type||'text']);
    (a.do||[]).forEach(d=>{if(d.type==='http')w[d.save||'response']='(server answer)';if(d.type==='set')w[d.name]=d.value})});
  cfg.values.forEach(v=>w[v.name]=Number(v.start)||150);
  return w;
}
function preview(a){
  const out=el('div','','preview');
  const show=()=>{
    out.replaceChildren();
    if(!a.text){out.hidden=true;return}
    out.hidden=false;
    const w=samples(),text=a.text.replace(/\{\{(\w+)\}\}|\{(\w+)\}/g,(m,x,y)=>w[x||y]??m),line=el('div');
    const open=[];
    text.split(/(<\/?(?:b|i|u|s|code|blockquote)>)/i).forEach(part=>{
      const tag=part.match(/^<(\/?)(\w+)>$/);
      if(tag){if(tag[1])open.pop();else{const e=el(tag[2].toLowerCase());(open.at(-1)||line).append(e);open.push(e)}}
      else (open.at(-1)||line).append(part);
    });
    out.append(el('small','👁 Preview with sample values'),line);
  };
  show();out.show=show;return out;
}
// what happens after a message is sent
const INPUTS=[['text','Any text'],['number','A number'],['email','An email address'],['phone','A phone number (typed)'],['contact','Share contact button'],['date','A date'],['choice','Single choice'],['multi','Multiple choice'],['location','A location'],['file','A file or photo']];
function after(a,self){
  const wrap=el('div','','rules');
  if(!a.type)wrap.append(el('b','⚡ After this message'),
    field('Keyboard under the chat',select([['','Keep the current menu'],...menuNames(),['+','➕ A new menu']],a.menu||'',v=>{
      if(v==='+')v=addMenu();if(v)a.menu=v;else delete a.menu;menuView=v||menuView;draw()})));
  if(!a.type)wrap.append(check('❓ Wait for the person to answer',a.ask,on=>{if(on){let n=1;const used=Object.values(cfg.actions).map(x=>x.ask?.save);while(used.includes('answer_'+n))n++;a.ask={save:'answer_'+n,type:'text',go:'',cancel:true};delete a.next}else delete a.ask}));
  if(a.ask){
    const q=a.ask,kind=q.type||'text';
    wrap.append(field('What should they send?',select(INPUTS,kind,v=>{q.type=v;draw()})));
    if(kind==='choice'||kind==='multi')wrap.append(field('Choices, separated by commas',input(q.choices,v=>q.choices=v,{dir:'auto',placeholder:'Small, Medium, Large'})));
    wrap.append(field('Save the answer as (English name)',input(q.save,v=>q.save=v,{autocapitalize:'none'})),
      field('Then run',choose(q.go,v=>q.go=v,'Just say “Saved”',self)),
      field('Message when the answer is wrong (empty = automatic)',input(q.error,v=>q.error=v,{dir:'auto'})),
      field('Wrong tries allowed (0 = no limit)',input(q.retries||0,v=>q.retries=v,{type:'number',min:0,max:20})));
    if(Number(q.retries)>0)wrap.append(field('After too many tries, run',choose(q.fail,v=>q.fail=v,'Just stop asking',self)));
    wrap.append(field('Time limit in minutes (0 = none)',input(q.timeout||0,v=>q.timeout=v,{type:'number',min:0,step:'any'})));
    if(Number(q.timeout)>0)wrap.append(field('When time is up, run',choose(q.late,v=>q.late=v,'Just say “Time is up”',self)));
    wrap.append(check('Show a Cancel button',q.cancel,on=>q.cancel=on));
    if(q.cancel)wrap.append(field('When cancelled, run',choose(q.cancelgo,v=>q.cancelgo=v,'Just say “Cancelled”',self)));
  }else if(!a.type){
    wrap.append(field('Continue to',choose(a.next?.go,v=>{if(v)a.next={delay:0,...a.next,go:v};else delete a.next},'Nothing',self)));
    if(a.next)wrap.append(field('Wait this many seconds first (0 to 60)',input(a.next.delay,v=>a.next.delay=v,{type:'number',min:0,max:60})));
  }
  if(!a.type)wrap.append(field('🔔 Notify me on the Admin-Bot (leave empty for no)',input(a.notify,v=>a.notify=v,{placeholder:'New order: {answer}',dir:'auto'})));
  return wrap;
}

// extra things a block does, chosen from a list; no code
const DOES={set:'💾 Save data',http:'🌐 HTTP request',forward:'↪ Forward their message',pin:'📌 Pin this message',delete:'🗑 Delete their message',ban:'🚫 Ban them from a chat',stop:'⏹ Stop here'};
function actions_(a,single){
  const wrap=el('div','','rules'),list=a.do||[];
  if(!single)wrap.append(el('b','🧩 Actions'));
  list.forEach((d,i)=>{
    const rule=el('div','','rule act');if(!single)rule.append(el('b',DOES[d.type]));
    if(d.type==='set')rule.append(field('Name (English)',input(d.name,v=>d.name=v,{autocapitalize:'none',placeholder:'registered'})),field('Value',input(d.value,v=>d.value=v,{dir:'auto',placeholder:'yes, or {answer}'})));
    if(d.type==='http')rule.append(field('Method',select([['GET','GET (read)'],['POST','POST (send)']],d.method||'GET',v=>{d.method=v;draw()})),
      field('Address',input(d.url,v=>d.url=v,{type:'url',placeholder:'https://api.example.com/user/{id}'})),
      ...(d.method==='POST'?[field('Data to send (JSON)',input(d.body,v=>d.body=v,{placeholder:'{"email":"{email}"}'}))]:[]),
      field('Which part of the answer (empty = all)',input(d.path,v=>d.path=v,{placeholder:'data.price',autocapitalize:'none'})),
      field('Save the answer as',input(d.save||'response',v=>d.save=v,{autocapitalize:'none'})));
    if(d.type==='forward'||d.type==='ban')rule.append(field('Chat (@name or -100… ID). The bot must be an admin there.',input(d.chat,v=>d.chat=v,{autocapitalize:'none'})));
    if(!single)rule.append(button('Remove action',()=>{list.splice(i,1);if(!list.length)delete a.do;touch();draw()}));
    wrap.append(rule);
  });
  if(!single&&list.length<8)wrap.append(select([['','+ Add an action'],...Object.entries(DOES)],'',v=>{if(v){(a.do=list).push({type:v,...(v==='http'?{method:'GET',url:'https://',save:'response'}:v==='set'?{name:'',value:''}:{})});draw()}}));
  return wrap;
}

function prepare(){
  cfg.menus=cfg.menus||{};cfg.triggers=cfg.triggers||[];
  if(!cfg.pos?.v2)cfg.pos={v2:[0,0]};  // places from the old one-big-map layout are dropped
  Object.values(cfg.actions).forEach(a=>(a.rules||[]).forEach(r=>{if(!r.tests){r.tests=[{value:r.value,op:r.op,num:r.num}];delete r.value;delete r.op;delete r.num}}));
  if(cfg.menu&&!cfg.actions[cfg.start])cfg.start=Object.keys(cfg.actions)[0]||newMessage('Welcome','Hello {name} 👋\nPick a button below.');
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
  const target=cfg.actions[b.go];
  if(target)box_.append(field('Menu it opens',select([['','Keep the current menu'],...menuNames(),['+','➕ A new menu']],target.menu||'',v=>{
    if(v==='+')v=addMenu();if(v){target.menu=v;menuView=v}else delete target.menu;draw()})));
  if(HINTS[kind])box_.append(field(HINTS[kind][0],input(b[kind],v=>b[kind]=v,{placeholder:HINTS[kind][1],dir:'auto'})));
  const tools=el('div','','moves');
  tools.append(button('←',()=>side(-1)),button('→',()=>side(1)),button('↑',()=>vertical(-1)),button('↓',()=>vertical(1)));
  const acts=el('div','','row');
  acts.append(button('⧉ Copy',()=>{
    let label=b.text,n=2;if(!inline)while(rows.flat().some(x=>x.text===label))label=b.text+' '+n++;
    picked={...b,text:label};if(rows[r].length<(inline?4:3))rows[r].splice(i+1,0,picked);else rows.splice(r+1,0,[picked]);change()}),
    button('🗑 Delete',()=>{rows[r].splice(i,1);picked=null;change()},'danger'),button('✓ Done',()=>{picked=null;draw()},'go'));
  if(inline&&cfg.actions[b.go]&&tab!=='flow')box_.append(button('Edit its reply ➜',()=>{picked=null;goTo(b.go,b.text)}));
  box_.append(tools,acts);
  return box_;
}

// if / else-if / else, with AND / OR groups
const PRESETS={var:{op:'=',name:'',num:''},answer:{op:'has',num:''},text:{op:'has',num:''},id:{op:'=',num:''},member:{op:'yes',name:'@'},admin:{op:'yes',name:''},date:{op:'between'},
  registered:{value:'var',op:'set',name:'registered',num:''},response:{value:'var',op:'has',name:'response',num:''}};
const KIND_NAMES=[['answer','The typed answer'],['text','The message (keyword)'],['var','A saved answer / variable'],['registered','Completed registration'],['response','The HTTP response'],['id','User ID'],['admin','Is administrator'],['member','Joined a channel / group'],['date','Today’s date is between'],['invites','Invited friends'],['random','Random 1–100']];
const TEXT_OPS=[['=','is'],['!=','is not'],['has','contains'],['set','has any value'],['>=','≥'],['<=','≤'],['>','>'],['<','<']];
const NUM_OPS=[['>=','≥'],['<=','≤'],['>','>'],['<','<'],['=','='],['!=','≠']];
function testRow(list,i){
  const t=list[i],row=el('div','','check');
  if(t.tests){row.className='group';row.append(testList(t,1))}
  else{
    const k=t.value;
    row.append(select([...cfg.values.map(v=>[v.name,v.name]),...KIND_NAMES],k,v=>{
      list[i]={value:v,op:'>=',num:0,...PRESETS[v]};
      if(v==='registered'&&!Object.values(cfg.actions).some(a=>(a.do||[]).some(d=>d.name==='registered')))toast('Add a “Save data” action that sets registered where registration ends');
      draw()}));
    const line=el('div','','row');
    if(k==='member'||k==='admin')line.append(select([['yes','yes'],['no','no']],t.op,v=>t.op=v),
      input(t.name,v=>t.name=v,{placeholder:k==='admin'?'@group (empty = you, the panel owner)':'@channel or -100… ID',autocapitalize:'none'}));
    else if(k==='date')line.append(input(t.name,v=>t.name=v,{type:'date'}),el('span','to'),input(t.num,v=>t.num=v,{type:'date'}));
    else if(['answer','text','var','id'].includes(k)){
      if(k==='var')line.append(input(t.name,v=>t.name=v,{placeholder:'name, e.g. plan',autocapitalize:'none'}));
      line.append(select(k==='id'?[['=','is'],['!=','is not']]:TEXT_OPS,t.op,v=>{t.op=v;draw()}));
      if(t.op!=='set')line.append(input(t.num,v=>t.num=v,{dir:'auto',placeholder:k==='id'?'123456789':'value'}));
    }else line.append(select(NUM_OPS,t.op,v=>t.op=v),input(t.num,v=>t.num=v,{type:'number',step:'any'}));
    row.append(line);
  }
  row.append(button('✕ Remove check',()=>{list.splice(i,1);touch();draw()},'mini'));
  return row;
}
function testList(group,depth){
  const wrap=el('div','','tests');
  if(group.tests.length>1)wrap.append(select([['','ALL must be true (AND)'],['1','ANY can be true (OR)']],group.any?'1':'',v=>{group.any=!!v;draw()}));
  group.tests.forEach((t,i)=>wrap.append(testRow(group.tests,i)));
  const more=el('div','','row');
  const first=()=>({value:cfg.values[0]?.name||'answer',...(cfg.values.length?{op:'>=',num:10}:PRESETS.answer)});
  if(group.tests.length<8)more.append(button('+ Check',()=>{group.tests.push(first());touch();draw()},'plus'));
  if(depth<1&&group.tests.length<8)more.append(button('+ Group',()=>{group.tests.push({any:true,tests:[first()]});touch();draw()},'plus'));
  wrap.append(more);return wrap;
}
const said=t=>t.tests?'('+t.tests.map(said).join(t.any?' or ':' and ')+')':t.value==='var'?`${t.name} ${t.op} ${t.num||''}`:
  t.value==='member'||t.value==='admin'?`${t.value}: ${t.op} ${t.name}`:t.value==='date'?`${t.name}…${t.num}`:`${t.value} ${t.op} ${t.num??''}`;
function conditions(a,self=here){
  const wrap=el('div','','rules'),rules=a.rules||[];
  wrap.append(el('b','🔀 Conditions'));
  if(!rules.length)wrap.append(el('p','Send people to another block depending on answers, coins, membership, date and more.','dim'));
  rules.forEach((r,n)=>{
    const rule=el('div','','rule'),row=el('div','','row');
    if(cfg.actions[r.go]&&tab!=='flow')row.append(button('Edit that block ➜',()=>{picked=null;goTo(r.go,cfg.actions[r.go].name)}));
    row.append(button('Remove condition',()=>{rules.splice(n,1);if(!rules.length)delete a.rules;touch();draw()}));
    rule.append(el('b',n?'ELSE IF':'IF'),testList(r,0),field('THEN run',choose(r.go,v=>r.go=v,a.type?'Nothing (stop)':'Choose a block',self)),row);
    wrap.append(rule);
  });
  wrap.append(button(rules.length?'+ Else if':'+ Add a condition',()=>{
    (a.rules=rules).push({tests:[{value:cfg.values[0]?.name||'answer',...(cfg.values.length?{op:'>=',num:10}:PRESETS.answer)}],go:''});touch();draw()},'plus'));
  if(rules.length||a.else)wrap.append(field('OTHERWISE (NO)',choose(a.else,v=>{if(v)a.else=v;else delete a.else},a.type?'Nothing (stop)':'Send this block’s own message',self)));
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
  const seen_=preview(a);
  text.oninput=()=>{a.text=text.value;touch();grow();seen_.show()};
  bubble.append(attach(a.media,m=>{if(m)a.media=m;else delete a.media;touch();draw()}),text);
  const wrap=(before,after)=>{const [s,e]=[text.selectionStart,text.selectionEnd];text.setRangeText(before+text.value.slice(s,e)+after,s,e,'end');text.oninput();text.focus()};
  const tools=el('div','','tg-tools');
  [['B','b'],['I','i'],['U','u']].forEach(([label,tag])=>tools.append(button(label,()=>wrap(`<${tag}>`,`</${tag}>`))));
  ['name','link','invites',...cfg.values.map(v=>v.name)].forEach(v=>tools.append(button('+'+v,()=>wrap(`{${v}}`,''))));
  if(a.type&&!['send','media','ask'].includes(a.type)){
    talk.append(el('div',pressed,'tg-me'),el('p',`This starts with a “${look(a)[1]}” block.`,'tg-note'),button('🧱 Open its workflow',()=>showBlock(()=>{sel='a:'+here},here),'go'));
  }else talk.append(el('div',pressed,'tg-me'),bubble,keys(a.buttons,true),tools,seen_);
  requestAnimationFrame(grow);

  const c=a.change||(a.change={value:'',op:'+',num:1}),more=el('details','','tg-more'),math=el('div','','row');
  more.open=extraOpen;more.ontoggle=()=>extraOpen=more.open;
  math.append(select([['','No math'],...cfg.values.map(v=>[v.name,v.name])],c.value,v=>c.value=v),
    select([['+','+ add'],['-','− take'],['*','× multiply'],['/','÷ divide'],['=','= set to']],c.op,v=>c.op=v),input(c.num,v=>c.num=v,{type:'number',step:'any'}));
  more.append(el('summary','⚙️ Math and timer for this message'),math,
    el('p',cfg.values.length?'“Take” stops with a warning when the person does not have enough.':'Add coins or points under Values first.','dim'),
    field('Hours before the same person can use it again (0 = no limit)',input(a.wait,v=>a.wait=v,{type:'number',min:0,step:'any'})));
  if(here!==cfg.start)more.append(button('Delete this message',()=>{removeMessage(here);here=null;picked=null;touch();draw()},'danger'));
  if(a.type)talk.append(button('🧱 Open its workflow',()=>showBlock(()=>{sel='a:'+here},here)));
  else talk.append(actions_(a),after(a,here),conditions(a),more);

  const bar=el('div','','tg-bar');bar.append(el('span','☺'),el('em','Message'),el('span','📎'),el('span','🎤'));
  if(!cfg.menus[menuView])menuView='main';
  const chips=el('div','','menus');
  menuNames().forEach(([k,name])=>chips.append(button(name,()=>{menuView=k;picked=null;draw()},menuView===k?'on':'')));
  chips.append(button('+ New menu',()=>{menuView=addMenu();picked=null;draw()},'plus'));
  phone.append(head,talk,bar,chips,keys(rowsOf(menuView),false));
  return phone;
}

// the Workflow is unfinished: everyone else sees this message, admins type their password
function locked(body){
  body.append(box(el('h3','🔒 Workflow is closed for now'),el('p','This section is still being built. Only admins can open it. You can set up your bot in the Chat tab.','dim'),
    button('I am an admin',askPassword,'go')));
  if(!view.hidden)askPassword();  // the first tap on the side menu only opens the menu
}
function askPassword(){
  if(document.querySelector('dialog.lock'))return;
  const d=el('dialog','','lock'),pass=node('input','','',{type:'password',placeholder:'Admin password',autocomplete:'off',autocapitalize:'none'});
  const close=()=>{d.close();d.remove()};
  const wrong=el('p','','tg-error');wrong.hidden=true;
  const enter=async()=>{
    const r=await fetch('/api/builder/unlock',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password:pass.value})});
    if(r.ok){dev=true;close();draw();toast('Workflow unlocked');return}
    wrong.textContent=(await r.json().catch(()=>({}))).error||'Server error';wrong.hidden=false;pass.select();
  };
  pass.onkeydown=e=>{if(e.key==='Enter')enter()};
  const row=el('div','','row');
  row.append(button('Unlock',enter,'go'),button('Go back',()=>{close();tab='chat';draw()}));
  d.append(el('h3','🔒 Workflow is closed for now'),el('p','This section is still being built and is not open to users yet. Admins can enter their password to test it.','dim'),pass,wrong,row);
  d.addEventListener('cancel',()=>d.remove());
  document.body.append(d);d.showModal();
}

function draw(){
  const body=$('b-body');
  const old=body.querySelector('.flow'),scrolled=old&&[old.scrollLeft,old.scrollTop];
  body.classList.toggle('big',big&&(tab==='chat'||(tab==='flow'&&dev))&&!!cfg);
  body.replaceChildren();
  all('#b-tabs button').forEach(b=>b.classList.toggle('on',b.dataset.b===tab));
  if(!cfg){body.append(box(el('p','Add a bot on the Bots page first.','dim')));return}
  $('b-on').checked=cfg.on;
  if(tab==='flow'&&!dev){
    locked(body);
  }else if(tab==='flow'){
    prepare();flow(body,scrolled);
    body.append(button('🔒 Lock the Workflow again',async()=>{if(await api('/api/builder/unlock',{lock:true})){dev=false;openFlow=null;big=false;draw()}},'mini'));
  }else if(tab==='chat'){
    prepare();
    const jump=select(Object.entries(cfg.actions).map(([k,a])=>[k,k===cfg.start?'/start':a.name]),here,()=>{});
    jump.onchange=()=>{picked=null;goTo(jump.value,cfg.actions[jump.value].name)};
    const bar=el('div','','bigbar');
    bar.append(button(big?'✕ Close':'⛶ Full screen',()=>{big=!big;draw()}),button('🚀 Publish',()=>$('b-save').click(),'go'));
    body.append(bar,field('Message you are editing',jump),chat());
  }else if(tab==='test'){
    prepare();studio(body);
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
        cfg.menu.push([{text:'🏆 Invite friends',go:key}]);here=key;pressed='🏆 Invite friends';tab='chat';touch();draw();toast('Added. Press Publish when ready.');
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
  if(!keep){here=null;history=[];pressed='/start';sel=null;openFlow=null;adding=null;menuView='main';multi.clear();found='';restart()}
  cfg=null;picked=null;dirty=false;saveNote='';unpublished=false;clearTimeout(timer_);editing=$('b-bot').value;
  if(editing){const d=await fetchBot();if(d){cfg=d.config;cfg.triggers=cfg.triggers||[];users=d.users;total=d.total;sent=d.sending;dev=d.dev;unpublished=d.draft;hook=d.hook;botName=$('b-bot').selectedOptions[0].text}}
  status();draw();
}
async function show(){
  await saveDraft();
  const list=await api('/api/bots');if(!list)return;
  const old=$('b-bot').value;
  $('b-bot').replaceChildren(...list.map(b=>new Option(b.name,b.id)));
  if(list.some(b=>b.id===old))$('b-bot').value=old;
  if(!dirty||$('b-bot').value!==old)load();
}
[['flow','Workflow'],['chat','Chat'],['test','Test'],['grow','Grow'],['cast','Broadcast'],['commands','Commands'],['values','Values'],['people','People']].forEach(([k,t])=>{
  const b=button(t,async()=>{tab=k;picked=null;if((k==='people'||k==='cast')&&cfg)await fetchUsers();draw();if(k==='cast'&&sent?.running)watch()});b.dataset.b=k;$('b-tabs').append(b)});
$('b-bot').onchange=async()=>{await saveDraft();load()};
$('b-discard').onclick=async()=>{
  const b=$('b-discard');
  if(!b.textContent.startsWith('Confirm')){b.textContent='Confirm: throw the draft away';setTimeout(()=>b.textContent='↩ Discard changes',5000);return}
  b.textContent='↩ Discard changes';clearTimeout(timer_);dirty=false;await saving;
  if(await api('/api/builder',{bot:editing,kind:'discard'})){toast('Back to the published setup');await load(true)}
};
$('b-on').onchange=()=>{if(cfg){cfg.on=$('b-on').checked;touch()}};
$('b-save').onclick=async()=>{
  if(!cfg)return;
  clearTimeout(timer_);dirty=false;await saving;
  if(await api('/api/builder',{bot:editing,config:cfg})){toast(cfg.on?'Published. Send /start to your bot.':'Published. Tick “Reply to people” and publish again to go live.');await load(true)}
  else touch();
};
$('b-example').onclick=()=>{
  if(!cfg)return;
  const b=$('b-example');
  if((dirty||cfg.menu.length||Object.keys(cfg.actions).length>1)&&!b.textContent.startsWith('Confirm')){b.textContent='Confirm: replace my setup';setTimeout(()=>b.textContent='Load an example',5000);return}
  b.textContent='Load an example';
  const msg=(name,text,more)=>({name,text,buttons:[],wait:0,...more});
  cfg={on:cfg.on,invite:{value:'coins',reward:5},join:cfg.join,start:'welcome',values:[{name:'coins',start:10}],pos:{v2:[0,0]},triggers:[{id:'hello',type:'keyword',word:'hello',go:'welcome'}],
    actions:{welcome:msg('Welcome','Hello <b>{name}</b> 👋\nPick a button below.',{menu:'main'}),
      me:msg('My account','Your ID: {id}\nCoins: {coins}'),
      bonus:msg('Daily bonus','🎁 +5 coins. You now have {coins}.',{wait:24,change:{value:'coins',op:'+',num:5}}),
      shop:msg('Buy new item','What would you like?',{menu:'shop'}),
      hat:msg('Buy hat','Where should we send your hat?',{ask:{save:'address',go:'pay'}}),
      pay:msg('Check coins','You need 10 coins.',{rules:[{value:'coins',op:'>=',num:10,go:'done'}]}),
      done:msg('Order done','✅ Ordered! It goes to: {address}\nCoins left: {coins}',{change:{value:'coins',op:'-',num:10},notify:'New hat order: {address}',menu:'main'}),
      back:msg('Back to main','Main menu 👇',{menu:'main'}),
      reg:msg('Ask name','What is your full name?',{ask:{save:'full_name',type:'text',go:'mail',cancel:true}}),
      mail:msg('Ask email','Your email address?',{ask:{save:'email',type:'email',go:'tel',cancel:true,retries:3}}),
      tel:msg('Ask phone','Share or type your phone number.',{ask:{save:'phone',type:'contact',go:'joined',cancel:true}}),
      joined:msg('Registration complete','✅ Thanks {full_name}!\nEmail: {email}\nPhone: {phone}',{do:[{type:'set',name:'registered',value:'yes'}],notify:'New registration: {full_name}, {email}',menu:'main'})},
    menu:[[{text:'🛒 Buy New Item',go:'shop',style:'success'}],[{text:'🎁 Daily bonus',go:'bonus'},{text:'👤 My account',go:'me'}]],
    menus:{shop:{name:'Shop',rows:[[{text:'🧢 Hat (10 coins)',go:'hat'}],[{text:'🔙 Back',go:'back'}]]}},
    commands:[{command:'account',desc:'My account',go:'me'},{command:'register',desc:'Register',go:'reg'}]};
  picked=here=sel=openFlow=null;menuView='main';history=[];multi.clear();restart();prepare();oldBlocks().forEach(split);touch();draw();toast('Example loaded. Try it in Test, then Publish.');
};

// ---------- the workflow canvas ----------
const phone_=innerWidth<600;
let sel=null,zoom=phone_?.75:1;
const W=160,H=66,COLOURS={trigger:'#818cf8',start:'#3b82f6',command:'#22d3ee',menu:'#c084fc',message:'#34d399',ask:'#fbbf24',if:'#fb923c',end:'#f472b6'};
const short=(t,n=20)=>t.length>n?t.slice(0,n-1)+'…':t;
const TRIGGERS={keyword:['🔑','A word is sent'],any:['✉️','Any new message'],join:['👋','Someone joins'],leave:['🚪','Someone leaves'],schedule:['⏰','On a schedule'],webhook:['🪝','Webhook received']};
let mode=phone_?'steps':'map',selecting=false,found='';
const multi=new Set();
// give every node without a place one, row by row from the triggers down
function place(nodes,edges){
  const depth={},queue=nodes.filter(n=>n.id==='r').map(n=>n.id);
  queue.forEach(id=>depth[id]=0);
  for(let i=0;i<queue.length;i++)edges.filter(e=>e.from===queue[i]).forEach(e=>{if(!(e.to in depth)){depth[e.to]=depth[queue[i]]+1;queue.push(e.to)}});
  const last=Math.max(0,...Object.values(depth))+1,used={};
  const cols=phone_?2:4,rows={};
  nodes.forEach(n=>{const d=depth[n.id]??last;(rows[d]=rows[d]||[]).push(n)});
  let top=16;
  Object.keys(rows).sort((a,b)=>a-b).forEach(d=>{
    rows[d].forEach((n,i)=>{if(!cfg.pos[n.id])cfg.pos[n.id]=[16+(i%cols)*(W+24),top+Math.floor(i/cols)*(H+44)]});
    top+=Math.ceil(rows[d].length/cols)*(H+44)+34;
  });
}
const NS='http://www.w3.org/2000/svg';
const shape=(tag,attrs,text)=>{const e=document.createElementNS(NS,tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,v));if(text)e.textContent=text;return e};
const curve=(x1,y1,x2,y2)=>`M${x1} ${y1} C${x1} ${y1+50} ${x2} ${y2-50} ${x2} ${y2}`;

// ---------- one workflow for each command, button and trigger ----------
// Every workflow is its own chain of blocks, and every block does one thing.
const KINDS={
  send:['✉️','Send message','Messages','#34d399'],media:['🖼','Photo, video or file','Messages','#34d399'],ask:['❓','Ask a question','Messages','#fbbf24'],menu:['▦','Show a button menu','Messages','#c084fc'],
  if:['🔀','If / Else','Logic','#fb923c'],random:['🎲','Random split','Logic','#fb923c'],wait:['⏳','Wait','Logic','#94a3b8'],stop:['⏹','Stop','Logic','#f472b6'],
  set:['💾','Save data','Data','#22d3ee'],change:['🧮','Change coins or points','Data','#22d3ee'],http:['🌐','HTTP request','Data','#22d3ee'],
  notify:['🔔','Notify me','Actions','#f472b6'],forward:['↪','Forward their message','Actions','#60a5fa'],pin:['📌','Pin the last message','Actions','#60a5fa'],delete:['🗑','Delete their message','Actions','#60a5fa'],ban:['🚫','Ban them from a chat','Actions','#f87171']};
const DO_KINDS=['set','http','forward','pin','delete','ban','stop'];
let openFlow=null,adding=null,hunting='';

function blank(type){
  const a={type,name:'',text:'',buttons:[],wait:0};
  if(type==='send')a.text='Write your message';
  if(type==='ask'){let n=1;const used=Object.values(cfg.actions).map(x=>x.ask?.save);while(used.includes('answer_'+n))n++;
    a.text='Write your question';a.ask={save:'answer_'+n,type:'text',go:'',cancel:true}}
  if(type==='menu')a.menu='main';
  if(type==='if')a.rules=[{tests:[{value:'answer',...PRESETS.answer}],go:''}];
  if(type==='random')a.rules=[{tests:[{value:'random',op:'<=',num:50}],go:''}];
  if(type==='wait')a.delay=5;
  if(type==='change'){if(!cfg.values.length)cfg.values.push({name:'coins',start:0});a.change={value:cfg.values[0].name,op:'+',num:1}}
  if(DO_KINDS.includes(type))a.do=[{type,...(type==='http'?{method:'GET',url:'https://',save:'response'}:type==='set'?{name:'',value:''}:{})}];
  let n=1;const names=Object.values(cfg.actions).map(x=>x.name);while(names.includes(KINDS[type][1]+' '+n))n++;
  a.name=KINDS[type][1]+' '+n;
  const k=uid();cfg.actions[k]=a;return k;
}
const look=a=>KINDS[a.type]||['🧩','Old block with several actions','','#a1a1aa'];
function summary(a){
  if(a.type==='send'||a.type==='ask'||(a.type==='media'&&a.text))return short(a.text.replace(/\n/g,' '),50);
  if(a.type==='media')return a.media?.name||'Choose a file';
  if(a.type==='menu')return (menuNames().find(m=>m[0]===a.menu)||[])[1]||'';
  if(a.type==='if'||a.type==='random')return a.rules?.length?'if '+a.rules[0].tests.map(said).join(a.rules[0].any?' or ':' and '):'';
  if(a.type==='wait')return `${a.delay||0} seconds`;
  if(a.type==='change')return a.change?`${a.change.value} ${a.change.op} ${a.change.num}`:'';
  if(a.type==='set')return a.do?.[0].name?`${a.do[0].name} = ${a.do[0].value}`:'Choose what to save';
  if(a.type==='http')return short(a.do?.[0].url||'',40);
  if(a.type==='notify')return short(a.notify||'Write the note',40);
  if(a.type==='forward'||a.type==='ban')return a.do?.[0].chat||'Choose the chat';
  if(a.type)return '';
  return short(a.text.replace(/\n/g,' '),50)||a.name;
}

// the places where a block can continue
function outputs(k){
  const a=cfg.actions[k],out=[];
  const slot=(label,go,set,colour)=>out.push({label,go:cfg.actions[go]?go:'',set,colour});
  const branching=a.type==='if'||a.type==='random';
  (a.rules||[]).forEach((r,i)=>slot(a.type==='random'?`🎲 ${r.tests[0].num}% of the time`:`✅ If ${short(r.tests.map(said).join(r.any?' or ':' and '),34)}`,r.go,v=>r.go=v,COLOURS.if));
  if(branching||a.rules?.length||a.else)slot(a.type==='random'?'🎲 The other times':'❌ Otherwise',a.else,v=>{if(v)a.else=v;else delete a.else},COLOURS.if);
  if(branching)return out;
  const q=a.ask;
  if(q){
    slot('💬 When they answer',q.go,v=>q.go=v,COLOURS.ask);
    if(Number(q.retries)>0)slot('⚠ Too many wrong tries',q.fail,v=>q.fail=v,COLOURS.end);
    if(Number(q.timeout)>0)slot('⌛ Time is up',q.late,v=>q.late=v,COLOURS.end);
    if(q.cancel)slot('❌ Cancelled',q.cancelgo,v=>q.cancelgo=v,COLOURS.end);
  }else if(a.type!=='stop')slot('',a.next?.go,v=>{if(v)a.next={delay:a.next?.delay||0,go:v};else delete a.next},COLOURS.message);
  return out;
}
// every block a workflow reaches, in the order it runs
function reach(first){
  const seen=[],queue=cfg.actions[first]?[first]:[];
  while(queue.length){const k=queue.shift();if(seen.includes(k))continue;seen.push(k);outputs(k).forEach(o=>o.go&&queue.push(o.go))}
  return seen;
}

function flows(){
  const list=[{key:'start',icon:'▶',title:'/start',note:'Runs when someone starts the bot',group:'Commands',colour:COLOURS.start,get:()=>cfg.start,set:v=>cfg.start=v}];
  cfg.commands.forEach((c,i)=>list.push({key:'c:'+i,icon:'⌨',title:'/'+(c.command||'new command'),note:c.desc||'Command',group:'Commands',colour:COLOURS.command,command:c,get:()=>c.go,set:v=>c.go=v}));
  const button_=(key,b,group,note,rows)=>list.push({key,icon:'🔘',title:b.text||'Button',note,group,colour:COLOURS.menu,key_:b,rows,get:()=>b.go,set:v=>b.go=v});
  menuNames().forEach(([m,name])=>rowsOf(m).forEach((row,r)=>row.forEach((b,c)=>{if(b.go!==undefined)button_(`b:${m}:${r}:${c}`,b,'Menu buttons',name,rowsOf(m))})));
  Object.entries(cfg.actions).forEach(([k,a])=>a.buttons.forEach((row,r)=>row.forEach((b,c)=>{if(b.go!==undefined)button_(`i:${k}:${r}:${c}`,b,'Buttons under messages','Under “'+a.name+'”',a.buttons)})));
  cfg.triggers.forEach(t=>list.push({key:'t:'+t.id,icon:TRIGGERS[t.type][0],title:t.type==='keyword'?'“'+(t.word||'word')+'”':TRIGGERS[t.type][1],note:'Trigger',group:'Triggers',colour:COLOURS.trigger,trigger:t,get:()=>t.go,set:v=>t.go=v}));
  return list;
}
const current=()=>flows().find(f=>f.key===openFlow);
// show one workflow; positions come from where you dragged its blocks, else they are laid out afresh
function openIt(key){
  openFlow=key;sel=null;picked=null;adding=null;selecting=false;found='';multi.clear();tab='flow';
  if(current())graph().nodes.forEach(n=>{const own=cfg.pos['d:'+n.id.slice(2)];if(own&&n.id[0]==='a')cfg.pos[n.id]=[...own];else delete cfg.pos[n.id]});
  draw();
}

function graph(){
  const f=current();if(!f)return {nodes:[],edges:[]};
  const nodes=[{id:'r',icon:f.icon,title:f.title,note:'Start here',colour:f.colour}],edges=[],first=f.get();
  if(cfg.actions[first])edges.push({from:'r',to:'a:'+first,label:'',colour:f.colour});
  reach(first).forEach(k=>{
    const a=cfg.actions[k],[icon_,title,,colour]=look(a);
    nodes.push({id:'a:'+k,icon:icon_,title:a.type?title:a.name,note:a.note||summary(a)||title,colour});
    outputs(k).forEach(o=>o.go&&edges.push({from:'a:'+k,to:'a:'+o.go,label:o.label,colour:o.colour}));
  });
  return {nodes,edges};
}

// ---------- adding, copying and removing ----------
// the empty place at the end of a chain that starts at the selected block, or at the top
function endOf(from){
  const f=current();
  let at={from:'r',i:0,go:f.get(),set:f.set};
  if(from?.startsWith('a:'))at={from,i:0,...outputs(from.slice(2))[0]};
  for(let n=0;n<60&&at.go;n++){const o=outputs(at.go)[0];if(!o)break;at={from:'a:'+at.go,i:0,...o}}
  return at;
}
const slotAt=(from,i)=>from==='r'?{go:current().get(),set:current().set}:outputs(from.slice(2))[i];
// put a block into a place; whatever was there carries on after it
function splice(slot,k){
  const old=slot.go;slot.set(k);
  const next=outputs(k)[0];
  if(old&&old!==k&&next&&!next.go)next.set(old);
}
function addBlock(type,where){
  if(Object.keys(cfg.actions).length>=100){toast('A bot can have up to 100 blocks');return}
  const at=where||(()=>{const e=endOf(sel);return {from:e.from,i:sel===e.from?e.i:0,end:e}})();
  const slot=at.end||slotAt(at.from,at.i);if(!slot){toast('That block has nothing after it');return}
  const k=blank(type);splice(slot,k);adding=null;sel='a:'+k;here=k;multi.clear();picked=null;touch();draw();
  $('b-body').querySelector('.fnode.on,.step.on')?.scrollIntoView({block:'nearest',inline:'nearest',behavior:'smooth'});
}
function palette(){
  const c=box(el('h3','➕ Add a block'),el('p','Each block does one thing.','dim'));c.classList.add('palette');
  [...new Set(Object.values(KINDS).map(v=>v[2]))].forEach(group=>{
    const grid=el('div','','grid');
    Object.entries(KINDS).filter(([,v])=>v[2]===group).forEach(([type,[icon_,title,,colour]])=>{
      const b=button(`${icon_} ${title}`,()=>addBlock(type,adding==='end'?null:adding));b.style.borderLeft='5px solid '+colour;grid.append(b)});
    c.append(el('b',group),grid);
  });
  c.append(button('Close',()=>{adding=null;draw()}));
  return c;
}
function removeBlock(k){
  if(!cfg.actions[k])return;
  const next=outputs(k).map(o=>o.go).find(go=>go&&go!==k)||'',to=go=>go===k?next:go;
  // join what came before to what came after
  if(cfg.start===k)cfg.start=next;
  [...cfg.commands,...cfg.triggers,...everyButton()].forEach(x=>{if(x.go===k)x.go=next});
  Object.entries(cfg.actions).forEach(([own,a])=>{if(own!==k)relink(a,go=>to(go)===own?'':to(go))});
  delete cfg.actions[k];delete cfg.pos['a:'+k];delete cfg.pos['d:'+k];
}

// turn a block that does many things into a chain with one thing each
function split(k){
  const a=cfg.actions[k];if(!a||a.type)return;
  const steps_=a.do||[],halt=steps_.some(d=>d.type==='stop'),pieces=[];
  const piece=(type,more)=>pieces.push({type,name:'',text:'',buttons:[],wait:0,...more});
  const branching=a.rules?.length||a.else;
  if(branching)piece('if',{rules:a.rules||[],...(a.else?{else:a.else}:{})});
  // with an “otherwise”, the block's own message could never be reached
  if(!a.else){
    if(a.change?.value)piece('change',{change:a.change});
    steps_.filter(d=>!['pin','stop'].includes(d.type)).forEach(d=>piece(d.type,{do:[d]}));
    const notify=a.notify&&['notify',{notify:a.notify}];
    if(a.ask&&!halt&&notify)piece(...notify);
    if(a.text||a.media||(a.ask&&!halt))piece(a.ask&&!halt?'ask':a.text?'send':'media',{text:a.text,buttons:a.buttons,...(a.media?{media:a.media}:{}),...(a.menu?{menu:a.menu}:{}),...(a.ask&&!halt?{ask:a.ask}:{})});
    else if(a.menu)piece('menu',{menu:a.menu});
    if(steps_.some(d=>d.type==='pin'))piece('pin',{do:[{type:'pin'}]});
    if(!(a.ask&&!halt)&&notify)piece(...notify);
    if(a.next?.delay>0&&!a.ask&&!halt)piece('wait',{delay:Number(a.next.delay)});
    if(halt)piece('stop',{do:[{type:'stop'}]});
  }
  if(!pieces.length)piece('send',{text:'Write your message'});
  if(Object.keys(cfg.actions).length+pieces.length-1>100){toast('A bot can have up to 100 blocks');return false}
  const keys=pieces.map((p,i)=>i?uid():k);
  // the block people already link to keeps the old name; the waiting time goes on the first thing that acts
  pieces.forEach((p,i)=>p.name=i?`${KINDS[p.type][1]} · ${a.name}`.slice(0,40):a.name);
  const acting=pieces.find(p=>p.type!=='if');if(acting)acting.wait=a.wait||0;
  if(a.note)pieces[0].note=a.note;
  pieces.forEach((p,i)=>{
    const after=keys[i+1],last=i===pieces.length-1;
    if(p.type==='if'){if(!last)p.else=after}
    else if(!p.ask){
      const go=last?(halt?'':a.next?.go):after;
      if(go)p.next={delay:0,go};
    }
    cfg.actions[keys[i]]=p;
  });
}
const oldBlocks=()=>Object.keys(cfg.actions).filter(k=>!cfg.actions[k].type);

// ---------- the list of workflows ----------
function flowList(body){
  const all_=flows(),used=new Set(all_.flatMap(f=>reach(f.get())));
  const fresh=(key,make)=>{make();touch();openIt(key())};
  const bar=el('div','','toolbar');
  bar.append(button('+ Command',()=>fresh(()=>'c:'+(cfg.commands.length-1),()=>cfg.commands.push({command:'',desc:'',go:''}))),
    button('+ Button',()=>{let at;fresh(()=>at,()=>{cfg.menu.push([{text:newName(),go:''}]);at=`b:main:${cfg.menu.length-1}:0`})}),
    button('+ Trigger',()=>{const id=uid();fresh(()=>'t:'+id,()=>cfg.triggers.push({id,type:'keyword',word:'',go:''}))}),
    button('🚀 Publish',()=>$('b-save').click(),'go'));
  body.append(el('p','Every command, button and trigger has its own workflow. Tap one to build it.','dim'),bar);
  if(oldBlocks().length){
    const c=box(el('b',`🧩 ${oldBlocks().length} block(s) do several things at once`),el('p','Split them so each block does one thing. Your bot keeps working the same way, and nothing changes for people until you publish.','dim'),
      button('✂ Split into single blocks',()=>{oldBlocks().forEach(split);touch();draw();toast('Done. Every block now does one thing.')},'go'));
    body.append(c);
  }
  const search=node('input','','',{type:'search',value:hunting,placeholder:'🔍 Find a command, button or block',dir:'auto',className:'find',oninput:e=>{hunting=e.target.value;filter()}});
  body.append(search);
  const cards=[];
  ['Commands','Menu buttons','Buttons under messages','Triggers'].forEach(group=>{
    const mine=all_.filter(f=>f.group===group);if(!mine.length)return;
    const sec=el('div','','steps flowlist');sec.append(el('h3',group));
    mine.forEach(f=>{
      const keys=reach(f.get()),card=el('button','','step flowcard');card.type='button';card.dataset.key=f.key;card.style.setProperty('--c',f.colour);card.onclick=()=>openIt(f.key);
      const chain=el('small',keys.length?keys.slice(0,6).map(k=>look(cfg.actions[k])[0]).join(' → ')+(keys.length>6?' …':'')+` · ${keys.length} block${keys.length>1?'s':''}`:'⚠ Empty, tap to add blocks');
      card.append(el('b',`${f.icon} ${f.title}`),el('small',f.note),chain);
      card.dataset.text=[f.title,f.note,...keys.flatMap(k=>[cfg.actions[k].name,cfg.actions[k].text,cfg.actions[k].note])].join(' ').toLowerCase();
      sec.append(card);cards.push(card);
    });
    body.append(sec);
  });
  const loose=Object.keys(cfg.actions).filter(k=>!used.has(k));
  if(loose.length){
    const c=box(el('b',`Unused blocks (${loose.length})`),el('p','No command, button or trigger reaches these.','dim'));
    loose.slice(0,20).forEach(k=>c.append(el('div',`${look(cfg.actions[k])[0]} ${cfg.actions[k].name}`,'item')));
    c.append(twice('🗑 Delete unused blocks',()=>{loose.forEach(removeBlock);touch();draw()}));
    body.append(c);
  }
  const filter=()=>cards.forEach(c=>c.hidden=!c.dataset.text.includes(hunting.trim().toLowerCase()));
  filter();
}

// ---------- settings of the start of a workflow ----------
function rootPanel(f){
  const out=el('div');
  const gone=fn=>{fn();openFlow=null;sel=null;cfg.pos={v2:[0,0],...Object.fromEntries(Object.entries(cfg.pos).filter(([k])=>k.startsWith('d:')))};touch();draw()};
  if(f.key==='start')out.append(el('h3','▶ /start'),el('p','These blocks run when someone starts the bot.','dim'));
  else if(f.command){
    const c=f.command;
    out.append(el('h3','⌨ Command'),field('Command (English, without /)',input(c.command,v=>c.command=v,{autocapitalize:'none'})),
      field('Description in the command list',input(c.desc,v=>c.desc=v,{dir:'auto'})),button('Delete command',()=>gone(()=>cfg.commands.splice(cfg.commands.indexOf(c),1)),'danger'));
  }else if(f.key_){
    const b=f.key_,colours=el('div','','colours');
    [['','Default'],['primary','Blue'],['success','Green'],['danger','Red']].forEach(([v,t])=>colours.append(button(t,()=>{if(v)b.style=v;else delete b.style;touch();draw()},'s-'+(v||'none')+((b.style||'')===v?' chosen':''))));
    out.append(el('h3','🔘 Button'),field('Button name',input(b.text,v=>b.text=v,{dir:'auto'})),field('Colour',colours),
      el('p','Move or arrange buttons in the Chat tab.','dim'),
      button('Delete button',()=>gone(()=>{const rows=f.rows,row=rows.find(r=>r.includes(b));row.splice(row.indexOf(b),1);if(!row.length)rows.splice(rows.indexOf(row),1)}),'danger'));
  }else{
    const t=f.trigger;
    out.append(el('h3','⚡ Trigger'),field('Runs when',select(Object.entries(TRIGGERS).map(([k,v])=>[k,v[0]+' '+v[1]]),t.type,v=>{t.type=v;draw()})));
    if(t.type==='keyword')out.append(field('The message contains',input(t.word,v=>t.word=v,{dir:'auto'})));
    if(t.type==='join'||t.type==='leave')out.append(el('p','Make the bot an admin of the group or channel. In a group the message is posted there; for a channel it goes to the person, only if they already started the bot.','dim'));
    if(t.type==='schedule')out.append(field('How often',select([['every','Every few minutes'],['at','Once a day']],t.at?'at':'every',v=>{if(v==='at'){t.at='09:00';delete t.every}else{delete t.at;t.every=60}draw()})),
      t.at?field('Time (the server’s clock)',input(t.at,v=>t.at=v,{type:'time'})):field('Minutes (5 or more)',input(t.every||60,v=>t.every=v,{type:'number',min:5})),
      el('p','Runs for everyone who started the bot.','dim'));
    if(t.type==='webhook'){
      const url=location.origin+hook;
      out.append(el('p','Another website or app calls this secret address with a POST request. Keep it private.','dim'),el('code',url,'hook'),
        button('📋 Copy address',()=>{navigator.clipboard?navigator.clipboard.writeText(url).then(()=>toast('Copied'),()=>toast('Press and hold the address to copy')):toast('Press and hold the address to copy')}),
        el('p','Optional JSON: {"user_id": 123, "text": "Paid"}. Without user_id it runs for everyone. Use {hook} in a message to show the text.','dim'));
    }
    out.append(button('Delete trigger',()=>gone(()=>cfg.triggers=cfg.triggers.filter(x=>x!==t)),'danger'));
  }
  const first=f.get();
  out.append(field('The first block',linkPick(cfg.actions[first]?first:'',v=>f.set(v))));
  return out;
}
// connect to a block that already exists
const linkPick=(value,set,self)=>select([['','Nothing'],...messages().slice(1).filter(([k])=>k!==self)],value||'',v=>{set(v);draw()});

// ---------- settings of one block: only what that block does ----------
function textField(a,label){
  const seen_=preview(a),text=node('textarea','','',{value:a.text,dir:'auto',rows:3,oninput:e=>{a.text=e.target.value;touch();seen_.show()}});
  const wrap=el('div','','rules');
  const insert_=v=>{text.setRangeText(`{${v}}`,text.selectionStart,text.selectionEnd,'end');text.oninput({target:text});text.focus()};
  const chips=el('div','','menus');['name','id',...cfg.values.map(v=>v.name)].forEach(v=>chips.append(button('+'+v,()=>insert_(v))));
  wrap.append(field(label,text),chips,seen_);return wrap;
}
const media_=a=>attach(a.media,m=>{if(m)a.media=m;else delete a.media;touch();draw()});
function blockPanel(k){
  const a=cfg.actions[k],out=el('div'),[icon_,title]=look(a),t=a.type;
  out.append(el('h3',`${icon_} ${title}`));
  if(!t){
    out.append(el('p','This block does several things. Split it to edit each on its own.','dim'),button('✂ Split into single blocks',()=>{split(k);touch();draw()},'go'),
      field('Text it sends',node('textarea','','',{value:a.text,dir:'auto',rows:3,oninput:e=>{a.text=e.target.value;touch()}})),actions_(a),after(a,k),conditions(a,k));
  }
  if(t==='send'||t==='media'){
    out.append(textField(a,t==='media'?'Caption (optional)':'Text it sends'),media_(a),el('b','Buttons under it'),keys(a.buttons,true));
    a.buttons.forEach((row,r)=>row.forEach((b,c)=>{if(b.go!==undefined)out.append(button(`🧱 Workflow of “${b.text}” ➜`,()=>openIt(`i:${k}:${r}:${c}`)))}));
  }
  if(t==='ask')out.append(textField(a,'The question'),media_(a),after(a,k));
  if(t==='send'||t==='media'||t==='ask')out.append(field('Keyboard under the chat',select([['','Keep the current menu'],...menuNames()],a.menu||'',v=>{if(v)a.menu=v;else delete a.menu;draw()})));
  if(t==='menu')out.append(field('Which menu',select([...menuNames(),['+','➕ A new menu']],a.menu||'main',v=>{a.menu=v==='+'?addMenu():v;menuView=a.menu;draw()})),
    el('p','Arrange its buttons in the Chat tab.','dim'));
  if(t==='if')out.append(conditions(a,k));
  if(t==='random'){const rule=a.rules[0].tests[0];out.append(field('Chance of the first path (%)',input(rule.num,v=>rule.num=v,{type:'number',min:1,max:99})))}
  if(t==='wait')out.append(field('Seconds (0 to 60)',input(a.delay,v=>a.delay=v,{type:'number',min:0,max:60})));
  if(t==='change'){
    const c=a.change||(a.change={value:cfg.values[0]?.name||'',op:'+',num:1}),row=el('div','','row');
    row.append(select(cfg.values.map(v=>[v.name,v.name]),c.value,v=>c.value=v),select([['+','+ add'],['-','− take'],['*','× multiply'],['/','÷ divide'],['=','= set to']],c.op,v=>c.op=v),input(c.num,v=>c.num=v,{type:'number',step:'any'}));
    out.append(row,el('p','“Take” stops here with a warning when the person does not have enough. Add more names in the Values tab.','dim'));
  }
  if(DO_KINDS.includes(t)&&t!=='pin'&&t!=='delete'&&t!=='stop')out.append(actions_(a,true));
  if(t==='notify')out.append(field('What the Admin-Bot tells you',input(a.notify,v=>a.notify=v,{placeholder:'New order: {answer}',dir:'auto'})));
  if(['send','media','ask','change'].includes(t)||a.wait>0)out.append(field('Hours before the same person can use it again (0 = no limit)',input(a.wait,v=>a.wait=v,{type:'number',min:0,step:'any'})));
  // where it goes next
  if(t&&t!=='if')outputs(k).forEach(o=>{if(t==='ask'||(t==='random'))return;out.append(field('Then',linkPick(o.go,o.set,k)))});
  out.append(field('Note to yourself',input(a.note,v=>a.note=v,{dir:'auto',placeholder:'What is this block for?'})));
  const row=el('div','','row');
  row.append(button('⧉ Duplicate',()=>duplicate(['a:'+k])),button('📋 Copy',()=>copy(['a:'+k])),
    button('🗑 Delete block',()=>{removeBlock(k);sel=here=null;picked=null;touch();draw()},'danger'));
  out.append(row);
  return out;
}
function inspector(){
  const panel=el('div','','phone inspect'),body=el('div','','tg-chat');panel.append(body);
  const k=sel?.slice(2);
  if(sel==='r')body.append(rootPanel(current()));
  else if(sel?.startsWith('a:')&&cfg.actions[k])body.append(blockPanel(k));
  else{sel=null;body.append(el('p','Tap a block to edit it. “+ Add block” puts a new one after the block you picked. Drag the dot under a block onto another one to connect them.','dim'))}
  return panel;
}

// join two nodes by dragging from the dot under one onto the other
function connect(from,to,at){
  let key=to?.startsWith('a:')?to.slice(2):null;
  if((to&&!key)||from==='a:'+key)return;
  // a block with several ways out fills the first empty one
  let slot;
  if(from==='r')slot={go:current().get(),set:current().set};
  else{const outs=outputs(from.slice(2));slot=outs.find(o=>!o.go)||outs[0]}
  if(!slot)return;
  if(!key){key=blank('send');cfg.pos['a:'+key]=cfg.pos['d:'+key]=[Math.max(0,Math.round(at[0]-W/2)),Math.max(0,Math.round(at[1]))];splice(slot,key);sel='a:'+key}
  else{slot.set(key);sel=from}
  if(sel.startsWith('a:'))here=sel.slice(2);touch();draw();
}

function canvas(){
  const {nodes,edges}=graph();place(nodes,edges);
  const view_=el('div','','flow'),sizer=el('div'),world=el('div','','world'),svg=shape('svg',{class:'wires'});
  const width=Math.max(...nodes.map(n=>cfg.pos[n.id][0]))+W+200,height=Math.max(...nodes.map(n=>cfg.pos[n.id][1]))+H+180;
  world.style.cssText=`width:${width}px;height:${height}px;transform:scale(${zoom})`;
  sizer.style.cssText=`width:${width*zoom}px;height:${height*zoom}px`;
  svg.setAttribute('width',width);svg.setAttribute('height',height);
  const wires=()=>{
    svg.replaceChildren();
    edges.forEach(e=>{
      const a=cfg.pos[e.from],b=cfg.pos[e.to];if(!a||!b)return;
      const x1=a[0]+W/2,y1=a[1]+H,x2=b[0]+W/2,y2=b[1];
      svg.append(shape('path',{d:curve(x1,y1,x2,y2),stroke:e.colour}),shape('circle',{cx:x2,cy:y2,r:4,fill:e.colour}));
      if(e.label)svg.append(shape('text',{x:x1+(x2-x1)*.6,y:y1+(y2-y1)*.6,fill:e.colour},short(e.label,18)));
    });
  };
  const point=ev=>{const r=world.getBoundingClientRect();return [(ev.clientX-r.left)/zoom,(ev.clientY-r.top)/zoom]};
  const drag=(target,ev,move,end)=>{
    ev.preventDefault();ev.stopPropagation();target.setPointerCapture(ev.pointerId);
    target.onpointermove=move;
    target.onpointerup=target.onpointercancel=e=>{target.onpointermove=target.onpointerup=target.onpointercancel=null;end(e)};
  };
  wires();world.append(svg);
  nodes.forEach(n=>{
    const card=el('div','','fnode'+(sel===n.id?' on':'')+(multi.has(n.id)?' multi':'')),head=el('b');
    card.dataset.id=n.id;card.style.cssText=`left:${cfg.pos[n.id][0]}px;top:${cfg.pos[n.id][1]}px;width:${W}px;height:${H}px;--c:${n.colour}`;
    head.append(el('i',n.icon),short(n.title,16));card.append(head,el('small',n.note));
    const port=el('span','','port');port.title='Drag to connect';card.append(port);
    card.onpointerdown=ev=>{
      const from=point(ev),group=multi.has(n.id)?[...multi].filter(id=>cfg.pos[id]):[n.id],was=Object.fromEntries(group.map(id=>[id,[...cfg.pos[id]]]));
      let moved=false;const add=ev.shiftKey||ev.ctrlKey||ev.metaKey||selecting;
      drag(card,ev,e=>{
        const now=point(e),dx=now[0]-from[0],dy=now[1]-from[1];
        if(!moved&&Math.hypot(dx,dy)<6)return;moved=true;
        const mx=Math.max(dx,-Math.min(...group.map(id=>was[id][0]))),my=Math.max(dy,-Math.min(...group.map(id=>was[id][1])));
        group.forEach(id=>{
          cfg.pos[id]=[Math.round(was[id][0]+mx),Math.round(was[id][1]+my)];
          const c=world.querySelector(`[data-id="${id}"]`);if(c){c.style.left=cfg.pos[id][0]+'px';c.style.top=cfg.pos[id][1]+'px'}});
        wires();
      },()=>{
        if(moved){group.forEach(id=>{if(id[0]==='a')cfg.pos['d:'+id.slice(2)]=[...cfg.pos[id]]});touch();draw();return}
        if(add&&n.id!=='r'){if(!multi.size&&sel!=='r'&&sel&&sel!==n.id)multi.add(sel);multi.has(n.id)?multi.delete(n.id):multi.add(n.id);sel=null;picked=null;draw();return}
        multi.clear();sel=n.id;picked=null;if(n.id.startsWith('a:'))here=n.id.slice(2);draw();
        $('b-body').querySelector('.inspect')?.scrollIntoView({block:'nearest',behavior:'smooth'});
      });
    };
    port.onpointerdown=ev=>{
      const line=shape('path',{class:'loose'});svg.append(line);
      const x=cfg.pos[n.id][0]+W/2,y=cfg.pos[n.id][1]+H;
      drag(port,ev,e=>{const p=point(e);line.setAttribute('d',curve(x,y,p[0],p[1]))},e=>{
        line.remove();
        const over=document.elementFromPoint(e.clientX,e.clientY),to=over?.closest('.fnode')?.dataset.id;
        const p=point(e);
        if(over&&view_.contains(over)&&to!==n.id&&Math.hypot(p[0]-x,p[1]-y)>25)connect(n.id,to,p);
      });
    };
    world.append(card);
  });
  sizer.append(world);view_.append(sizer);return view_;
}

// ---------- working with several blocks ----------
const chosen=()=>(multi.size?[...multi]:sel?[sel]:[]).filter(id=>id.startsWith('a:'));
const blocks=ids=>ids.filter(id=>id.startsWith('a:')&&cfg.actions[id.slice(2)]).map(id=>id.slice(2));
const clone=x=>JSON.parse(JSON.stringify(x));
let clip=null;
const clipboard=()=>{try{return JSON.parse(localStorage.getItem('builder-clip'))||clip}catch{return clip}};
function pack(ids){
  const keys=blocks(ids);
  return {actions:Object.fromEntries(keys.map(k=>[k,clone(cfg.actions[k])])),values:clone(cfg.values),
    pos:Object.fromEntries(keys.map(k=>[k,cfg.pos['a:'+k]||[16,16]]))};
}
function copy(ids){
  const data=pack(ids),n=Object.keys(data.actions).length;
  if(!n){toast('Choose one or more blocks first');return}
  clip=data;try{localStorage.setItem('builder-clip',JSON.stringify(data))}catch{}
  toast(`Copied ${n} block${n>1?'s':''}. You can paste into any bot.`);
}
// add copies of blocks; links inside the copied group stay between the copies
function insert(data,dx,dy){
  const old=Object.keys(data.actions),map=Object.fromEntries(old.map(k=>[k,uid()]));
  if(Object.keys(cfg.actions).length+old.length>100){toast('A bot can have up to 100 blocks');return}
  multi.clear();
  old.forEach(k=>{
    const a=clone(data.actions[k]);
    relink(a,go=>map[go]||'');
    if(a.menu&&a.menu!=='main'&&!cfg.menus[a.menu])delete a.menu;
    const uses=[a.change?.value,...(a.rules||[]).flatMap(r=>(r.tests||[]).map(t=>t.value))];
    data.values.forEach(v=>{if(uses.includes(v.name)&&!cfg.values.some(x=>x.name===v.name))cfg.values.push(clone(v))});
    if(Object.values(cfg.actions).some(x=>x.name===a.name))a.name+=' copy';
    cfg.actions[map[k]]=a;cfg.pos['a:'+map[k]]=[Math.max(0,data.pos[k][0]+dx),Math.max(0,data.pos[k][1]+dy)];
    multi.add('a:'+map[k]);
  });
  if(current()){
    const keys=old.map(k=>map[k]),target=new Set(keys.flatMap(k=>outputs(k).map(o=>o.go)));
    const first=keys.find(k=>!target.has(k))||keys[0];
    let at=sel&&sel!=='r'&&!keys.includes(sel.slice(2))&&cfg.actions[sel.slice(2)]?sel:null;
    const slot=endOf(at);if(slot?.set&&!keys.includes(slot.go))slot.set(first);
  }
  if(old.length===1){sel=[...multi][0];here=sel.slice(2);multi.clear()}else sel=null;
  picked=null;touch();draw();
}
function duplicate(ids){
  const keys=blocks(ids);
  if(!keys.length){toast('Choose a block to duplicate');return}
  // one block: the copy runs right after the original
  if(keys.length===1&&current()){
    if(Object.keys(cfg.actions).length>=100){toast('A bot can have up to 100 blocks');return}
    const from=outputs(keys[0]).length?'a:'+keys[0]:null,k=uid(),a=clone(cfg.actions[keys[0]]);
    relink(a,()=>'');a.name=(a.name+' copy').slice(0,40);cfg.actions[k]=a;
    if(from)splice(slotAt(from,0),k);
    sel='a:'+k;here=k;multi.clear();picked=null;touch();draw();return;
  }
  insert(pack(ids),36,36);
}
function paste(){
  const data=clipboard();if(!data){toast('Nothing copied yet');return}
  const f=$('b-body').querySelector('.flow'),xs=Object.values(data.pos);
  const at=f?[(f.scrollLeft+24)/zoom,(f.scrollTop+24)/zoom]:[24,24];
  const dx=Math.round(at[0]-Math.min(...xs.map(p=>p[0])));let dy=Math.round(at[1]-Math.min(...xs.map(p=>p[1])));
  while(xs.some(([x,y])=>Object.values(cfg.pos).some(p=>Math.abs(p[0]-x-dx)<W&&Math.abs(p[1]-y-dy)<H+16)))dy+=H+24;
  insert(data,dx,dy);
}
function branch(){
  const {edges}=graph(),queue=chosen();
  if(!queue.length){toast('Tap the first block of the section, then press this');return}
  for(let i=0;i<queue.length;i++)edges.forEach(e=>{if(e.from===queue[i]&&!queue.includes(e.to))queue.push(e.to)});
  multi.clear();queue.forEach(id=>multi.add(id));sel=null;picked=null;draw();toast(queue.length+' blocks selected');
}
function removeChosen(){
  const ids=chosen();if(!ids.length)return;
  ids.forEach(id=>removeBlock(id.slice(2)));
  multi.clear();sel=here=null;picked=null;touch();draw();
}
function twice(label,fn,cls){const b=button(label,()=>{if(b.textContent!=='Sure?'){b.textContent='Sure?';setTimeout(()=>b.textContent=label,3000);return}fn()},cls);return b}

// ---------- search, zoom, minimap ----------
const matches=()=>{
  const q=found.trim().toLowerCase();if(!q)return [];
  return graph().nodes.filter(n=>{const a=n.id[0]==='a'&&cfg.actions[n.id.slice(2)];return [n.title,a&&a.name,a&&a.text,a&&a.note].some(t=>t&&t.toLowerCase().includes(q))}).map(n=>n.id);
};
function mark(){
  const hits=new Set(matches());
  $('b-body').querySelectorAll('.fnode,.step').forEach(e=>{
    e.classList.toggle('faded',!!found.trim()&&!hits.has(e.dataset.id));e.classList.toggle('hit',hits.has(e.dataset.id))});
}
let nth=0;
function jump(){
  const hits=matches();if(!hits.length){toast('No block matches');return}
  const id=hits[nth++%hits.length];sel=id;multi.clear();picked=null;if(id[0]==='a')here=id.slice(2);draw();
  centre(id);
}
function centre(id){
  const f=$('b-body').querySelector('.flow'),p=cfg.pos[id];
  if(f&&p)f.scrollTo((p[0]+W/2)*zoom-f.clientWidth/2,(p[1]+H/2)*zoom-f.clientHeight/2);
  else $('b-body').querySelector(`.step[data-id="${id}"]`)?.scrollIntoView({block:'center'});
}
const setZoom=z=>{zoom=Math.min(1.6,Math.max(.2,z));draw()};
function fit(){
  const f=$('b-body').querySelector('.flow');if(!f)return;
  const p=graph().nodes.map(n=>cfg.pos[n.id]);
  setZoom(Math.min(f.clientWidth/(Math.max(...p.map(x=>x[0]))+W+16),f.clientHeight/(Math.max(...p.map(x=>x[1]))+H+30),1.2));
  $('b-body').querySelector('.flow').scrollTo(0,0);
}
function minimap(f){
  const {nodes}=graph(),map=shape('svg',{class:'minimap','aria-label':'Map of the whole workflow'});
  const w=Math.max(...nodes.map(n=>cfg.pos[n.id][0]))+W+16,h=Math.max(...nodes.map(n=>cfg.pos[n.id][1]))+H+30;
  map.setAttribute('viewBox',`0 0 ${w} ${h}`);
  nodes.forEach(n=>map.append(shape('rect',{x:cfg.pos[n.id][0],y:cfg.pos[n.id][1],width:W,height:H,rx:14,fill:n.colour})));
  const eye=shape('rect',{class:'eye'});map.append(eye);
  const see=()=>{eye.setAttribute('x',f.scrollLeft/zoom);eye.setAttribute('y',f.scrollTop/zoom);eye.setAttribute('width',Math.min(w,f.clientWidth/zoom));eye.setAttribute('height',Math.min(h,f.clientHeight/zoom))};
  f.addEventListener('scroll',see);requestAnimationFrame(see);
  const go=ev=>{const m=map.getScreenCTM().inverse(),p=new DOMPoint(ev.clientX,ev.clientY).matrixTransform(m);f.scrollTo(p.x*zoom-f.clientWidth/2,p.y*zoom-f.clientHeight/2)};
  map.onpointerdown=ev=>{ev.preventDefault();map.setPointerCapture(ev.pointerId);go(ev);map.onpointermove=go;map.onpointerup=map.onpointercancel=()=>map.onpointermove=null};
  return map;
}

// ---------- the step-by-step list, for small screens ----------
function steps(){
  const list=el('div','','steps tree'),f=current(),shown=new Set();
  const card=(id,icon_,title,sub,colour)=>{
    const c=el('div','','step'+(sel===id?' on':'')+(multi.has(id)?' multi':''));c.dataset.id=id;c.style.setProperty('--c',colour);
    const head=button('',()=>{
      if(selecting&&id!=='r'){multi.has(id)?multi.delete(id):multi.add(id);sel=null}else{sel=sel===id?null:id;multi.clear();if(sel&&id[0]==='a')here=id.slice(2)}
      picked=null;adding=null;draw();if(sel)centre(id);
    },'head');
    head.append(el('b',`${icon_} ${title}`),el('small',sub));c.append(head);
    if(sel===id)c.append(inspector());
    return c;
  };
  const plus=(into,from,i,label)=>{
    const mine=adding&&adding!=='end'&&adding.from===from&&adding.i===i;
    into.append(button(label,()=>{adding=mine?null:{from,i};draw()},label==='+'?'joint':'plus'));
    if(mine)into.append(palette());
  };
  const chain=(into,from,i,go)=>{
    if(!go){plus(into,from,i,'+ Add block');return}
    plus(into,from,i,'+');
    const a=cfg.actions[go];
    if(shown.has(go)){into.append(button(`↪ Goes to “${a.name}” above`,()=>{sel='a:'+go;here=go;draw();centre(sel)},'mini'));return}
    shown.add(go);
    const [icon_,title,,colour]=look(a);
    into.append(card('a:'+go,icon_,a.type?title:a.name,a.note||summary(a),colour));
    const outs=outputs(go),side=(o,n)=>{
      const branch_=el('div','','branch');branch_.style.borderColor=o.colour;
      branch_.append(el('small',o.label));chain(branch_,'a:'+go,n,o.go);into.append(branch_);
    };
    if(a.ask&&a.type){
      // the answer carries straight on; the other ways out only show once they lead somewhere
      const main=outs.findIndex(o=>o.set&&o.label.startsWith('💬'));
      outs.forEach((o,n)=>{if(n!==main&&o.go)side(o,n)});
      into.append(el('small',outs[main].label,'dim then'));chain(into,'a:'+go,main,outs[main].go);
    }else if(outs.length===1&&!outs[0].label)chain(into,'a:'+go,0,outs[0].go);
    else outs.forEach(side);
  };
  list.append(card('r',f.icon,f.title,'Start here',f.colour));
  chain(list,'r',0,cfg.actions[f.get()]?f.get():'');
  return list;
}

function flow(body,scrolled){
  body.append(box(el('b','🧪 Workflow is in beta'),el('p','This part is not fully finished yet and is still being updated. Some things may change or feel unorganized. Test your bot before you publish.','dim')));
  const f=current();
  if(!f){openFlow=null;flowList(body);return}
  const bar=el('div','','bigbar');
  const kind=el('div','','seg');
  kind.append(button('📋 Blocks',()=>{mode='steps';draw()},mode==='steps'?'on':''),button('🗺 Map',()=>{mode='map';adding=null;draw()},mode==='map'?'on':''));
  bar.append(button('← All',()=>{openFlow=null;sel=null;big=false;multi.clear();draw()}),kind,button(big?'✕ Close':'⛶ Full screen',()=>{big=!big;draw()}),button('🚀 Publish',()=>$('b-save').click(),'go'));
  const head=el('h2',`${f.icon} ${f.title}`,'flowname');
  const tools=el('div','','toolbar');
  tools.append(button('➕ Add block',()=>{adding=adding==='end'?null:'end';draw();$('b-body').querySelector('.palette')?.scrollIntoView({block:'nearest',behavior:'smooth'})},'go'),
    button(selecting?'✓ Selecting':'☑ Select',()=>{selecting=!selecting;if(selecting&&sel&&sel!=='r')multi.add(sel);else if(!selecting)multi.clear();sel=null;draw()},selecting?'go':''),
    button('⤵ Select branch',branch),button('⧉ Duplicate',()=>duplicate(chosen())),button('📋 Copy',()=>copy(chosen())),button('📥 Paste',paste),
    twice('🗑 Delete',removeChosen));
  const search=el('div','','row search'),box_=node('input','','',{type:'search',value:found,placeholder:'🔍 Find a block',dir:'auto',
    oninput:e=>{found=e.target.value;nth=0;mark()},onkeydown:e=>{if(e.key==='Enter'){e.preventDefault();jump();$('b-body').querySelector('.search input').focus()}}});
  search.append(box_,button('Next',jump));
  body.append(bar,head,tools,search);
  if(adding==='end')body.append(palette());
  if(multi.size)body.append(el('p',`${multi.size} selected.`,'dim'));
  if(mode==='steps'){body.append(steps());mark();return}
  const zoomer=el('div','','toolbar');
  zoomer.append(button('−',()=>setZoom(zoom-.15)),button(Math.round(zoom*100)+'%',()=>setZoom(1)),button('+',()=>setZoom(zoom+.15)),button('⤢ Fit',fit),
    button('Tidy up',()=>{graph().nodes.forEach(n=>{delete cfg.pos[n.id];delete cfg.pos['d:'+n.id.slice(2)]});touch();draw()}));
  const stage=el('div','','stage'),view_=canvas();
  stage.append(view_,minimap(view_));
  body.append(zoomer,stage,inspector(),el('p','Keyboard: Ctrl+C copy, Ctrl+V paste, Ctrl+D duplicate, Ctrl+A select all, Delete remove, arrows move, + − zoom, 0 fit, / search, Shift+click select more.','dim'));
  if(scrolled){view_.scrollLeft=scrolled[0];view_.scrollTop=scrolled[1]}
  mark();
}
document.addEventListener('keydown',e=>{
  if(view.hidden||!cfg||!dev||tab!=='flow'||!openFlow||e.target.closest('input,textarea,select'))return;
  const key=e.key.toLowerCase(),ctrl=e.ctrlKey||e.metaKey;
  const moves={arrowleft:[-10,0],arrowright:[10,0],arrowup:[0,-10],arrowdown:[0,10]};
  if(ctrl&&key==='c'&&blocks(chosen()).length)copy(chosen());
  else if(ctrl&&key==='v')paste();
  else if(ctrl&&key==='d')duplicate(chosen());
  else if(ctrl&&key==='a'){multi.clear();graph().nodes.forEach(n=>n.id!=='r'&&multi.add(n.id));sel=null;draw()}
  else if(ctrl&&key==='s')saveDraft();
  else if(ctrl)return;
  else if(key==='delete'||key==='backspace'){const n=chosen().length;if(!n||(n>1&&!confirm(`Delete ${n} blocks?`)))return;removeChosen()}
  else if(key==='escape'){multi.clear();sel=null;selecting=false;picked=null;draw()}
  else if(moves[key]&&mode==='map'&&chosen().length){chosen().forEach(id=>{const p=cfg.pos[id];if(p)cfg.pos[id]=[Math.max(0,p[0]+moves[key][0]),Math.max(0,p[1]+moves[key][1])]});touch();draw()}
  else if(key==='+'||key==='=')setZoom(zoom+.15);
  else if(key==='-')setZoom(zoom-.15);
  else if(key==='0')fit();
  else if(key==='/')$('b-body').querySelector('.search input')?.focus();
  else return;
  e.preventDefault();
});

// ---------- the test studio: a pretend chat with the unpublished setup ----------
let test;
function restart(){test={state:{user:null,member:true,admin:false},log:[],keys:null,trace:[],step:-1,busy:false,text:''}}
restart();
async function send_(event,label){
  if(test.busy)return;test.busy=true;const run=test;
  if(label)run.log.push({me:label});
  let d;
  try{d=await(await fetch('/api/builder',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({bot:editing,kind:'test',config:cfg,state:run.state,event})})).json()}
  catch{d={error:'The test could not reach the panel'}}
  run.busy=false;if(run!==test)return;
  if(d.error)run.log.push({error:d.error});
  else{
    run.state.user=d.state.user;run.trace=d.trace;run.step=-1;
    d.out.forEach(o=>{
      run.log.push(o);
      if(o.markup?.keyboard)run.keys=o.markup.keyboard;else if(o.markup?.remove_keyboard)run.keys=null;
    });
    if(!d.out.length)run.log.push({note:cfg.actions?'The bot sent nothing for this.':''});
  }
  if(tab==='test')draw();
}
function studio(body){
  const bar=el('div','','bigbar');
  bar.append(button('↻ Restart test',()=>{restart();draw()}),button('🚀 Publish',()=>$('b-save').click(),'go'));
  const phone=el('div','','phone studio'),head=el('div','','tg-head'),who=el('div');
  who.append(el('b',botName),el('small','Test chat. Nothing is sent to Telegram.'));head.append(el('i','🧪'),who);
  const talk=el('div','','tg-chat');
  if(!test.log.length)talk.append(el('p','Press /start to begin. You can test before publishing.','dim'));
  test.log.forEach(m=>{
    if(m.me)talk.append(el('div',m.me,'tg-me'));
    else if(m.error)talk.append(el('div','⚠ '+m.error,'tg-error'));
    else if(m.note)talk.append(el('div',m.note,'tg-note'));
    else{
      const bubble=el('div',(m.media?`📎 [${m.media}] `:'')+m.text,'tg-bot said');bubble.dir='auto';talk.append(bubble);
      if(m.markup?.inline_keyboard){
        const pad=el('div','','tg-inline');
        m.markup.inline_keyboard.forEach(row=>{const line=el('div','','kline');
          row.forEach(b=>line.append(button(b.text,()=>b.callback_data?send_({type:'tap',data:b.callback_data},'Tapped: '+b.text):
            toast(b.url?'Opens '+b.url:b.web_app?'Opens the mini app '+b.web_app.url:'Copies: '+(b.copy_text?.text||'')),`key s-${b.style||'none'}`)));
          pad.append(line)});
        talk.append(pad);
      }
    }
  });
  const reply=el('div','','tg-keys');
  (test.keys||[]).forEach(row=>{const line=el('div','','kline');
    row.forEach(b=>line.append(button(b.text,()=>send_(b.request_contact?{type:'contact'}:b.request_location?{type:'location'}:{type:'text',text:b.text},
      b.request_contact?'📱 Shared contact':b.request_location?'📍 Shared location':b.text),`key s-${b.style||'none'}`)));
    reply.append(line)});
  const chips=el('div','','menus');
  ['start',...cfg.commands.map(c=>c.command).filter(Boolean)].forEach(c=>chips.append(button('/'+c,()=>send_({type:'text',text:'/'+c},'/'+c))));
  const line=el('div','','row say'),field_=node('input','','',{value:test.text,placeholder:'Message',dir:'auto',oninput:e=>test.text=e.target.value});
  const go=()=>{const text=test.text.trim();if(!text)return;test.text='';send_({type:'text',text},text)};
  field_.onkeydown=e=>{if(e.key==='Enter')go()};
  line.append(button('📎',()=>send_({type:'file'},'📎 Sent a file')),field_,button('➤',go,'go'));
  phone.append(head,talk,chips,line);if(test.keys)phone.append(reply);

  const who_=el('div','','card');
  who_.append(el('h3','🎭 Pretend person'),
    check_('Has joined the channels and groups',test.state.member,on=>test.state.member=on),
    check_('Is an administrator',test.state.admin,on=>test.state.admin=on),
    field('Run one block directly',select([['','Choose a block'],...messages().slice(1)],'',v=>{if(v)send_({type:'run',key:v},'▶ Run “'+cfg.actions[v].name+'”')})));

  const vars=el('div','','card'),u=test.state.user;
  vars.append(el('h3','🧮 Variables'));
  if(!u)vars.append(el('p','They appear after the first message.','dim'));
  else{
    const row=(name,value,set)=>{const l=el('div','','row var');l.append(el('span',name),node('input','','',{value,dir:'auto',onchange:e=>set(e.target.value)}));vars.append(l)};
    Object.entries(u.values).forEach(([k,v])=>row(k,v,x=>u.values[k]=Number(x)||0));
    Object.entries(u.answers||{}).forEach(([k,v])=>row(k,v,x=>u.answers[k]=x));
    row('invites',u.invites||0,x=>u.invites=Number(x)||0);
    vars.append(el('p',`Menu: ${menuNames().find(m=>m[0]===(u.menu||'main'))?.[1]||u.menu}${u.asking?` · waiting for “${u.asking.save}”`:''}`,'dim'));
  }

  const path=el('div','','card');
  path.append(el('h3','🔍 Execution path'));
  const name=k=>cfg.actions[k]?.name||k;
  if(!test.trace.length)path.append(el('p','Shows which blocks ran for your last message, and why.','dim'));
  test.trace.forEach((t,i)=>{if(test.step>=0&&i>test.step)return;path.append(el('div',`${i+1}. ${name(t.key)} — ${t.note}`,'trace'+(i===test.step?' now':'')+(t.note.startsWith('⚠')?' bad-':'')))});
  if(test.trace.length){
    const row=el('div','','row');
    row.append(button(test.step<0?'⏯ Step by step':'◀ Back',()=>{test.step=test.step<0?0:Math.max(0,test.step-1);draw()}));
    if(test.step>=0)row.append(button('Next ▶',()=>{test.step=Math.min(test.trace.length-1,test.step+1);draw()}),button('Show all',()=>{test.step=-1;draw()}));
    row.append(button('🗺 Show on map',()=>{
      multi.clear();(test.step<0?test.trace:[test.trace[test.step]]).forEach(t=>{if(cfg.actions[t.key])multi.add('a:'+t.key)});
      showBlock(t_=>{mode='map';(test.step<0?test.trace:[test.trace[test.step]]).forEach(t=>{if(cfg.actions[t.key])multi.add('a:'+t.key)})},test.trace[Math.max(0,test.step)].key);
    }),button('Open block',()=>{const t=test.trace[test.step<0?test.trace.length-1:test.step];if(!cfg.actions[t.key])return;showBlock(()=>{sel='a:'+t.key;here=t.key},t.key)}));
    path.append(row);
    const t=test.trace[test.step];
    if(t&&cfg.actions[t.key])path.append(preview(cfg.actions[t.key]));
  }
  body.append(bar,phone,path,vars,who_);
  requestAnimationFrame(()=>talk.scrollTop=talk.scrollHeight);
}
function check_(label,on,set){const l=el('label'),c=node('input','','',{type:'checkbox',checked:on,onchange:()=>set(c.checked)});l.append(c,' '+label);return l}
document.querySelector('[data-page=builder]').addEventListener('click',show);
window.openBuilder=async(id,part='flow')=>{openPage('builder');await show();$('b-bot').value=id;tab=part;await load()};
new MutationObserver(()=>{if(view.hidden&&big){big=false;draw()}}).observe(view,{attributeFilter:['hidden']});
})();
