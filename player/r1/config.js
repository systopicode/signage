"use strict";
const $ = id => document.getElementById(id);
let key = location.hash.slice(1), image, expiry, modes, trial;
const viaServer = document.body.hasAttribute("data-site");
history.replaceState(null, "", location.pathname);
const storageKey="fluxo.config:"+location.pathname;
function remember() {
  try {
    if(key) sessionStorage.setItem(storageKey,key);
    else sessionStorage.removeItem(storageKey);
  } catch {}
}
const local = location.port !== "18765" && location.search === "" && document.body.hasAttribute("data-local");
async function post(action, body="1") {
  const r = await fetch((viaServer?"./device-":"/")+action, {method:"POST", headers:{
    ...(viaServer ? {} : {Authorization:"Bearer "+key}),
    "Content-Type":"application/octet-stream"}, body, cache:"no-store", redirect:"error", signal:AbortSignal.timeout(12000)});
  if (!r.ok) throw Error(await r.text());
  if (action==="screenshot") return r.blob();
  return action==="certificate" ? r.text() : r.json();
}
function message(node,text,error=false) {
  node.textContent=text;
  node.className=error?"status-error":"status-good";
  node.hidden=!text;
}
function clearImage(){
  if (image) URL.revokeObjectURL(image);
  image=null;
  const preview=$("screenshot-image");
  if(preview){
    preview.removeAttribute("src");
    preview.hidden=true;
  }
}
function end(){
  clearTimeout(expiry);
  clearTimeout(trial);
  clearImage();
  key="";remember();
  document.activeElement?.blur();
  $("config")?.remove();
  message($("notice"),local?"Returning to playback…":"Signed out. Reopen PLAYER Config to sign in.");
}
window.addEventListener("pagehide", clearImage);
function rates(selected){
  const custom=$("resolution").value==="custom";
  $("custom").hidden=$("custom").disabled=!custom;
  $("rate").parentElement.hidden=custom;
  const values=modes[$("resolution").value] || [];
  $("rate").replaceChildren(...values.map(h=>new Option(h+" Hz",h)));
  if (!values.length) $("rate").add(new Option("Automatic","auto"));
  $("rate").disabled=!values.length;
  if (values.includes(selected)) $("rate").value=selected;
}
$("resolution").onchange=()=>rates();
function display(d) {
  const [size,hz]=(d?.mode||"").replace(/^fluxo-/,"").split("@");
  $("signal").textContent=d ? size.replace("x"," × ")+" · "+(d.rate||hz)+" Hz" : "Unavailable";
  $("signal").className="status-badge status-"+(d?"good":"warning");
  $("output").hidden=!d;
  $("trial").hidden=true;
  if (!d) return;
  modes=d.modes;
  $("resolution").replaceChildren(new Option("Automatic","auto"),...Object.keys(modes).map(v=>new Option(v.replace("x"," × "),v)));
  if(d.hdmi) $("resolution").add(new Option("Custom…","custom"));
  $("resolution").value=d.mode.startsWith("fluxo-")?"custom":size;
  [$("width").value,$("height").value]=size.split("x");
  $("hz").value=Number(hz);
  rates(hz);
  $("rotation").value=d.rotation;
}

