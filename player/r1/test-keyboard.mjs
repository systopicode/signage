// Run against the packaged usr/lib/fluxo-r1. Only disposable credentials.
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import assert from 'node:assert/strict';
const { chromium } = await import(process.env.FLUXO_PLAYWRIGHT_MODULE
    ? pathToFileURL(process.env.FLUXO_PLAYWRIGHT_MODULE).href : 'playwright');
const lib = process.argv[2];
const browser = await chromium.launch({channel:'chrome'});
try {
  for (const [width,height,local] of [[1366,768,true],[820,1180,true],[390,844,true],[844,390,true],[1366,768,false]]) {
    const page = await browser.newPage({viewport:{width,height},hasTouch:true});
    page.setDefaultTimeout(4000);
    const errors = [], actions = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', msg => { if(msg.type()==='error') errors.push(msg.text()); });
    const data = {session:'fixture',player:'fluxo-1002',playback:'Device settings open',
      label:'Insel 02',cursor:false,good:true,scroll:true,host:'fluxo-1001.local',
      display:{mode:'1920x1080@60',rotation:'normal',hdmi:true,modes:{'1920x1080':['60']}}};
    await page.route('http://127.0.0.1:*/**',async route=>{
      const req=route.request(), path=new URL(req.url()).pathname;
      if(req.method()==='POST') {
        actions.push([path,req.postData()]);
        if(path==='/unlock') data.admin=true;
        if(path==='/lock') data.admin=false;
        if(path==='/usb') {
          if(req.postData()!=='null') {
            assert(data.admin);
            assert.equal(JSON.parse(req.postData()).instance,'a'.repeat(64));
            data.allowed=!data.allowed;
            return route.fulfill({json:true});
          }
          return route.fulfill({json:[{operation:data.allowed?'Block USB input':'Allow USB input',instance:'a'.repeat(64),port:'2-1',model:'abcd:1234'}]});
        }
        return route.fulfill({json:['/cursor','/scroll'].includes(path)? req.postData()==='1': data});
      }
      if(path==='/') {
        const html=(await readFile(join(lib,'config.html'),'utf8')).replace('__VERSION__','0.1.23');
        return route.fulfill({contentType:'text/html',headers:{'Content-Security-Policy':"default-src 'none'; connect-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:"},
          body:local? html.replace('<body>','<body data-local>'):html});
      }
      await route.fulfill({path:join(lib,path)});
    });
    await page.goto('http://127.0.0.1:'+(local?'24241':'18765')+'/#fixture');
    assert.equal(await page.locator('body').evaluate(el => getComputedStyle(el).userSelect === 'none'),local);
    assert.equal(await page.locator('body').evaluate(el => el.dispatchEvent(new MouseEvent('contextmenu',
        {bubbles:true,cancelable:true}))), !local);
    const tap = selector=>page.locator(selector).tap();
    const key = name=>page.locator('#keyboard').getByText(name,{exact:true}).tap();
    if(local) for(const n of '123456') await page.locator('#keys').getByText(n,{exact:true}).tap();
    else await page.fill('#code','123456');
    await tap('#login .primary');
    await page.waitForSelector('#admin-toggle');
    await page.reload();
    await page.waitForSelector('#admin-toggle');
    assert.equal(await page.isVisible('#restricted'),false);
    assert.ok(await page.isVisible('[data-action=demo]'));
    await tap('#certificate summary');
    assert.ok(await page.isVisible('#upload'));
    await tap('#certificate summary');
    await tap('#cursor');
    await page.waitForFunction(()=>document.querySelector('#feedback').textContent.includes('visible'));
    await tap('#cursor');
    await page.waitForFunction(()=>document.querySelector('#feedback').textContent.includes('hidden'));
    for (const value of ['0','1']) {
      await tap('#scroll');
      await page.waitForFunction(()=>!document.querySelector('#scroll').disabled);
      assert.deepEqual(actions.at(-1),['/scroll',value]);
      assert.equal(await page.isChecked('#scroll'),value==='1');
    }
    assert.equal(await page.locator('#feedback').getAttribute('class'),'status-good');
    await tap('#admin-toggle');
    await tap('#admin-password');
    if(local) {
      await page.waitForSelector('#keyboard');
      const visible = () => page.evaluate(()=>{
        const r=document.activeElement.getBoundingClientRect();
        return r.top>=0 && r.bottom<=document.querySelector('#keyboard').getBoundingClientRect().top &&
           document.documentElement.scrollWidth<=innerWidth;
      });
      assert.ok(await visible(),'field covered '+width);
      const chars = async()=>page.locator('#keyboard button').allTextContents();
      const offered = new Set(await chars());
      await key('⇧');
      for(const k of await chars()) offered.add(k);
      await key('A'); await key('⇧'); await key('b'); await key('#+=');
      for(const k of await chars()) offered.add(k);
      for(let i=33;i<=126;i++) assert.ok(offered.has(String.fromCharCode(i)), 'missing '+i);
      await key('!'); await key('ABC');
      for(const n of '12345678901234') await key(n);
      await page.locator('#keyboard').getByRole('button',{name:'Backspace'}).tap();
      assert.equal(await page.inputValue('#admin-password'),'Ab!1234567890123');
      assert.ok(await visible());
      if(process.env.FLUXO_SCREEN_DIR) await page.screenshot({path:join(process.env.FLUXO_SCREEN_DIR,'keyboard'+width+'.png')});
      await key('Done');
    } else {
      assert.equal(await page.locator('#keyboard').count(),0);
      await page.fill('#admin-password','Ab!1234567890123');
    }
    await tap('#unlock button');
    await page.waitForSelector('#restricted');
    assert.equal(await page.inputValue('#admin-password'),'');
    assert.ok(actions.some(([path,body])=>path==='/unlock' && body==='Ab!1234567890123'));
    if(local) {
      await tap('#display summary');
      await page.selectOption('#resolution','custom');
      await tap('#hz');
      await key('Clear');
      for(const n of '59.94') await key(n);
      await key('Done');
      assert.equal(await page.inputValue('#hz'),'59.94');
      await tap('#device-settings summary');
      await tap('#pin');
      await key('4');
      await key('Done');
      assert.equal(await page.inputValue('#pin'),'4');
      await tap('#url');
      await key('h'); await key('t'); await key('Done');
      assert.equal(await page.inputValue('#url'),'ht');
    }
    await page.reload();
    await page.waitForSelector('#restricted');
    await tap('#device-settings summary');
    await tap('#usb-refresh');
    await page.waitForSelector('#instance:enabled');
    await tap('#usb-form .primary');
    await page.waitForFunction(()=>document.querySelector('#instance').textContent.includes('Block USB'));
    await tap('#usb-form .primary');
    await page.waitForFunction(()=>document.querySelector('#instance').textContent.includes('Allow USB'));
    if(process.env.FLUXO_SCREEN_DIR) await page.screenshot({path:join(process.env.FLUXO_SCREEN_DIR,'usb-local'+width+'.png'),fullPage:true});
    await tap('#admin-toggle');
    await page.waitForSelector('#restricted',{state:'hidden'});
    assert.deepEqual(errors,[]);
    console.log('PASS',width,local?'touch':'remote');
    await page.close();
  }
} finally { await browser.close(); }
