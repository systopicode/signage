// From signage, with an empty scratch directory and FLUXO_WEBAUTHN_AUTOLOAD.
import { readFileSync, readdirSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import assert from 'node:assert/strict';
const {chromium,firefox} = await import(process.env.FLUXO_PLAYWRIGHT_MODULE || 'playwright');
const out=process.argv[2];
const views=JSON.parse(execFileSync('php',['server/tests/device-fixture.php',process.env.FLUXO_WEBAUTHN_AUTOLOAD,
    mkdtempSync(out+'/fixture-')+'/project'],{encoding:'utf8',maxBuffer:4*1024*1024}));
const cssDir='../system/public/css/';
const css=readdirSync(cssDir).filter(x=>x.endsWith('.css')).sort().map(x=>readFileSync(cssDir+x,'utf8')).join('\n')
    +readFileSync('panels/admin/015_signage/signage.css','utf8');
const errors=[];
const browser=process.env.FLUXO_FIREFOX ? await firefox.launch() : await chromium.launch({channel:'chrome'});
try {
 for(const width of [1366,820,390]){
    const p=await browser.newPage({viewport:{width,height:930},hasTouch:width<1000});
    p.setDefaultTimeout(4500);
    p.on('pageerror',err=>errors.push(err.message));
    p.on('console',m=>{if(m.type()==='error')errors.push([width,m.text(),m.location()])});
    await p.route('**/*',r=>{
        const path=new URL(r.request().url()).pathname;
        if(path==='/cms/')return r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>'+css+'</style><body class="cms"><header class="cmsMobileHeader"></header><div class="pylonSheetLayout signage" data-pylon-view="detail"><section class="cms pylonSheetDetail"></section></div></body>'});
        if(/^\/icons\/(tabler|phosphor|solar)\/[\w-]+\.svg$/.test(path))return r.fulfill({path:'../system/public'+path});
        return r.fulfill({status:200,body:''});
    });
    await p.goto('https://fixture.invalid/cms/');
    await p.evaluate(()=>{
        window.$=()=>({keydown(){}});
        window.calls=[];
        window.sys={singletons:{relay:{__data:{enabled:true}}},core:{server:{call:class {
            constructor(data){this.data=data}
            send({action}){calls.push([action,this.data.dataset.object_id,this.background])}
        }}}};
        Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copied=text}}});
    });
    await p.addScriptTag({path:'../system/public/js/core/focus.js'});
    await p.addScriptTag({path:'../system/public/js/gui/ui.js'});
    await p.addScriptTag({path:'../system/public/js/gui/tableFit.js'});
    const root=p.locator('.pylonSheetDetail');
    await p.evaluate(()=>{
        sys.initEvents=()=>{};
        sys.lib={getOrCreateNode:()=>({}),add({route},Class){
            if(route==='core.dom.layer')sys.core.dom={layer:{__class:Class}};
            else window.renderer=new Class();
        }};
    });
    await p.addScriptTag({path:'../system/public/js/core/domLayer.js'});
    await p.addScriptTag({path:'../system/lib/class/dom/renderer/domRenderer.js'});
    for(const kind of ['player','server']){
        const initial=views[kind+'Initial'], heartbeat=views[kind+'Heartbeat'], unchanged=views[kind+'Unchanged'];
        assert.equal(heartbeat.data.type,'keep');
        assert.deepEqual(heartbeat.childLayers.filter(c=>c.data.type!=='keep').map(c=>c.data.viewName),kind==='player'?[]:['serverStatus']);
        if(kind==='player')assert.equal(heartbeat.childLayers.find(c=>c.data.viewName==='playerStatus').childLayers[0].data.type,'update');
        assert(unchanged.childLayers.every(c=>c.data.type==='keep'));
        await root.evaluate((el,data)=>{
            const anchor=document.createElement('template');
            el.replaceChildren(anchor);
            window.deviceLayer=new sys.core.dom.layer.__class();
            deviceLayer.createDomObjects(data);
            deviceLayer.appendDomObjects(anchor);
            deviceLayer.createChildren(data);
            document.dispatchEvent(new CustomEvent('cms:rendered'));
        },initial);
        const box=root.locator('details[data-advanced_group="'+kind+'-settings"]');
        const summary=box.locator('summary').first();
        if(width<1000)await summary.tap();else await summary.click();
        const field=box.locator('input[data-field="name"]').first();
        await field.fill('Draft 42');
        assert(await field.evaluate((input,updates)=>{
            const top=document.scrollingElement.scrollTop;
            const metrics=document.querySelector('.signageMetrics');
            input.setSelectionRange(1,4);
            for(const data of updates){
                renderer.updateLayer(data,deviceLayer);
                document.dispatchEvent(new CustomEvent('cms:rendered'));
            }
            return metrics.isConnected===(input.closest('details').dataset.kind==='player') && input.isConnected && input===document.activeElement &&
                input.closest('details').open && input.value==='Draft 42' && input.selectionStart===1 &&
                input.selectionEnd===4 && Math.abs(document.scrollingElement.scrollTop-top)<2;
        },[heartbeat,unchanged,views[kind+"UsbUpdate"],views[kind+"UsbRestore"]]),kind+' Relay keeps the open form, draft, focus, selection and scroll');
        assert(await box.evaluate(old=>{
            const replacement=old.cloneNode(true);
            replacement.open=false;
            replacement.querySelector('.summaryToggle')?.remove();
            old.replaceWith(replacement);
            document.dispatchEvent(new CustomEvent('cms:rendered'));
            replacement.replaceWith(old);
            return replacement.open && replacement.querySelectorAll(':scope > summary > .summaryToggle').length===1;
        }),kind+' disclosure restored synchronously on CMS render');
        await box.screenshot({path:out+'/diff-'+kind+width+'.png'});
        await summary.click();
        if(kind==='player'){
            const display=root.locator('details[data-advanced_group=player-display]');
            await display.locator('summary').first().click();
            assert(await display.evaluate((el,updates)=>{
                const top=el.querySelector('summary');
                for(const data of updates){
                    renderer.updateLayer(data,deviceLayer);
                    document.dispatchEvent(new CustomEvent('cms:rendered'));
                    if(!el.open || !top.isConnected)return false;
                }
                return el.innerText.includes('1920x1080');
            },views.displayBurst),'Display stays open through ten Relay updates');
            for(const action of ['pointerOn','pointerOff','scrollOff','scrollOn']){
                const name=action.startsWith('pointer')?'pointer':'scrolling', desired=action.endsWith('On');
                const sw=display.locator('input[name='+name+']');
                await sw.locator('..').click();
                assert.equal(await sw.isChecked(),desired);
                const top=await display.evaluate(el=>el.getBoundingClientRect().top);
                const updates=views[action==='pointerOn'?'pointerBurst':action];
                for(const [i,data] of updates.entries()){
                    await p.evaluate(data=>{
                        renderer.updateLayer(data,deviceLayer);
                        document.dispatchEvent(new CustomEvent('cms:rendered'));
                    },data);
                    await p.waitForTimeout(80);
                    assert(await display.evaluate((el,y)=>el.open && Math.abs(el.getBoundingClientRect().top-y)<2,top));
                    const waiting=i===0 || (action==='scrollOn' && i===1);
                    assert.equal(await sw.isDisabled(),waiting,action+' lock at step '+i);
                    assert.equal(await sw.isChecked(),desired,action+' value at step '+i);
                    assert.equal((await display.innerText()).includes('Settings applied.'),!waiting,action+' feedback at step '+i);
                    if(action==='pointerOff' && i===1)await sw.locator('..').screenshot({path:out+'/waiting'+width+'.png'});
                }
            }
            await display.locator('summary').first().click();
        }
        await p.waitForTimeout(50);
    }
    console.log('PASS CMS device layer diff',width);
    const render=async name=>{
        await root.evaluate((el,html)=>{el.innerHTML=html},views[name]);
        await root.locator('.tableScroll').evaluateAll(boxes=>boxes.forEach(sys.fitTables.fit));
        if(await root.locator('details > summary').count()) await root.locator('.summaryToggle').first().waitFor({state:'attached'});
        await p.waitForTimeout(100);
        assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow '+name);
    };
    const shot=async label=>{
        const widget = root.locator('.signageRemote');
        await widget.evaluate(el=>el.scrollIntoView({block:'start'}));
        await p.waitForTimeout(100);
        await p.screenshot({path:out+'/'+label+width+'.png',fullPage:false});
    };
    const toggle=async name=>{
        const element=p.locator('details[data-advanced_group="'+name+'"] > summary');
        if(width<1000)await element.tap();else await element.click();
        await p.waitForTimeout(60);
    };
    const states=()=>p.locator('details[data-advanced_group][open]').evaluateAll(els=>els.map(el=>el.dataset.advanced_group));
    const readings=root.locator('.signageMetrics').filter({hasText:'Device ID'});
    const summary=readings.locator('xpath=ancestor::section[1]');
    const checkConnection=async (tone,icon,label)=>{
        const field=summary.getByText('Connection',{exact:true}).locator('..');
        const reading=field.locator('.signageReading.is-'+tone);
        assert.equal(await reading.count(),1);
        assert.match(await reading.innerText(),label);
        assert(await reading.locator('.cmsIcon-'+icon).isVisible());
        assert.equal(await field.locator('.signageDot').count(),0);
        assert.equal(await root.locator('.signageState .signageDot').first().getAttribute('aria-label'),await reading.innerText());
        for (const dot of await root.locator('.signageDot:visible').all()) {
            const shape=await dot.evaluate(el=>{
                const rect=el.getBoundingClientRect();
                return [rect.width,rect.height,getComputedStyle(el).clipPath];
            });
            assert.deepEqual(shape,[10,10,'circle(50%)']);
        }
    };
    const statusValue=label=>summary
        .getByText(label,{exact:true}).locator('..').locator(':scope > div').innerText();
    await p.evaluate(w=>document.documentElement.dataset.mode=w===820?'dark':'light',width);
    await render('assignedServer');
    assert.deepEqual((await root.locator('.widget h2').allTextContents()).slice(0,3),['Publish','SERVER status','PLAYERS']);
    const publishWidget=root.locator('.widget').first();
    assert.equal(await publishWidget.locator('header [data-on_click=publicationStatus]').count(),1);
    assert.equal(await publishWidget.locator('cms-live-status > button').count(),0);
    for(const device of ['server','locked']){
        await render(device);
        await checkConnection('success','circle-check',/^Online$/);
        assert.equal(await statusValue('Device ID'),device==='server'?'fluxo-1001':'fluxo-1003');
        if(device==='server'){
            assert.equal(await statusValue('Maintenance VPN'),'No confirmed hub contact');
            assert.equal(await statusValue('Active content version'),'v10');
            assert.equal(await statusValue('CMS delivery'),'Version confirmed');
            assert.equal(await statusValue('PLAYERS online'),'1 of 1');
        }else{
            assert((await root.locator('cms-live-status').innerText()).includes('Playing v10'));
            assert(!/Active on SERVER|On screen|Last reported on screen/.test(await summary.innerText()));
        }
        const metrics=readings.locator('.signageReading');
        assert.equal(await metrics.count(),4);
        const versions=await readings.innerText();
        assert(versions.includes('Software version'));
        assert(versions.includes(device==='server'?'0.1.72':'0.1.21 · DEB'));
        if(device==='server')assert((await root.locator('table').allTextContents()).some(t=>t.includes('0.1.21 · DEB')));
        assert.equal(await root.locator('.signageMetrics .signageReading.is-error').count(),device==='server'?3:2);
        assert.equal(await root.locator('.signageMetrics .signageReading.is-warning').count(),1);
        assert.equal(new Set(await metrics.evaluateAll(els=>els.map(e=>getComputedStyle(e).color))).size,3);
        const widget=metrics.first().locator('xpath=ancestor::section[1]');
        if(device==='locked'){
            assert.doesNotMatch(await widget.innerText(),/Samsung SMS24A450|PLAYER model|Architecture|Kernel|Operating system|Display signal/);
            const display=root.locator('details[data-advanced_group=player-display]');
            assert.match(await display.textContent(),/Samsung SMS24A450/);
            assert.equal(await display.getByText('Display signal',{exact:true}).count(),1);
        }
        await widget.screenshot({path:out+'/metrics-'+device+width+'.png'});
        if(device==='server'){
            const row=root.locator('tbody tr').filter({hasText:'0.1.21 · DEB'}).first();
            const identity=row.getByTitle('Device ID');
            assert.equal(await identity.innerText(),'fluxo-1003');
            assert(await identity.evaluate(el=>el.getClientRects().length===1));
            const list=row.locator('xpath=ancestor::section[1]');
            await list.screenshot({path:out+'/versions'+width+'.png'});
            if(width<768){
                assert((await row.locator('.tableRowSummary').innerText()).includes('0.1.21 · DEB'));
                await row.locator('[data-table-fold]').tap();
                assert(await row.locator('td[data-label="Software version"]').isVisible());
                await list.screenshot({path:out+'/expanded'+width+'.png'});
            }
            const health=row.locator('.signageHealth');
            assert.equal(await health.locator('.is-error').count(),2);
            assert.equal(await health.locator('.is-warning').count(),1);
            assert((await health.innerText()).includes('CPU 82 °C'));
            assert((await health.innerText()).includes('RAM 9% free'));
            assert(await health.evaluate(el=>el.scrollWidth<=el.clientWidth));
        }
        assert(await widget.evaluate(el=>el.scrollWidth<=el.clientWidth));
    }
    await render('directPlayback');
    const direct=root.locator('section.widget').filter({hasText:'Standalone PLAYER'}).last();
    assert(await direct.getByRole('button',{name:'Create playback link'}).isVisible());
    assert.equal(await root.getByText('Manual kiosk setup').count(),0);
    assert(await direct.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await direct.screenshot({path:out+'/direct'+width+'.png'});
    await render('standalone');
    assert.equal(await root.locator('cms-live-status').count(),0);
    assert.equal(await statusValue('Last reported on screen'),'Insel 03');
    assert.equal(await summary.getByText('Active on SERVER').count(),0);
    await summary.screenshot({path:out+'/standalone'+width+'.png'});
    await render('healthyPlayer');
    const healthy=readings;
    assert.equal(await healthy.locator('.signageReading.is-success').count(),4);
    assert.equal(await healthy.locator('.cmsIcon-clock').count(),0);
    assert((await healthy.innerText()).includes('40 °C'));
    await healthy.locator('xpath=ancestor::section[1]').screenshot({path:out+'/healthy-player'+width+'.png'});
    await render('offlineList');
    assert.equal(await statusValue('PLAYERS online'),'0 of 1');
    assert.equal(await root.locator('.signageHealth .cmsIcon-clock').count(),3);
    await render('offlineServer');
    await checkConnection('error','circle-exclamation',/^Offline since .+/);
    assert.equal(await statusValue('Device ID'),'fluxo-1001');
    assert.equal(await statusValue('Last reported content version'),'v10');
    assert.equal(await statusValue('PLAYERS online'),'Unavailable');
    await render('deliveryError');
    assert.equal(await statusValue('CMS delivery'),'Delivery failed');
    assert(await root.getByText('Transfer interrupted',{exact:true}).first().isVisible());
    await render('missingIdentity');
    assert.equal(await statusValue('Device ID'),'Not reported');
    for(const device of ['unseenPlayer','unseenServer']){
        await render(device);
        await checkConnection('warning','clock',/^Never seen$/);
    }
    await render('offlinePlayer');
    await checkConnection('error','circle-exclamation',/^Offline since .+/);
    const history=readings;
    assert.equal(await history.locator('.cmsIcon-clock').count(),3);
    assert.equal(await history.locator('.is-error').count(),2);
    assert((await history.innerText()).includes('Last reported CPU temperature'));
    await history.locator('xpath=ancestor::section[1]').screenshot({path:out+'/offline-player'+width+'.png'});
    await render('locked');
    assert.equal(await root.locator('details details').count(),0);
    assert.deepEqual(await root.locator('details > summary h2').allTextContents(),['PLAYER settings','Display and interaction','Manual kiosk setup']);
    assert(!/Change page scrolling|Advanced|Playback details/.test(await root.textContent()));
    assert(await root.locator('input[value="/insel_03/"]').isVisible());
    assert.equal(await root.locator('[data-operation]:enabled').count(),0);
    assert.equal(await root.locator('[data-on_click=maintenanceKey]').count(),0);
    assert(!/Older SERVER|Copy the key|10 minutes|older PLAYERS/.test(await root.textContent()));
    const checkPlayerLinks=async ()=>{
        const remote=root.locator('.signageRemote');
        assert.equal(await remote.locator('h2').innerText(),'PLAYER controls');
        assert.equal(await remote.locator('a[href*="cms-maintenance"],[data-on_click=revokeMaintenance]').count(),0);
        assert(!/On site or via the tunnel|local PLAYER link|open Screenshot locally/.test(await remote.innerText()));
        assert.equal(await remote.locator('a[href*="/1003/config/"]').count(),0);
    };
    await checkPlayerLinks();
    assert.equal(await root.locator('.signageHead a[href*="/1003/config/"]').count(),0);
    await shot('locked');
    await render('previousServer');
    assert((await root.getByRole('link',{name:'Open PLAYER Config'}).getAttribute('href')).endsWith('/config/1003/'));
    await render('linuxConfig');
    await checkPlayerLinks();
    assert((await root.getByRole('link',{name:'Open PLAYER Config'}).getAttribute('href')).endsWith('/1003/config/'));
    await render('androidPlayer');
    await checkPlayerLinks();
    assert((await root.getByRole('link',{name:'Open PLAYER Config'}).getAttribute('href')).endsWith('/1003/config/'));
    await toggle('player-settings');await toggle('player-display');
    // A real in-place update retains the focused ancestor chain and replaces siblings.
    const morph=async (view,selector)=>{
        await root.evaluate((el,{html,selector})=>{
            const field=el.querySelector(selector);
            field.focus();
            if(field.tagName==='TEXTAREA')field.value='Editing';
            const host=document.createElement('div');
            host.innerHTML=html;
            const old=[...el.childNodes];
            const keep=focusPath.keep(field,old,host);
            if(!keep)throw Error('Focus was lost');
            for(const node of old)if(!keep.chain.includes(node))node.remove();
            if(field!==document.activeElement || field.tagName==='TEXTAREA'&&field.value!=='Editing')throw Error('Editing interrupted');
        },{html:views[view],selector});
        await p.waitForTimeout(100);
    };
    await morph('androidPlayer','[data-advanced_group=player-settings] [data-field=name]');
    assert.deepEqual(await states(),['player-settings','player-display']);
    await morph('androidPlayer','[data-advanced_group=player-display] summary');
    assert.deepEqual(await states(),['player-settings','player-display']);
    await render('missingProject');
    assert.deepEqual(await states(),['player-settings','player-display']);
    assert((await root.locator('.signageRemote').innerText()).includes('Install the public project key on the PLAYER'));
    assert.equal(await root.locator('[data-operation]:enabled').count(),0);
    assert(await root.getByRole('button',{name:'Remove and disconnect'}).isVisible());
    await root.locator('[data-advanced_group=player-settings]').evaluate(el=>el.scrollIntoView({block:'start'}));
    await p.screenshot({path:out+'/settings'+width+'.png'});
    await toggle('player-settings');
    await render('wrong');
    assert.deepEqual(await states(),['player-display']);
    assert(await root.locator('[data-operation=screenshot]').isDisabled());
    for (const [view,kind] of [['usbServer','server'],['usbPlayer','player']]){
        await render(view);
        await toggle(kind+'-settings');
        const button=root.getByRole('button',{name:'Allow USB input'});
        assert.deepEqual(await button.evaluate(b=>[b.closest('[data-kind]').dataset.kind,b.dataset.instance]),[kind,'e'.repeat(64)]);
        assert(await button.isEnabled());
        if(kind==='player'){
            assert.equal(await root.locator('.signageUsb').count(),1);
            assert.match(await root.locator('.signageUsb').innerText(),/USB path 6-1\.1/);
        }
        const row=button.locator('xpath=ancestor::section[1]');
        assert.match(await row.innerText(),/Blocked/);
        if(width===1366)assert.equal(await row.evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(255, 255, 255)');
        assert((await row.innerText()).includes('Logitech USB Optical Mouse'));
        if(kind==='server'){
            const block=root.getByRole('button',{name:'Block USB input'});
            assert.equal(await block.getAttribute('data-instance'),'f'.repeat(64));
            assert.match(await block.locator('xpath=ancestor::section[1]').innerText(),/Allowed until unplugged/);
            await block.click({trial:true});
        }
        await button.evaluate(b=>b.addEventListener('click',()=>{
            const token=cmsFeedback.begin({event:{type:'click',target:b}},'put');
            const select=b.closest('details').querySelector('select');
            select.dataset.morphing='1';
            select.dispatchEvent(new Event('change',{bubbles:true}));
            delete select.dataset.morphing;
            cmsFeedback.finish(token,true);
        },{once:true}));
        if(width<1000)await button.tap();else await button.click();
        assert.equal(await button.evaluate(b=>cmsFeedback.hasChanges(b.closest('details'))),false,'USB must not flag settings as edited');
        assert.equal(await root.locator('.signageRemote [data-on_click=usbInput]').count(),0);
        await root.locator('[data-advanced_group='+kind+'-settings]').screenshot({path:out+'/'+view+width+'.png'});
        await toggle(kind+'-settings');
        for(const [suffix,op] of [['Allowed','Block USB input'],['Blocked','Allow USB input']]){
            await render(view+suffix);
            await toggle(kind+'-settings');
            const next=root.locator('[data-on_click=usbInput][data-instance="'+'e'.repeat(64)+'"]');
            assert.equal(await next.getAttribute('data-operation'),op);
            assert(await next.isEnabled());
            await next.locator('xpath=ancestor::section[1]').screenshot({path:out+'/'+view+suffix+width+'.png'});
            await toggle(kind+"-settings");
        }
    }
    await render('usbBlockedHub');
    await toggle('player-settings');
    await root.getByRole('button',{name:'Enable USB detection'}).click({trial:true});
    await toggle("player-settings");
    await render('usbEmpty');
    await toggle('player-settings');
    const deviceBox=root.locator('[data-advanced_group=player-settings]');
    await deviceBox.getByText(/directly to the PLAYER/).waitFor();
    assert.equal(await deviceBox.locator('[data-on_click=usbInput]').count(),0);
    const gaps=await deviceBox.evaluate(box=>{
        const form=box.querySelector('form[action=maintenanceLabel]');
        const button=form.querySelector('button').getBoundingClientRect();
        return [button.top-form.querySelector('small').getBoundingClientRect().bottom,
            form.nextElementSibling.querySelector('h3').getBoundingClientRect().top-button.bottom];
    });
    assert(gaps[0]>=6 && gaps[0]<=20 && gaps[1]>gaps[0],JSON.stringify(gaps));
    await deviceBox.screenshot({path:out+'/usbEmpty'+width+'.png'});
    await toggle('player-settings');
    await render('pointerUnknown');
    const interaction=root.locator('[data-advanced_group=player-display]');
    await interaction.getByText(/Pointer status unavailable/).waitFor({state:'attached'});
    assert.equal(await interaction.locator('input[name=pointer]').count(),0);
    await render('pointerShown');
    const shown=interaction.locator('input[name=pointer]');
    assert(await shown.isChecked());
    assert.equal(await shown.getAttribute('data-operation'),'pointerOff');
    if(!await interaction.evaluate(el=>el.open))await toggle('player-display');
    await interaction.screenshot({path:out+'/pointer'+width+'.png'});
    await render('routine');
    assert.equal(await root.locator('[data-operation]:enabled').count(),8);
    assert.equal(await root.locator('select[name=mode]').count(),1);
    for (const action of ['play','reload']) assert(await root.locator('[data-operation='+action+']').isEnabled());
    assert(await root.locator('[data-operation=label]').isEnabled());
    const resolution=root.getByRole('combobox',{name:'Resolution',exact:true});
    const rate=root.getByRole('combobox',{name:'Refresh rate',exact:true});
    const rotation=root.getByRole('combobox',{name:'System rotation',exact:true});
    const signal=root.locator('form[data-signal]');
    const displayData=()=>signal.evaluate(form=>Object.fromEntries(new FormData(form)));
    assert(await resolution.isEnabled() && await rate.isEnabled());
    assert.equal(await resolution.inputValue(),'2560x1440');
    assert.match(await resolution.locator('option:checked').innerText(),/2560 × 1440 px \(16:9\)/);
    assert.equal(await rate.inputValue(),'2560x1440:59950');
    assert.equal(await rotation.inputValue(),'1');
    assert.deepEqual(await rotation.locator('option').allTextContents(),['0°','90°','180°','270°']);
    await rotation.selectOption('2');
    assert.deepEqual(await displayData(),{resolution:'2560x1440',mode:'2560x1440:59950',rotation:'2'});
    const pointer=root.locator('input[name=pointer]');
    assert.equal(await pointer.getAttribute('data-operation'),'pointerOn');
    const pointerToggle=pointer.locator('..').locator(':scope > div');
    if(width<1000) await pointerToggle.tap(); else await pointerToggle.click();
    assert(await pointer.isChecked());
    const scrolling=root.locator('input[name=scrolling]');
    assert(await scrolling.isChecked());
    assert.equal(await scrolling.getAttribute('data-operation'),'scrollOff');
    const toggleScroll=scrolling.locator('..').locator(':scope > div');
    if(width<1000) await toggleScroll.tap(); else await toggleScroll.click();
    assert(!(await scrolling.isChecked()));
    await root.locator('select[name=rotation]').selectOption('1');
    await root.locator('[data-advanced_group=player-display]').screenshot({path:out+'/interaction'+width+'.png'});
    await shot('routine');
    await checkPlayerLinks();
    await root.locator('.signageRemote').evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
    await root.locator('.signageRemote').screenshot({path:out+'/control'+width+'.png'});
    await root.locator('[data-advanced_group=player-display]').screenshot({path:out+'/switches'+width+'.png'});
    await render('active');
    await checkPlayerLinks();
    assert.deepEqual(await states(),['player-display']);
    assert.equal(await root.locator('[data-operation]:enabled').count(),8);
    await toggle('player-settings');
    const deviceName=root.locator('form[action=maintenanceLabel]');
    const cmsName=root.locator('[data-field=name]');
    const saved=await cmsName.inputValue();
    await deviceName.locator('input').fill('Gallery screen');
    await deviceName.evaluate(form=>form.onsubmit=e=>{e.preventDefault();window.order=new FormData(form).get('deviceName')});
    await deviceName.locator('button').click();
    assert.equal(await p.evaluate(()=>window.order),'Gallery screen');
    assert.equal(await cmsName.inputValue(),saved);
    await toggle('player-settings');
    assert(await root.locator('form[action=maintenanceDisplay] button').isEnabled());
    await root.locator('select[name=rotation]').selectOption('1');
    for (let turn=0;turn<4;turn++) {
        await render('turn'+turn);
        assert.equal(await rotation.inputValue(),String(turn));
        assert.equal(await rotation.locator('option:checked').innerText(),turn*90+'°');
    }
    await render('auto');
    assert.equal(await rotation.inputValue(),'3');
    assert.equal(await resolution.inputValue(),'auto');
    assert.equal(await rate.inputValue(),'auto');
    await render('active');
    assert(await resolution.isEnabled() && await rate.isEnabled());
    assert.equal(await rate.locator('option:checked').innerText(),'59.95 Hz');
    await rate.selectOption('2560x1440:60000');
    await rotation.selectOption('0');
    assert.deepEqual(await displayData(),{resolution:'2560x1440',mode:'2560x1440:60000',rotation:'0'});
    await resolution.selectOption('1920x1080');
    assert.equal(await rate.locator('option').count(),1);
    assert.equal(await rate.inputValue(),'1920x1080:1114636288');
    await resolution.selectOption('custom');
    assert(!(await rate.isVisible()));
    assert(!(await signal.evaluate(form=>form.checkValidity())));
    for (const [name,value] of [['width','2560'],['height','1440'],['hz','59.95']]) await signal.locator('input[name='+name+']').fill(value);
    assert(await signal.evaluate(form=>form.checkValidity()));
    assert.deepEqual(await displayData(),{resolution:'custom',mode:'custom',rotation:'0',width:'2560',height:'1440',hz:'59.95'});
    await root.locator('[data-advanced_group=player-display]').screenshot({path:out+'/custom'+width+'.png'});
    await resolution.selectOption('auto');
    assert.deepEqual(await displayData(),{resolution:'auto',mode:'auto',rotation:'0'});
    await render('active');
    await shot('active');
    await root.locator('[data-advanced_group=player-display]').evaluate(el=>el.scrollIntoView({block:'start'}));
    await p.screenshot({path:out+'/display'+width+'.png'});
    assert(await root.evaluate(el=>el.scrollWidth<=el.clientWidth));
    const operate=async target=>width<1000 ? target.tap() : target.click();
    const capture=root.getByRole('button',{name:'Take screenshot'});
    const preview=p.locator('dialog[data-screenshot]');
    // Delay the signed response. The dialog must already be visible before it arrives.
    await operate(capture);
    await preview.locator('.cmsIcon-loader-2.cmsIcon-spin').waitFor();
    await root.evaluate((el,html)=>{el.innerHTML=html},views.active.replace('<cms-maintenance-window ', '<cms-maintenance-window data-capture-error '));
    await preview.waitFor({state:'detached'});
    await operate(capture);
    await preview.locator('.cmsIcon-loader-2.cmsIcon-spin').waitFor();
    assert.equal(await root.locator('[data-show-screenshot]').count(),0);
    await render('pending');
    await preview.locator('.cmsIcon-loader-2.cmsIcon-spin').waitFor();
    await render('pending');
    assert.equal(await preview.count(),1);
    assert(await preview.locator('.cmsIcon-loader-2').evaluate(icon=>{
        const style=getComputedStyle(icon);
        const probe=document.createElement('span');
        probe.style.color='var(--cmsHighlightColor)';
        icon.after(probe);
        const expected=getComputedStyle(probe).color;
        probe.remove();
        return style.color===expected && style.animationName==='icon-spin'
            && getComputedStyle(icon,'::before').maskImage.includes('loader-2.svg');
    }));
    assert.equal(await p.locator('.cmslightbox:not(dialog[data-relay-live]),.HTMLeditorMenu').count(),0);
    assert.equal(await preview.getByText('Open approvals').count(),0);
    await p.evaluate(()=>{
        const header=document.createElement('div');
        header.className='cmsMobileHeader';
        document.body.prepend(header);
    });
    assert.equal(await preview.locator('[download]').count(),0);
    await p.screenshot({path:out+'/capturing'+width+'.png'});
    assert.equal(await root.locator('[data-operation]:enabled').count(),0);
    await p.waitForTimeout(3200);
    assert.deepEqual(await p.evaluate(()=>window.calls),[]);
    await render('result');
    await preview.locator('[download]:visible').waitFor();
    const image=preview.locator('img[alt="Current PLAYER output"]');
    assert(await image.evaluate(img=>img.naturalWidth===1440 && img.naturalHeight===2560));
    assert(await preview.evaluate(el=>el.scrollWidth<=el.clientWidth && el.querySelector('section').scrollWidth<=el.querySelector('section').clientWidth));
    await p.screenshot({path:out+'/preview'+width+'.png'});
    const [download]=await Promise.all([p.waitForEvent('download'),operate(preview.locator('[download]'))]);
    assert.match(download.suggestedFilename(),/^fluxo-1003-\d{8}-\d{6}Z\.jpg$/);
    assert.equal(readFileSync(await download.path()).toString('base64'),(await image.getAttribute('src')).split(',')[1]);
    await operate(preview.getByRole('button',{name:'Close'}));
    await preview.waitFor({state:'hidden'});
    await p.evaluate(()=>document.querySelector('.cmsMobileHeader').remove());
    await p.waitForTimeout(70);
    await render('result');
    assert(await preview.isHidden());
    assert.equal(await root.locator('.cmslightbox').count(),0);
    await operate(capture);
    await preview.locator('.cmsIcon-loader-2.cmsIcon-spin').waitFor();
    assert.equal(await preview.locator('img,[download]').count(),0);
    await p.keyboard.press('Escape');
    await preview.waitFor({state:'detached'});
    await render('pending');
    await render('result');
    assert(await preview.isHidden(),'result must not reopen a dismissed preview');
    await operate(capture);
    await render('failing');
    await render('failed');
    await preview.getByText(/Capture failed/).waitFor();
    assert.equal(await preview.locator('img,[download]').count(),0);
    await operate(preview.getByRole('button',{name:'Close'}));
    await p.waitForTimeout(70);
    await operate(capture);
    await render('pending');
    await root.evaluate((el,html)=>{el.innerHTML=html},views.result.replace(/data-image="\d+"/,'data-image="1"'));
    await preview.locator('[download]:visible').waitFor();
    await root.getByText(/Screenshot no longer available/).waitFor();
    assert.equal(await p.locator('dialog[data-screenshot], [data-show-screenshot], [download]').count(),0);
    assert.deepEqual(await states(),['player-display']);
    const shortened=views.result.replace(/data-seconds="\d+"/,'data-seconds="1"');
    await root.evaluate((el,html)=>{el.innerHTML=html},shortened);
    await root.getByText(/Maintenance ended/).waitFor();
    assert.equal(await root.locator('[data-operation]:enabled').count(),0);
    assert.equal(await root.locator('img').count(),0);
    await toggle('player-manual');
    await render('server');
    assert.deepEqual(await states(),[]);
    assert.equal(await root.locator('details details').count(),0);
    await shot('server');
    assert.equal(await root.locator('[data-advanced_group=server-manual]').count(),0);
    const check=root.getByRole('button',{name:'Check for PLAYERS',exact:true});
    const add=root.getByRole('button',{name:'Add manually',exact:true});
    const manual=root.getByRole('dialog',{name:'Add a kiosk browser'});
    assert(await check.evaluate(b=>b.classList.contains('submit') && b.dataset.on_click==='discoverPlayers'));
    await root.evaluate(el=>{
        window.manualCalls=[];
        el.addEventListener('click',e=>{
            const button=e.target.closest('[data-on_click=discoverPlayers],[data-on_click=addPlayer]');
            if(button)manualCalls.push([button.dataset.on_click,button.dataset.server_id||button.closest('[data-kind]').dataset.object_id]);
        });
    });
    assert.equal(await root.locator('.cmslightbox').count(),0);
    await operate(check);
    await check.locator('xpath=ancestor::section[1]').screenshot({path:out+'/players'+width+'.png'});
    await operate(add);
    await manual.waitFor();
    assert.match(await manual.innerText(),/Manual kiosk setup/);
    assert(await manual.evaluate(dialog=>{
        const main=dialog.querySelector('main');
        return parseFloat(getComputedStyle(main).paddingLeft)>8 && main.scrollWidth<=main.clientWidth
            && getComputedStyle(main.querySelector('ol li')).listStyleType==='decimal';
    }),'inset and numbered manual instructions '+width);
    await p.screenshot({path:out+'/manual'+width+'.png'});
    await operate(manual.getByRole('button',{name:'Close'}));
    await manual.waitFor({state:'hidden'});
    await root.locator('.cmslightbox').waitFor({state:'detached'});
    await operate(add);
    await p.keyboard.press('Escape');
    await manual.waitFor({state:'hidden'});
    await root.locator('.cmslightbox').waitFor({state:'detached'});
    assert.deepEqual(await p.evaluate(()=>manualCalls),[['discoverPlayers','7']]);
    await operate(add);
    await operate(manual.getByRole('button',{name:'Create PLAYER'}));
    await manual.waitFor({state:'hidden'});
    await root.locator('.cmslightbox').waitFor({state:'detached'});
    assert.deepEqual(await p.evaluate(()=>manualCalls),[['discoverPlayers','7'],['addPlayer','7']]);
    assert(await root.locator('.signageRemote').getByRole('heading',{name:'CMS maintenance'}).isVisible());
    for(const group of ['server-settings','versions','server-terminal','activity'])await toggle(group);
    const settings=root.locator('[data-advanced_group=server-settings]');
    assert(await settings.getByRole('button',{name:'Remove and disconnect'}).isDisabled());
    assert.equal(await settings.locator('[data-field=autoActivate]').count(),0);
    assert(!/Content delivery/.test(await settings.innerText()));
    assert.deepEqual(await settings.locator('section.widget > header h3').allTextContents(),['CMS settings','Device settings']);
    assert.equal(await settings.locator('textarea,[data-field=vpnAddress]').count(),0);
    assert.equal(await settings.locator('[data-field=name]').inputValue(),'Museum');
    assert(await settings.locator('[data-field=hub]').isVisible());
    assert(await settings.locator('input[readonly][value="10.26.5.12"]').isVisible());
    assert(await settings.locator('input[readonly][value="fluxo-1001"]').isVisible());
    assert(await settings.evaluate(el=>{
        const inner=el.querySelector('section.widget');
        return getComputedStyle(inner).backgroundColor !== getComputedStyle(el).backgroundColor
            && ['header','main'].every(tag=>getComputedStyle(inner.querySelector(tag)).backgroundColor==='rgba(0, 0, 0, 0)');
    }));
    await settings.screenshot({path:out+'/serverSettings'+width+'.png'});
    const versions=root.locator('[data-advanced_group=versions]');
    const policy=versions.locator('select[data-field=autoActivate]');
    assert.equal(await policy.getAttribute('data-on_change'),'saveField');
    assert.equal(await policy.inputValue(),'0');
    await policy.selectOption('1');
    assert.equal(await policy.inputValue(),'1');
    await versions.screenshot({path:out+'/versionsPolicy'+width+'.png'});
    await morph('server','[data-advanced_group=server-settings] [data-field=name]');
    assert.deepEqual(await states(),['server-settings','versions','server-terminal','activity']);
    await render('several');
    const connection=root.locator('.signageRemote');
    assert.equal(await connection.locator('a.ajax,[data-operation]').count(),0);
    const disable=connection.getByRole('button',{name:'Disable remote control'});
    assert(await disable.isEnabled());
    assert.match(await disable.getAttribute('data-binding'),/^[a-f0-9]{32}$/);
    assert.equal(await disable.getAttribute('data-on_click'),'revokeMaintenance');
    assert.equal(await disable.evaluate(b=>b.closest('[data-kind]').dataset.object_id),'7');
    await disable.evaluate(b=>{
        b.scrollIntoView({block:'center',behavior:'instant'});
        b.addEventListener('click',()=>window.revocation=b.dataset.binding,{once:true});
    });
    await operate(disable);
    assert.equal(await p.evaluate(()=>window.revocation),await disable.getAttribute('data-binding'));
    await connection.screenshot({path:out+'/targets'+width+'.png'});
    const configOrder=async (name, data)=>{
        const form=root.locator('form[action=configureServer]').filter({has:p.locator('input[name=operation][value="'+name+'"]')});
        assert(await form.isVisible(),name);
        for(const [key,value] of Object.entries(data)){
            const field=form.locator('[name="'+key+'"]');
            if(key==='player') await field.selectOption(value);
            else await field.fill(value);
        }
        await form.evaluate(el=>el.addEventListener('submit',e=>{
            e.preventDefault(); window.submitted=Object.fromEntries(new FormData(el));
        },{once:true}));
        await operate(form.locator('button'));
        const actual=await p.evaluate(()=>window.submitted);
        assert.equal(actual.operation,name);
        assert.equal(actual.binding,await disable.getAttribute('data-binding'));
        for(const [key,value] of Object.entries(data))assert.equal(actual[key],value);
    };
    await configOrder('End extended maintenance',{});
    await settings.screenshot({path:out+'/deviceSettings'+width+'.png'});
    await configOrder('Save SERVER name',{name:'Test SERVER'});
    assert.equal(await settings.locator('[data-field=name]').inputValue(),'Museum');
    await toggle('server-network');
    const network=root.locator('[data-advanced_group=server-network]');
    await configOrder('Save feed',{name:'news',url:'https://news.example.org/feed.json',minutes:'15'});
    await configOrder('Remove feed',{});
    await configOrder('Set PLAYER website',{player:'1004:'+'b'.repeat(64),url:'https://gallery.example.org/',hosts:'images.example.org'});
    await configOrder('Remove PLAYER website',{});
    await configOrder('Revoke internet access',{});
    assert(await root.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await network.evaluate(el=>el.scrollIntoView({block:'start',behavior:'instant'}));
    await p.waitForTimeout(300);
    await network.screenshot({path:out+'/network'+width+'.png'});
    await p.setViewportSize({width,height:1700});
    await network.evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
    await p.waitForTimeout(300);
    await network.screenshot({path:out+'/networkFull'+width+'.png'});
    await p.setViewportSize({width,height:930});
    await toggle('server-network');
    await render('revokePending');
    assert(await disable.isDisabled());
    assert(await connection.getByText(/Waiting for passkey/).isVisible());
    assert.equal(await connection.locator('[data-pending]').getAttribute('data-server'),'7');
    await render('revokeApplied');
    assert.equal(await disable.count(),0);
    assert(await connection.getByText('Remote control off').isVisible());
    await render('activeServer');
    assert.deepEqual(await states(),['server-settings','versions','server-terminal','activity']);
    assert.equal(await connection.locator('a.ajax,[data-operation]').count(),0);
    assert(await connection.getByText(/fluxo-1003 · Until/).isVisible());
    await shot('serverOpen');
    assert(await root.evaluate(el=>el.scrollWidth<=el.clientWidth));
    assert.deepEqual(await p.evaluate(()=>window.calls),[]);
    await render('locked');
    assert.deepEqual(await states(),['player-display','player-manual']);
    await p.close();
    console.log('PASS device disclosures, locked, access, screenshot, server',width);
 }
 assert.deepEqual(errors,[]);
 console.log('PASS no page or browser console errors');
} finally { await browser.close(); }
