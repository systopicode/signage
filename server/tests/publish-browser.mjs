/** Run from signage with FLUXO_WEBAUTHN_AUTOLOAD and a disposable output directory. */
import { readFileSync, readdirSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import assert from 'node:assert/strict';
const {chromium} = await import(process.env.FLUXO_PLAYWRIGHT_MODULE || 'playwright');
const out = process.argv[2];
const read = file=>readFileSync(file,'utf8');
execFileSync('php',['server/tests/smoke_publication.php',process.env.FLUXO_WEBAUTHN_AUTOLOAD,out+'/states.json']);
const states=JSON.parse(read(out+'/states.json'));
const cssDir='../system/public/css/';
const css = readdirSync(cssDir).filter(x=>x.endsWith('.css')).sort().map(x=>read(cssDir+x)).join('\n')
    + read('panels/admin/015_signage/signage.css');
const server=execFileSync('python3',['-c',`
from fluxo.host import device_page_html
from fluxo.config import Site
from pathlib import Path
print(device_page_html(Site("1001","Fixture","","eth0","eth1","isoliert","127.0.0.1/24"),Path("status.html")))
`],{cwd:'server',encoding:'utf8'});
const browser=await chromium.launch({channel:'chrome'});
const problems=[];
try {
 for(const width of [1366,820,390]){
    const p=await browser.newPage({viewport:{width,height:900},hasTouch:width<1000});
    p.setDefaultTimeout(4000);
    p.on('pageerror',err=>problems.push(err.message));
    p.on('console',m=>{if(m.type()==='error')problems.push(m.text())});
    let remote=false, usbAllowed=false, access='basic';
    await p.route('**/*',async r=>{
        const url=new URL(r.request().url()), path=url.pathname;
        if(path==='/config/')return r.fulfill({contentType:'text/html',body:access ? server.replace('<main>', '<main data-access="'+access+'">') : server});
        if(path==='/config/unlock'||path==='/config/lock'){
            if(path.endsWith('unlock')) assert.equal(r.request().postDataJSON().password,'fixture-admin');
            access=path.endsWith('unlock')?'admin':'basic';
            return r.fulfill({json:{}});
        }
        if(path==='/config/inter.woff2')return r.fulfill({path:'player/app/src/main/assets/inter.woff2'});
        if(path==='/config/player-ui.js')return r.fulfill({path:'player/app/src/main/assets/player-ui.js'});
        if(path==='/config/status.json')return r.fulfill({json:{updated_at:Date.now()/1000,player_admin:[{id:'1002',settings_id:'1002',address:'172.27.73.194',label:'Insel 02',site_maintenance:true,hardware:{vendor:'SAM',monitor:'SMS24A450',output:'HDMI-1'},display:'1920x1200@59.95'}]}});
        if(path==='/config/cms'){
            const data=r.request().postDataJSON();
            if(data)assert.equal(data.password,'test');
            if(data?.operation==='disconnect')assert.equal(data.connection,'fixture');
            return r.fulfill({json:{connected:!!data && !data.operation,connection:'fixture',projectFingerprint:'missing'}});
        }
        if(path==='/config/cms-maintenance'){
            const data=r.request().postDataJSON()||{};
            if(data.operation==='control-on'||data.operation==='control-off'){
                assert.equal(data.password,'test');
                remote=data.operation==='control-on';
            }
            if(data.operation==='maintenance-on')assert(!data.key && remote);
            return r.fulfill({json:{remoteControl:remote,grant:data.operation==='maintenance-on'?{player:'1002',until:Date.now()/1000+600}:null}});
        }
        if(path==='/config/usb'){
            const instance='f'.repeat(64), operation=usbAllowed?'Block USB input':'Allow USB input';
            if(r.request().method()==='POST'){
                assert.deepEqual(r.request().postDataJSON(), {instance,operation,password:'test'});
                usbAllowed=!usbAllowed;
            }
            return r.fulfill({json:{devices:[{port:'1-2',model:'046d:c077',instance,operation:usbAllowed?'Block USB input':'Allow USB input'}]}});
        }
        if(path==='/config/device-name')return r.fulfill({json:{name:'SERVER'}});
        if(path==='/config/network'){
            const data=r.request().postDataJSON(), address='172.27.73.202';
            if(data)assert.deepEqual(data,{operation:'device',name:'test',enabled:true,password:'test'});
            return r.fulfill({json:{isolated:true,feeds:{},devices:{},internet:{
                available:{test:address},devices:[{address}],grants:data?{test:address}:{}}}});
        }
        if(path==='/cms/')return r.fulfill({contentType:'text/html',body:`<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>${css}</style>
         <body class="cms"><section class="signage" style="height:100dvh;overflow:auto"><section class="widget" data-kind="player" data-object_id="1"><header><h2>Publish</h2></header><main>
         ${states.widget}</main></section><section class="widget"><header><h2>Screen</h2></header><main><div class="cmsBoxSplit">${states.assignment}${states.address}</div></main></section></section></body>`});
        if(/^\/icons\/(tabler|phosphor|solar)\/[\w-]+\.svg$/.test(path))return r.fulfill({path:'../system/public'+path});
        return r.fulfill({status:200,body:''});
    });
    await p.goto('https://fixture.invalid/config/#cms-maintenance');
    await p.locator('#admin-toggle').click();
    const adminDialog=p.locator('#server-confirm');
    assert.equal(await p.locator('#admin-toggle').innerText(),'Unlock admin settings');
    await p.screenshot({path:out+'/dialog'+width+'.png'});
    await adminDialog.locator('input[type=password]').fill('fixture-admin');
    await adminDialog.locator('button.primary').click();
    await p.locator('main[data-access=admin]').waitFor();
    await p.screenshot({path:out+'/admin'+width+'.png'});
    await p.locator('#admin-toggle').click();
    await p.locator('main[data-access=basic]').waitFor();
    assert(await p.locator('#cms-pairing').isHidden());
    await p.screenshot({path:out+'/basic'+width+'.png'});
    access='';
    await p.goto('https://fixture.invalid/config/?legacy#cms-maintenance');
    const pairing=p.locator('#cms-pairing');
    await pairing.locator('[name=link]').fill('https://example.invalid/#fixture');
    const dialog=p.locator('#server-confirm');
    const password=dialog.locator('input[type=password]');
    const confirm=async button=>{
        await button.click();
        await dialog.waitFor();
        assert(await password.evaluate(el=>!el.checkValidity() && document.activeElement===el));
        await password.fill('test');
        await dialog.locator('button.primary').click();
        assert.equal(await password.inputValue(),'');
    };
    await pairing.locator('button').click();
    await password.fill('cancelled');
    await p.keyboard.press('Escape');
    await dialog.waitFor({state:'hidden'});
    await confirm(pairing.locator('button'));
    await p.getByText(/Publishing is blocked/).waitFor();
    assert(await p.locator('#cms-maintenance').evaluate(el=>el.open));
    await p.screenshot({path:out+'/access'+width+'.png'});
    const form=p.locator('#cms-maintenance-form');
    const controls=p.locator('#remote-control');
    await confirm(controls);
    await p.getByText('Remote control is on.').waitFor();
    assert.equal(await form.count(),0);
    await p.getByText(/Change PLAYER device names/).waitFor();
    await p.locator('#cms-maintenance').screenshot({path:out+'/remote'+width+'.png'});
    const settings=p.locator('#device-settings');
    await settings.locator('summary').click();
    const usb=settings.locator('#usb-form');
    await usb.waitFor();
    assert.equal(await p.locator('#player-contacts a[href="/1002/config/"]').count(),1);
    const card=p.locator('#player-contacts > li').first();
    assert.match(await card.innerText(),/Samsung SMS24A450 · HDMI-1 · 1920x1200/);
    assert.match(await usb.locator('option').first().textContent(),/Logitech Mouse/);
    assert.match(await usb.locator('#usb-info').innerText(),/Logitech USB Optical Mouse · USB path 1-2 · USB ID 046d:c077 · Blocked/);
    const website=card.locator('details');
    await website.locator('summary').click();
    assert.equal(await card.evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(255, 255, 255)');
    assert.equal(await website.evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(240, 243, 244)');
    assert(await card.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await card.screenshot({path:out+'/player-card'+width+'.png'});
    await website.locator('summary').click();
    await usb.locator('button').click();
    await dialog.screenshot({path:out+'/prompt'+width+'.png'});
    await dialog.getByText('Cancel').click();
    await settings.screenshot({path:out+'/usb'+width+'.png'});
    for(const action of ['Allow USB input','Block USB input']){
        await confirm(usb.getByRole('button',{name:action}));
        await usb.getByRole('button',{name:action==='Allow USB input'?'Block USB input':'Allow USB input'}).waitFor();
    }
    await settings.locator('#usb-refresh').click();
    await settings.locator('summary').click();

    await confirm(controls);
    await p.getByText('Remote control is off.').waitFor();
    assert(await form.isHidden());
    assert.equal(await form.locator('[name=key]').count(),0);
    const cert=p.getByText('Download root certificate');
    await cert.evaluate(el=>{for(let node=el;node;node=node.parentElement)if(node.tagName==='DETAILS')node.open=true;el.scrollIntoView({block:'center'})});
    await cert.waitFor();
    assert.equal(await cert.evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(252, 182, 12)');
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await p.screenshot({path:out+'/cert'+width+'.png'});
    await p.getByText('Other devices on the PLAYER LAN').click();
    await confirm(p.locator('#lan-devices input'));
    await p.getByText(/Internet allowed/).waitFor();
    await confirm(p.locator('#cms-disconnect'));
    await p.getByText(/Disconnected\. Reload/).waitFor();
    const checks=p.locator('details').filter({has:p.locator('#service-checks')});
    await checks.locator('summary').click();
    assert(await checks.locator('h2').evaluate(el=>el.getBoundingClientRect().top-el.previousElementSibling.getBoundingClientRect().bottom>=22));
    await checks.screenshot({path:out+'/checks'+width+'.png'});
    await p.goto('https://fixture.invalid/cms/');
    const calls=[];
    await p.route('https://fixture.invalid/cms/publicationStatus',r=>{
        calls.push(r.request().postDataJSON());
        return r.fulfill({contentType:'application/json',body:'[]'});
    });
    await p.evaluate(()=>{
        window.$=()=>({keydown(){}});
        window.sys={core:{},http:{path2pathStr:()=>'',diffUrl:url=>url},singletons:{relay:{__data:{enabled:true}}}};
        window.obj={extend:Object.assign,getQueryString:()=>''};
        window.l=()=>{};
        const interval=window.setInterval;
        window.setInterval=(callback,delay,...args)=>{
            if(delay===10000){window.tick=callback;return 0}
            return interval(callback,delay,...args);
        };
        window.ticks=window.busy=0;
        document.querySelector('cms-live-status > button').onclick=()=>window.ticks++;
        window.assignments=[];
        document.addEventListener('submit',e=>{
            e.preventDefault();
            const f=e.target;
            window.assignments.push([f.getAttribute('action'),f.getAttribute('method'),f.dataset.object_id,new FormData(f).get('value')]);
        });
        window.confirm=()=>{throw Error('Redundant confirmation')};
    });
    await p.addScriptTag({path:'../system/public/js/core/server/server.js'});
    await p.addScriptTag({path:'../system/public/js/gui/ui.js'});
    await p.evaluate(()=>{sys.core.server.showBusy=()=>window.busy++;window.tick?.()});
    const preview=p.getByRole('link',{name:'Preview'}),publish=p.getByRole('button',{name:'Publish all on this SERVER',exact:true});
    assert.match(await preview.getAttribute('href'),/id=3&lang=de&preview/);
    const first=p.locator('.signageFlow li:first-child');
    assert.match(await first.locator('small').innerText(),/^Last saved · 17.12.2026/);
    assert.equal(await first.getAttribute('data-state'),'warning');
    assert.equal(await first.locator('button[data-on_click=publish]').count(),1);
    assert.deepEqual(await publish.evaluate(el=>[el.dataset.node,el.dataset.server_id,el.form]),['3','1',null]);
    assert.match(await p.getByRole('link',{name:'Edit page'}).getAttribute('href'),/pages.*id=3/);
    await publish.click({trial:true});
    const links=await first.locator('a').evaluateAll(a=>a.map(el=>el.offsetTop));
    assert.equal(links[0],links[1],'preview and edit stay together');
    assert.equal(await p.getByRole('button',{name:'Save assignment'}).count(),0);
    await p.screenshot({path:out+'/branch'+width+'.png'});
    await p.context().route('https://fixture.invalid/preview/**',r=>r.fulfill({contentType:'text/html',body:'Preview fixture'}));
    const [tab]=await Promise.all([p.waitForEvent('popup'),preview.click()]);
    await tab.waitForLoadState();assert.match(tab.url(),/preview.*id=3/);await tab.close();
    const search=p.locator('input[name=search]');
    await search.fill('Nord');
    await search.press('Enter');
    assert.deepEqual(await p.evaluate(()=>assignments),[]);
    assert.match(await preview.getAttribute('href'),/id=3&lang=de&preview/);
    await p.locator('.cmsChoices').evaluate((el,html)=>el.innerHTML=html,states.choice);
    if(width<1000)await p.locator('.cmsChoice').tap();
    else {await search.press('Enter');await p.keyboard.press('Enter')}
    assert.equal(await search.inputValue(),'Nord & "Süd"');
    assert.match(await preview.getAttribute('href'),/id=3&lang=de&preview/);
    assert.deepEqual(await p.evaluate(()=>assignments),[['saveAssignment','put','3','2']]);
    assert.equal(await p.locator('.cmsChoice').count(),0);
    await p.evaluate(({assigned,savedAssignment})=>{
        document.querySelector('cms-live-status [role=status]').innerHTML=assigned;
        document.querySelector('.signageAssignment').outerHTML=savedAssignment;
    },states);
    assert.match(await first.innerText(),/Nord & "Süd"/);
    assert.match(await first.innerText(),/10\.12\.2026/);
    assert.match(await preview.getAttribute('href'),/id=2&lang=de&preview/);
    assert.match(await p.getByRole('link',{name:'Edit page'}).getAttribute('href'),/pages.*id=2/);
    assert.equal(await publish.getAttribute('data-node'),'2');
    assert.match(await p.locator('.signageFlow li:last-child').innerText(),/Playing v8/);
    assert.equal(await p.getByLabel('Reported address').inputValue(),'/insel_02/');
    assert(await p.locator('.signageAssignment').evaluate(el=>el.scrollWidth<=el.clientWidth));
    await p.screenshot({path:out+'/assigned'+width+'.png'});
    assert.equal(calls.length,0);
    assert.equal(await p.evaluate(()=>window.ticks),0);
    await p.getByRole('button',{name:'Refresh status'}).click();
    assert.equal(await p.evaluate(()=>window.ticks),1);
    for(const enabled of [false,true]){
        await p.locator('[role=status]').evaluate((el,html)=>el.innerHTML=html,enabled?states.pending:states.expired);
        await p.evaluate(enabled=>{sys.singletons.relay.__data.enabled=enabled;window.tick?.()},enabled);
        await p.waitForFunction(()=>sys.core.server.inFlight===0);
        assert.equal(calls.length,0);
        assert.equal(await p.evaluate(()=>typeof window.tick),'undefined');
        assert.equal(await p.evaluate(()=>window.busy),0);
        assert.equal(await search.inputValue(),'Nord & "Süd"');
    }
    await p.locator('[role=status]').evaluate((el,html)=>el.innerHTML=html,states.expired);
    await p.locator('cms-live-status').evaluate(el=>el.refresh(true));
    await p.waitForFunction(()=>sys.core.server.inFlight===0);
    assert.equal(calls.length,1,'refresh after review even with Relay and no timer');
    assert.equal(await p.evaluate(()=>window.busy),0);
    assert.equal(await search.inputValue(),'Nord & "Süd"');
    await p.locator('[role=status]').evaluate((el,html)=>el.innerHTML=html,states.empty);
    await p.getByRole('button',{name:'Choose a page'}).click();
    assert(await search.evaluate(el=>document.activeElement===el));
    const serverWidget=p.locator('.widget').first();
    await serverWidget.evaluate((el,html)=>{ el.dataset.kind='server'; el.innerHTML=html; },states.server);
    await p.evaluate(w=>document.documentElement.dataset.mode=w===820?'light':'dark',width);
    assert.equal(await serverWidget.getByText('Delivery status').count(),0);
    const refresh=serverWidget.getByRole('button',{name:'Refresh status'});
    assert.equal(await refresh.getAttribute('data-on_click'),'publicationStatus');
    await refresh.evaluate(b=>b.onclick=()=>b.closest('section').querySelector('cms-live-status').refresh(true));
    if(width<1000) await refresh.tap();else await refresh.click();
    await p.waitForFunction(()=>sys.core.server.inFlight===0);
    assert.equal(calls.at(-1).dataset.kind,'server');
    assert.equal(await serverWidget.locator('.signageChanges strong').innerText(),'1 change since v8');
    assert.match(await serverWidget.getByRole('link',{name:'Edit page'}).getAttribute('href'),/pages.*id=11/);
    const [pagePreview]=await Promise.all([p.waitForEvent('popup'),preview.click()]);
    await pagePreview.waitForLoadState();assert.match(pagePreview.url(),/preview.*id=11/);await pagePreview.close();
    assert.equal(await p.locator('.signageChanges li').count(),1);
    assert.match(await p.locator('.signageChanges').innerText(),/Detail & text/);
    assert.equal(await first.getAttribute('data-state'),'warning');
    assert.equal(await first.locator('a').count(),0);
    assert.equal(await first.locator('button[data-on_click=publish]').count(),1);
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    await serverWidget.screenshot({path:out+'/serverChanges'+width+'.png'});
    await p.locator('[role=status]').evaluate((el,html)=>el.innerHTML=html,states.many+states.serverFlow);
    assert.equal(await serverWidget.locator('.signageChanges strong').innerText(),'3 changes since v8');
    assert.equal(await serverWidget.locator('.signageChanges li:last-child a').count(),0);
    assert(await serverWidget.evaluate(el=>[el,...el.querySelectorAll('li,ul')].every(row=>row.scrollWidth<=row.clientWidth+1)));
    await serverWidget.screenshot({path:out+'/many'+width+'.png'});
    await p.locator('[role=status]').evaluate((el,html)=>el.innerHTML=html,states.done);
    assert.equal(await serverWidget.locator('.signageChanges').count(),0);
    assert.equal(await refresh.count(),1);
    await p.reload();
    await p.evaluate(()=>window.scrollTo(0,0));
    const retry = p.getByRole('button',{name:'Retry saved v9'});
    assert.deepEqual(await retry.evaluate(el=>[el.dataset.on_click,el.dataset.number,el.dataset.server_id]),['retryPublication','9','1']);
    for(const state of ['ready','expired','cancelled','pending','busy','updating','queued','done','missing']){
        await p.evaluate(dark=>document.documentElement.dataset.mode=dark?'dark':'light',state==='updating');
        await p.locator('[role=status]').evaluate((el,html)=>el.innerHTML=html,states[state]);
        assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        await p.waitForTimeout(360);
        const activate=p.locator('.signageFlow li:nth-child(2) [data-on_click=activatePublication]');
        assert.equal(await activate.count(),state==='ready'?1:0);
        if(state==='ready'){
            assert.equal(await activate.innerText(),'Activate v9');
            assert.equal(await activate.evaluate(b=>b.closest('li').dataset.state),'warning');
            await activate.evaluate(b=>b.onclick=()=>window.activated=[b.dataset.number,b.dataset.server_id]);
            if(width<1000) await activate.tap(); else await activate.click();
            assert.deepEqual(await p.evaluate(()=>window.activated),['9','1']);
            await p.mouse.move(1,1);
            assert.equal(await p.getByRole('button',{name:'Publish all on this SERVER'}).count(),1);
        }
        if(state==='cancelled'){
            assert.equal(await p.locator('[data-awaiting-approval]').count(),0);
            await retry.scrollIntoViewIfNeeded();
            assert.equal(await retry.evaluate(el=>el.closest('li')===document.querySelector('.signageFlow li:nth-child(2)')),true);
            assert.equal(await retry.evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(252, 182, 12)');
            assert.equal(await retry.evaluate(el=>el.form),null);
            assert.equal(await retry.evaluate(el=>el.scrollWidth<=el.clientWidth),true);
            await retry.click({trial:true});
            assert(await retry.evaluate(el=>el.getBoundingClientRect().bottom<=innerHeight));
        }else await p.locator('section.signage').evaluate(el=>el.scrollTop=0);
        await p.screenshot({path:out+'/'+state+width+'.png'});
        assert.equal(await retry.count(),['cancelled','expired'].includes(state)?1:0);
        if(state==='pending')assert.equal(await p.locator('.signageFlow li:nth-child(2) [data-awaiting-approval]').count(),1);
        const arrows=p.locator('.signageRoute');
        assert.equal(await arrows.count(),2);
        assert(await arrows.evaluateAll(els=>els.every(el=>Math.max(el.getBoundingClientRect().width,el.getBoundingClientRect().height)>20)));
        if(state==='busy'||state==='updating'){
            const animation=()=>arrows.nth(state==='busy'?0:1).evaluate(el=>getComputedStyle(el,'::after').animationName);
            assert.equal(await animation(),'signageTransfer');
            assert(await arrows.nth(state==='busy'?0:1).evaluate(async el=>{
                const start=getComputedStyle(el,'::after').left;
                await new Promise(resolve=>setTimeout(resolve,240));
                return getComputedStyle(el,'::after').left!==start;
            }));
            await p.emulateMedia({reducedMotion:'reduce'});
            assert.equal(await animation(),'none');
            await p.emulateMedia({reducedMotion:'no-preference'});
        }else assert(await arrows.evaluateAll(els=>els.every(el=>getComputedStyle(el,'::after').animationName==='none')));
    }
    await p.close();
    console.log('PASS access, key warning, maintenance, download, status and reduced motion',width);
 }
 assert.deepEqual(problems,[]);
} finally { await browser.close(); }
