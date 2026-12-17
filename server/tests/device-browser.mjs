// From signage, with an empty scratch directory and FLUXO_WEBAUTHN_AUTOLOAD.
import { readFileSync, readdirSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import assert from 'node:assert/strict';
const {chromium} = await import(process.env.FLUXO_PLAYWRIGHT_MODULE || 'playwright');
const out=process.argv[2];
const views=JSON.parse(execFileSync('php',['server/tests/device-fixture.php',process.env.FLUXO_WEBAUTHN_AUTOLOAD,
    mkdtempSync(out+'/fixture-')+'/project'],{encoding:'utf8'}));
const cssDir='../system/public/css/';
const css=readdirSync(cssDir).filter(x=>x.endsWith('.css')).sort().map(x=>readFileSync(cssDir+x,'utf8')).join('\n')
    +readFileSync('panels/admin/015_signage/signage.css','utf8');
const errors=[];
const browser=await chromium.launch({channel:'chrome'});
try {
 for(const width of [1366,820,390]){
    const p=await browser.newPage({viewport:{width,height:930},hasTouch:width<1000});
    p.setDefaultTimeout(4500);
    p.on('pageerror',err=>errors.push(err.message));
    p.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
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
    const render=async name=>{
        await root.evaluate((el,html)=>{el.innerHTML=html},views[name]);
        await root.locator('.tableScroll').evaluateAll(boxes=>boxes.forEach(sys.fitTables.fit));
        await root.locator('.summaryToggle').first().waitFor({state:'attached'});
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
        assert.equal(await root.locator('.signageMetrics .signageReading.is-error').count(),2);
        assert.equal(await root.locator('.signageMetrics .signageReading.is-warning').count(),1);
        assert.equal(new Set(await metrics.evaluateAll(els=>els.map(e=>getComputedStyle(e).color))).size,3);
        const widget=metrics.first().locator('xpath=ancestor::section[1]');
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
    await render('standalone');
    assert.equal(await root.locator('cms-live-status').count(),0);
    assert.equal(await statusValue('Last reported on screen'),'Insel 03');
    assert.equal(await summary.getByText('Active on SERVER').count(),0);
    await summary.screenshot({path:out+'/standalone'+width+'.png'});
    await render('healthyPlayer');
    const healthy=root.locator('.signageMetrics');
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
    const history=root.locator('.signageMetrics');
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
        assert(!/On site or via the tunnel|local PLAYER link|open Screenshot locally/.test(await remote.innerText()));
        assert.equal(await remote.locator('a[href*="/config/1003/"]').count(),0);
    };
    await checkPlayerLinks();
    assert.equal(await root.locator('.signageHead a[href*="/config/1003/"]').count(),0);
    await shot('locked');
    await render('androidPlayer');
    await checkPlayerLinks();
    assert((await root.getByRole('link',{name:'Open PLAYER Config'}).getAttribute('href')).endsWith('/config/1003/'));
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
    await morph('androidPlayer','[data-advanced_group=player-settings] textarea');
    assert.deepEqual(await states(),['player-settings','player-display']);
    await morph('androidPlayer','[data-advanced_group=player-display] summary');
    assert.deepEqual(await states(),['player-settings','player-display']);
    await render('missingProject');
    assert.deepEqual(await states(),['player-settings','player-display']);
    assert((await root.locator('.signageRemote').innerText()).includes('Install the public project key on the PLAYER'));
    assert.equal(await root.locator('[data-operation]:enabled').count(),0);
    assert(await root.getByRole('button',{name:'Remove from CMS'}).isVisible());
    await root.locator('[data-advanced_group=player-settings]').evaluate(el=>el.scrollIntoView({block:'start'}));
    await p.screenshot({path:out+'/settings'+width+'.png'});
    await toggle('player-settings');
    await render('wrong');
    assert.deepEqual(await states(),['player-display']);
    assert(await root.locator('[data-operation=screenshot]').isDisabled());
    for (const [view,kind] of [['usbServer','server'],['usbPlayer','player']]){
        await render(view);
        const button=root.getByRole('button',{name:'Allow USB input'});
        assert.deepEqual(await button.evaluate(b=>[b.closest('[data-kind]').dataset.kind,b.dataset.instance]),[kind,'e'.repeat(64)]);
        assert(await button.isEnabled());
        await button.click({trial:true});
        await shot(view);
    }
    await render('routine');
    assert.equal(await root.locator('[data-operation]:enabled').count(),5);
    assert.equal(await root.locator('select[name=mode]').count(),0);
    for (const action of ['play','reload','label']) assert(await root.locator('[data-operation='+action+']').isDisabled());
    const resolution=root.getByRole('combobox',{name:'Resolution',exact:true});
    const rate=root.getByRole('combobox',{name:'Refresh rate',exact:true});
    const rotation=root.getByRole('combobox',{name:'System rotation',exact:true});
    const signal=root.locator('form[data-signal]');
    const displayData=()=>signal.evaluate(form=>Object.fromEntries(new FormData(form)));
    assert(await resolution.isDisabled() && await rate.isDisabled());
    assert.equal(await resolution.inputValue(),'2560x1440');
    assert.equal(await rate.inputValue(),'2560x1440:59950');
    assert.equal(await rotation.inputValue(),'1');
    assert.deepEqual(await rotation.locator('option').allTextContents(),['0°','90°','180°','270°']);
    await rotation.selectOption('2');
    assert.deepEqual(await displayData(),{mode:'2560x1440:59950',rotation:'2'});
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
    await shot('routine');
    await root.locator('.signageRemote').screenshot({path:out+'/control'+width+'.png'});
    await root.locator('[data-advanced_group=player-display]').screenshot({path:out+'/switches'+width+'.png'});
    await render('active');
    await checkPlayerLinks();
    assert.deepEqual(await states(),['player-display']);
    assert.equal(await root.locator('[data-operation]:enabled').count(),8);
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
    await preview.locator('.spinner').waitFor();
    await root.evaluate((el,html)=>{el.innerHTML=html},views.active.replace('<cms-maintenance-window ', '<cms-maintenance-window data-capture-error '));
    await preview.waitFor({state:'detached'});
    await operate(capture);
    await preview.locator('.spinner').waitFor();
    assert.equal(await root.locator('[data-show-screenshot]').count(),0);
    await render('pending');
    await preview.locator('.spinner').waitFor();
    await render('pending');
    assert.equal(await preview.count(),1);
    await p.evaluate(()=>{
        const header=document.createElement('div');
        header.className='cmsMobileHeader';
        document.body.prepend(header);
    });
    assert.equal(await preview.locator('[download]').count(),0);
    await p.screenshot({path:out+'/capturing'+width+'.png'});
    assert.equal(await root.locator('[data-operation]:enabled').count(),0);
    await p.waitForFunction(()=>window.calls.length===1);
    assert.deepEqual(await p.evaluate(()=>window.calls),[['maintenanceResult','8',true]]);
    await render('result');
    await preview.locator('[download]:visible').waitFor();
    const image=preview.locator('img[alt="Current PLAYER output"]');
    assert(await image.evaluate(img=>img.naturalWidth===1280));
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
    await preview.locator('.spinner').waitFor();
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
    assert(await root.getByText('Use SERVER Config on the local network',{exact:false}).isVisible());
    for(const group of ['server-settings','versions','server-terminal','activity'])await toggle(group);
    const settings=root.locator('[data-advanced_group=server-settings]');
    assert.equal(await settings.locator('[data-field=autoActivate]').count(),0);
    assert(!/Content delivery/.test(await settings.innerText()));
    await settings.screenshot({path:out+'/serverSettings'+width+'.png'});
    const versions=root.locator('[data-advanced_group=versions]');
    const policy=versions.locator('select[data-field=autoActivate]');
    assert.equal(await policy.getAttribute('data-on_change'),'saveField');
    assert.equal(await policy.inputValue(),'0');
    await policy.selectOption('1');
    assert.equal(await policy.inputValue(),'1');
    await versions.screenshot({path:out+'/versionsPolicy'+width+'.png'});
    await morph('server','[data-advanced_group=server-settings] textarea');
    assert.deepEqual(await states(),['server-settings','versions','server-terminal','activity']);
    await render('several');
    const links=root.locator('.signageRemote a.ajax');
    assert.equal(await links.count(),2);
    assert.deepEqual(await links.evaluateAll(list=>list.map(a=>[a.search,a.querySelector('small').textContent])),[['?player=8','fluxo-1003'],['?player=9','fluxo-1004']]);
    await root.locator('.signageRemote').screenshot({path:out+'/targets'+width+'.png'});
    await render('activeServer');
    assert.deepEqual(await states(),['server-settings','versions','server-terminal','activity']);
    assert((await p.getByText('Control Insel 03').locator('..').getAttribute('href')).endsWith('?player=8'));
    await shot('serverOpen');
    assert(await root.evaluate(el=>el.scrollWidth<=el.clientWidth));
    assert.deepEqual(await p.evaluate(()=>window.calls),[['maintenanceResult','8',true]]);
    await render('locked');
    assert.deepEqual(await states(),['player-display','player-manual']);
    await p.close();
    console.log('PASS device disclosures, locked, access, screenshot, server',width);
 }
 assert.deepEqual(errors,[]);
} finally { await browser.close(); }
