const card=(panel,html)=>{const c=el('div','','card');c.dataset.panel=panel;c.hidden=true;c.innerHTML=html;$('out').before(c);return c};
const tabs=document.querySelector('[data-tab]').parentNode;
[['media','Media'],['poll','Polls'],['plan','Schedule']].forEach(([n,t])=>{const b=el('button',t);b.dataset.tab=n;b.onclick=()=>{pick('tab','panel',n);$('out').replaceChildren()};tabs.append(b)});
card('media','<h3>Photo or video</h3><input type="file" id="file" accept="image/*,video/*"><p class="dim">The caption uses the message and styles from the Post tab.</p><button class="go" onclick="sendMedia()">Send file</button>');
card('poll','<h3>New poll</h3><div class="row"><input id="q" placeholder="Question"></div><p><textarea id="opts" placeholder="One answer per line"></textarea></p><button class="go" onclick="extra(\'poll\',{text:$(\'q\').value,options:$(\'opts\').value})">Send poll</button>');
card('plan','<h3>Schedule a post</h3><p class="dim">Write it in the Post tab, then pick a time.</p><div class="row"><input type="datetime-local" id="at"><button class="go" onclick="extra(\'schedule\',{text:compose(),at:new Date($(\'at\').value).getTime()/1000})">Schedule</button></div><div id="queue"></div>');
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
async function sendMedia(){
  const data=new FormData();
  data.append('file',$('file').files[0]||'');data.append('bot',$('bot').value);data.append('chat',$('chat').value);data.append('caption',compose());
  toast('Uploading…');
  const r=await fetch('/api/media',{method:'POST',headers:{'X-Panel':'1'},body:data});
  const d=await r.json().catch(()=>({error:'Upload failed. The limit is 50 MB.'}));
  toast(d.error||'Sent');loadFeed();
}
loadFeed=async function(){
  if(!$('chat').value){$('msgs').replaceChildren();return}
  const where={bot:$('bot').value,chat:$('chat').value},d=await api('/api/action',chatBody('posts'));if(!d)return;
  $('msgs').replaceChildren(...d.result.map(p=>{
    const b=el('div',p.text+(p.reactions?`\n❤ ${p.reactions}`:''),'bubble'),row=el('div','','row');
    const add=(t,fn)=>{const x=el('button',t);x.style.cssText='padding:.15rem .5rem;color:#333;background:#eee;font-size:12px';x.onclick=fn;row.append(x)};
    add('Edit',()=>{editing={...where,id:p.id};$('newtext').value=p.text.replace(/^\[(photo|video)\] /,'');editor.hidden=false});
    add('Pin',()=>extra('pin',{...where,id:p.id}));
    const key=where.chat+':'+p.id;
    add(doomed===key?'Confirm delete':'Delete',()=>{if(doomed===key)extra('delete',{...where,id:p.id});else{doomed=key;loadFeed()}});
    b.append(row);return b}));
};
const admin=el('div','','card');
admin.innerHTML='<h3>Admin-Bot</h3><p class="dim" id="astate"></p><p class="dim">Use a new bot. Press Start in its chat first, then enter your numeric Telegram user ID.</p><div class="row"><input id="atoken" type="password" placeholder="Admin-Bot token"><input id="aowner" inputmode="numeric" placeholder="Your user ID"><button class="go" onclick="extra(\'admin-save\',{token:$(\'atoken\').value,owner:$(\'aowner\').value})">Connect</button><button onclick="extra(\'admin-remove\')">Disconnect</button></div>';
document.querySelector('[data-view=settings]').append(admin);
async function loadExtra(){
  const d=await api('/api/extra');if(!d)return;
  $('astate').textContent=d.admin?'Connected':'Not connected';
  $('queue').replaceChildren(...d.schedule.map(j=>{const row=el('div',`${new Date(j.at*1000).toLocaleString()}: ${j.text} `,'item'),x=el('button','Cancel');x.onclick=()=>extra('cancel',{id:j.id});row.append(x);return row}));
}
loadExtra();setInterval(loadExtra,15000);