bind($("enroll"),async()=>{
  clearImage();
  await post("enroll");
  return "Read the code on the PLAYER display. It expires in two minutes.";
});
function status(data) {
  if(data.managed) $("pair-player").hidden=true;
  $("take").disabled=$("enroll").disabled=!!data.pairing;
  const info=$("enroll").parentElement.querySelector("p[role=status]");
  if(data.pairing) {
    clearImage();
    message(info, data.playback.startsWith("Code expired") ? "Code expired. Checking for a final SERVER response." : "Enter the code in SERVER Config or the CMS within two minutes.");
    info.dataset.waiting="1";
  } else if(info.dataset.waiting) {
    delete info.dataset.waiting;
    message(info,data.managed?"PLAYER connected.":"Connection timed out. Request a new code.",!data.managed);
  }
  for(const id of ["uptime","memory","usb","temperature","storage","integrity"]) $(id).textContent=data[id]||"Unavailable";
  $("playback-state").textContent=data.playback||"Status unavailable";
  $("playback-state").className="status-badge status-"+(data.good?"good":"warning");
  const demo=data.playback==="Test pattern";
  document.querySelector('[data-action="demo"]').textContent=demo?"End demo":"Start demo";
}
function bind(node,fn) {
  const form=node.tagName==="FORM";
  const button=form?node.querySelector("button:not([type=button])"):node;
  node[form?"onsubmit":"onclick"]=async e=>{
    e.preventDefault();
    const out=(form?node:node.closest("section,.detail-body,#trial,main")).querySelector("p[role=status]") || $("notice");
    button.disabled=true;
    message(out,"");
    try {const result=await fn(); if(result) message(out,result);}
    catch(err){message(out,err.message||"Reopen PLAYER Config.",true);}
    finally {button.disabled=node.id==="usb-form" && $("instance").disabled;}
  };
}
if (local) {
  document.addEventListener("contextmenu", event => event.preventDefault(), true);
  $("keys").hidden=$("cancel").hidden=false;
  for (const n of [..."123456789","Clear","0","⌫"]) {
    const b=document.createElement("button");
    b.type="button";b.textContent=n;
    if(n==="⌫") b.setAttribute("aria-label","Delete last digit");
    b.onclick=()=>{const v=$("code").value;$("code").value=n==="Clear"?"":n==="⌫"?v.slice(0,-1):(v+n).slice(0,10);};
    $("keys").append(b);
  }
  $("cancel").onclick=()=>post("cancel").catch(()=>location.reload());
}
bind($("login"),async()=>{
  const code=$("code").value;
  $("code").value="";
  render(await post("login",code));
});
function render(data,admin=data.admin===true){
  key=viaServer?"open":data.session||key;
  remember();
  clearTimeout(expiry);
  expiry=setTimeout(end,1000*(data.remaining??(local&&!admin?180:600)));
  $("login").hidden=true;
  $("config").hidden=false;
  $("scroll").checked=data.scroll!==false;
  $("cursor").disabled=data.cursor===null;
  $("cursor").checked=data.cursor===true;
  if(data.cursor===null) $("feedback").textContent="Mouse pointer control unavailable.";
  if(data.host){
    for(const id of ["host","digest","filename","state"]) $(id).textContent=data[id];
    $("upload").hidden=false;$("missing").hidden=true;
  }

  $("identity").textContent="Device ID · "+data.player;
  $("name").textContent=data.label;
  status(data);
  $("admin-access").hidden=true;
  $("admin-toggle").textContent=admin?"Lock admin settings":"Unlock admin settings";
  $("restricted").hidden=!admin;
  if(!admin){
    clearImage();
    for(const id of ["label","url","player","pin","admin-password"]) $(id).value="";
    return;
  }
  $("pair-player").hidden=!data.host || !!data.managed;
  $("url").readOnly=!!data.managed;
  for(const id of ["label","url","player"]) $(id).value=data[id]||"";
  display(data.display);status(data);
  if(local) $("take").textContent="Show last playback image";
}
$("admin-toggle").onclick=async()=>{
  if(!$("restricted").hidden){
    try {render(await post("lock"));} catch {end();}
    return;
  }
  $("admin-access").hidden=!$("admin-access").hidden;
  $("admin-password").value="";
  if(!$("admin-access").hidden) $("admin-password").focus();
};
bind($("unlock"),async()=>{
  const password=$("admin-password").value;
  $("admin-password").value="";
  render(await post("unlock",password),true);
});
if(!key){
  try {key=sessionStorage.getItem(storageKey)||"";} catch {}
  if(key){
    $("login").hidden=true;
    post("resume").then(data=>render(data)).catch(()=>{
      key="";remember();$("login").hidden=false;
    });
  }
}
$("logout").onclick=async()=>{try{await post("logout");}finally{end();}};
for (const id of ["cursor","scroll"]) $(id).onchange=async()=>{
  const c=$(id);c.disabled=true;
  try {
    c.checked=await post(id,c.checked?"1":"0");
    message($("feedback"),id==="scroll" ? "Saved · Applies on next playback" :
      (c.checked?"Saved · Pointer visible":"Saved · Pointer hidden"));
  }
  catch(e){c.checked=!c.checked;message($("feedback"),e.message,true);}
  finally{c.disabled=false;}
};
bind($("save"),async()=>{
  const pin=$("pin").value;$("pin").value="";
  const data=await post("save",JSON.stringify({label:$("label").value,url:$("url").value,scroll:$("scroll").checked,pin}));
  $("name").textContent=data.label;
  return "Saved. Select Start playback to open the start URL.";
});
bind($("output"),async()=>{
  const r=$("resolution").value;
  const mode=r==="custom"? `fluxo-${$("width").valueAsNumber}x${$("height").valueAsNumber}@${$("hz").valueAsNumber}`
    : r==="auto"?r:r+"@"+$("rate").value;
  display(await post("output",JSON.stringify({mode,rotation:$("rotation").value})));
  $("output").hidden=true;$("trial").hidden=false;
  trial=setTimeout(async()=>{try{display((await post("status")).display);}catch{if(key)end();}},15500);
});
for(const button of document.querySelectorAll("[data-action]")) bind(button,async()=>{
  const action=button.dataset.action;
  const data=await post(action);
  if(action==="keep"||action==="restore"){clearTimeout(trial);display(data);return;}
  if(local) return end();
  status(data);
  return action==="reload"?"Page reload requested.":"Playback updated.";
});
bind($("take"),async()=>{
  clearImage();
  image=URL.createObjectURL(await post("screenshot"));
  $("screenshot-image").src=image;
  $("screenshot-image").hidden=false;
  return local?"Playback before opening settings.":"Screenshot captured.";
});
bind($("upload"),async()=>{
  const file=$("upload").querySelector("input").files[0];
  if (!file?.size || file.size>4096) throw Error("Choose one public certificate up to 4 KiB.");
  const text=await post("certificate",file);
  $("state").textContent="Imported";
  return text;
});

const usbApply=$("usb-form").querySelector("button.primary");
async function usbList(){
  const select=$("instance");
  select.disabled=usbApply.disabled=true;
  select.replaceChildren();
  const rows=await post("usb","null");
  for(const {operation,instance,port,model} of rows){
    select.add(new Option(operation+" · "+model+" · "+port,JSON.stringify({operation,instance})));
  }
  select.disabled=usbApply.disabled=!rows.length;
  return rows.length?"":"No USB input devices available for changes.";
}
$("usb-refresh").onclick=async()=>{
  const out=$("usb-form").querySelector("p[role=status]");
  try {message(out,await usbList());} catch(e){message(out,e.message,true);}
};
bind($("usb-form"),async()=>{
  if(!$("instance").value) return;
  await post("usb",$("instance").value);
  await usbList();
  return "USB input updated.";
});
