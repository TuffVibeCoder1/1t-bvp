const card=(panel,html)=>{const c=el('div','','card');c.dataset.panel=panel;c.hidden=true;c.innerHTML=html;$('out').before(c);return c};
const tabs=document.querySelector('.tabs');
[['media','🎵 Media & audio'],['poll','🗳 Polls'],['plan','🗓 Schedule']].forEach(([n,t])=>{const b=el('button',t);b.dataset.tab=n;b.onclick=()=>{pick('tab','panel',n);$('out').replaceChildren()};tabs.insertBefore(b,tabs.querySelector('[data-tab=auto]'))});
card('media','<h3>Photo, video or audio</h3><input type="file" id="file" accept="image/*,video/*,.mp3,.m4a,.ogg"><p class="dim">MP3 and M4A arrive as music, OGG (Opus) as a voice message. The caption uses the message and styles from the Post tab. Limit 50 MB.</p><button class="go" onclick="sendFile(\'file\')">Send now</button>');
card('poll','<h3>New poll</h3><div class="row"><input id="q" placeholder="Question"></div><p><textarea id="opts" placeholder="One answer per line"></textarea></p><button class="go" onclick="extra(\'poll\',{text:$(\'q\').value,options:$(\'opts\').value})">Send poll</button>');
card('plan','<h3>Schedule a post</h3><p class="dim">Write the message in the Post tab. Add audio here if you want it, and the message becomes its caption.</p><label class="field">Audio (optional)<input type="file" id="audio" accept=".mp3,.m4a,.ogg"></label><div class="row"><input type="datetime-local" id="at"><select id="every" aria-label="Repeat"><option value="0">Once</option><option value="3600">Every hour</option><option value="86400">Every day</option><option value="604800">Every week</option></select><button class="go" onclick="schedulePost()">Schedule</button></div><div id="queue"></div>');
const editor=el('div','','card');editor.hidden=true;
editor.innerHTML='<h3>Edit post</h3><textarea id="newtext"></textarea><button class="go" id="save">Save edit</button> <button id="close">Cancel</button>';
document.querySelector('.tg').after(editor);
let editing,doomed;
$('close').onclick=()=>editor.hidden=true;
$('save').onclick=async()=>{if(await extra('edit',{...editing,text:$('newtext').value}))editor.hidden=true};
$('chat').addEventListener('change',()=>editor.hidden=true);
$('bot').addEventListener('change',()=>editor.hidden=true);

async function extra(kind,more){
  const d=await api('/api/extra',{...chatBody(kind),...more});
  if(d){toast('Done');loadFeed();loadExtra()}
  return d;
}
async function upload(input,at){
  const data=new FormData();
  data.append('file',$(input).files[0]||'');data.append('bot',$('bot').value);data.append('chat',$('chat').value);data.append('caption',compose());
  if(at!==undefined){data.append('at',at);data.append('every',$('every').value)}
  toast('Uploading…');
  let d;
  try{d=await(await fetch('/api/media',{method:'POST',headers:{'X-Panel':'1'},body:data})).json()}
  catch{d={error:'Upload failed. The limit is 50 MB.'}}
  toast(d.error||(at===undefined?'Sent':'Scheduled'));
  if(!d.error){$(input).value='';loadFeed();loadExtra()}
}
const sendFile=input=>upload(input);
function schedulePost(){
  const at=new Date($('at').value).getTime()/1000;
  if(!at){toast('Pick a date and time');return}
  if($('audio').files[0])upload('audio',at);else extra('schedule',{text:compose(),at,every:$('every').value});
}
loadFeed=async function(){
  if(!$('chat').value){$('msgs').replaceChildren();return}
  const where={bot:$('bot').value,chat:$('chat').value},d=await api('/api/action',chatBody('posts'));if(!d)return;
  $('msgs').replaceChildren(...d.result.map(p=>{
    const b=el('div',p.text+(p.reactions?`\n❤ ${p.reactions}`:''),'bubble'),row=el('div','','row');
    row.classList.add('acts');
    const add=(t,fn)=>{const x=el('button',t,'mini');x.onclick=fn;row.append(x)};
    add('Edit',()=>{editing={...where,id:p.id};$('newtext').value=p.text.replace(/^\[(photo|video|audio|voice)\] /,'');editor.hidden=false});
    add('Pin',()=>extra('pin',{...where,id:p.id}));
    const key=where.chat+':'+p.id;
    add(doomed===key?'Confirm delete':'Delete',()=>{if(doomed===key)extra('delete',{...where,id:p.id});else{doomed=key;loadFeed()}});
    b.append(row);return b}));
};
const admin=el('div','','card');
admin.innerHTML='<h3>Admin-Bot</h3><p class="dim" id="astate"></p><p class="dim">Use a new bot. Press Start in its chat first, then enter your numeric Telegram user ID.</p><div class="row"><input id="atoken" type="password" placeholder="Admin-Bot token"><input id="aowner" inputmode="numeric" placeholder="Your user ID"><button class="go" onclick="extra(\'admin-save\',{token:$(\'atoken\').value,owner:$(\'aowner\').value})">Connect</button><button onclick="extra(\'admin-remove\')">Disconnect</button></div>';
const app_=el('div','','card');
app_.innerHTML='<h3>Open the panel inside Telegram</h3><p class="dim">Adds a Panel button to your Admin-Bot chat. It needs the HTTPS address of this panel. You still log in with your password.</p><label class="field">Panel address<input id="aurl" placeholder="https://panel.example.com" autocapitalize="none"></label><div class="row"><button class="go" onclick="extra(\'admin-url\',{url:$(\'aurl\').value})">Add the button</button><button onclick="$(\'aurl\').value=\'\';extra(\'admin-url\',{url:\'\'})">Remove it</button></div>';
document.querySelector('[data-sec=bot]').append(admin,app_);
async function loadExtra(){
  const d=await api('/api/extra');if(!d)return;
  $('astate').textContent=d.admin?'Connected':'Not connected';
  if(document.activeElement!==$('aurl'))$('aurl').value=d.url||(location.protocol==='https:'?location.origin:'');
  $('queue').replaceChildren(...d.schedule.map(j=>{const row=el('div',`${new Date(j.at*1000).toLocaleString()}${{3600:' (hourly)',86400:' (daily)',604800:' (weekly)'}[j.every]||''}: ${j.name?'🎵 '+j.name+' ':''}${j.text} `,'item'),x=el('button','Cancel');x.onclick=()=>extra('cancel',{id:j.id});row.append(x);return row}));
}
loadExtra();setInterval(loadExtra,15000);
