// From signage, with an empty scratch directory and FLUXO_WEBAUTHN_AUTOLOAD.
import { readFileSync, readdirSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import assert from 'node:assert/strict';
const {chromium} = await import(process.env.FLUXO_PLAYWRIGHT_MODULE || 'playwright');
const errors=[];
const browser=await chromium.launch({channel:'chrome'});
try {
 const p=await browser.newPage();
 p.on('pageerror',err=>errors.push(err.message));
 p.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
 const shell=execFileSync('php',['-r','$origin="https://content.example.net";$nonce="fixture";include "src/Hub/standalone.tpl.php";'],{encoding:'utf8'});
 let snapshots=0;
 await p.clock.install();
 await p.routeWebSocket('wss://cms.example.org/connection/websocket/',ws=>{
    ws.onMessage(data=>{
        assert.equal(JSON.parse(data).connect.token,'fixture');
        ws.send(JSON.stringify({id:1,connect:{subs:{'signage:fixture':{}}}}));
    });
    globalThis.expire=()=>ws.send(JSON.stringify({id:1,error:{code:109,message:'expired'}}));
    globalThis.notify=()=>ws.send(JSON.stringify({push:{channel:'signage:fixture',pub:{data:{type:'reload'}}}}));
 });
 const base='https://content.example.net/signage/preview/1/1/live.test/';
 await p.route('**/*',r=>{
    const u=r.request().url();
    if(u.startsWith('https://cms.example.org/')) {
       if(r.request().headers()['x-fluxo-report']) return r.fulfill({status:204});
       if (r.request().method()==='POST') {
        snapshots++;
        return r.fulfill({json:{events:{path:'/connection/websocket/',channel:'signage:fixture',token:'fixture'},version:1,src:base+'player/?key=abc123'}});}
       return r.fulfill({contentType:'text/html',body:shell});
    }
    if(u===base+'player/?key=abc123')return r.fulfill({contentType:'text/html',path:'public/player/index.html'});
    if(u===base+'current.json')return r.fulfill({json:{version:1,player:base+'v1/player/player.js',structure:base+'v1/structure.json'}});
    if(u===base+'v1/player/player.js')return r.fulfill({contentType:'application/javascript',path:'public/player/player.js'});
    if(u===base+'v1/structure.json')return r.fulfill({json:{players:{abc123:{url:'/ok/'}},pages:{1:{layer:base+'v1/test.json'}},urls:{'/ok/':1},assets:{}}});
    if(u===base+'v1/test.json')return r.fulfill({json:{body:'Standalone fixture',title:'Test'}});
    console.log('Other',u);return r.fulfill({body:''});
 });
 await p.goto('https://cms.example.org/standalone/1/#fixture');
 try {await p.waitForFunction(()=>playing===1,null,{timeout:3500})}
 finally{console.log(errors,await Promise.all(p.frames().map(f=>f.locator('body').innerText())))}
 await p.waitForFunction(()=>socket?.readyState===WebSocket.OPEN && !busy);
 const before=snapshots;
 await p.clock.fastForward(180000);
 assert.equal(snapshots,before);
 const update=p.waitForRequest(r=>r.method()==='POST' && !r.headers()['x-fluxo-report']);
 globalThis.notify();
 await update;
 await p.waitForFunction(()=>!busy);
 const previous=snapshots;
 globalThis.expire();
 await p.waitForFunction(()=>!renewed && socket?.readyState===WebSocket.OPEN && !busy);
 assert.equal(snapshots,previous+2);
 assert.deepEqual(errors,[]);
 console.log('PASS standalone push without idle polling');
}finally{await browser.close()}
