/** Invoked by smoke_player_settings against its temporary Caddy CA and Linux fixture. */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const testPassword = readFileSync(0,'utf8');
const {chromium} = await import(process.env.FLUXO_PLAYWRIGHT_MODULE || 'playwright');
const [, , url, out] = process.argv;
const browser = await chromium.launch({channel:'chrome', args:[
    '--no-proxy-server', '--host-resolver-rules=MAP '+new URL(url).hostname+' 127.0.0.1'
]});
const errors=[];
try {
    for(const width of [1366,820,390]){
        const page=await browser.newPage({viewport:{width,height:900},hasTouch:width<1000,ignoreHTTPSErrors:true});
        page.setDefaultTimeout(5000);
        page.on('pageerror',err=>errors.push(err.message));
        page.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text())});
        await page.goto(url);
        await page.fill('#code','123456');
        await page.click('#login button.primary');
        await page.locator('#admin-toggle').waitFor();
        assert.equal(page.url(),url);
        assert.equal(await page.locator('#identity').textContent(),'Device ID · fluxo-1002');
        assert(await page.locator('#certificate').isVisible());
        await page.reload();
        await page.locator('#admin-toggle').waitFor();
        await page.check('#scroll');
        await page.uncheck('#scroll');
        await page.locator('#feedback.status-good').waitFor();
        await page.check('#cursor');
        await page.getByText('Saved · Pointer visible').waitFor();
        await page.uncheck('#cursor');
        await page.getByText('Saved · Pointer hidden').waitFor();
        assert(await page.isVisible('#take'));
        assert(await page.isEnabled('#resolution'));
        assert.equal(await page.locator('#resolution option[value=custom]').count(),0);
        await page.click('#display > summary');
        await page.selectOption('#resolution','1366x768');
        assert.equal(await page.inputValue('#rate'),'60');
        await page.click('#display > summary');
        await page.click('#admin-toggle');
        await page.fill('#admin-password','discard');
        await page.click('#unlock button[type=button]');
        await page.waitForFunction(()=>!document.getElementById('admin-password').value);
        await page.click('#admin-toggle');
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        await page.screenshot({path:out+'/linux'+width+'.png',fullPage:true});
        await page.fill('#admin-password',testPassword);
        await page.click('#unlock button.primary');
        await page.locator('#restricted').waitFor();
        assert(await page.locator('#url').evaluate(el=>el.readOnly));
        await page.click('#device-settings > summary');
        const apply=page.locator('#usb-form button.primary');
        await page.getByRole('button',{name:'Allow USB input'}).waitFor();
        assert.equal(await page.locator('#instance option').count(),1);
        assert.match(await page.locator('#instance option').textContent(),/Logitech Mouse/);
        assert.match(await page.locator('#usb-info').innerText(),/Logitech USB Optical Mouse · USB path 6-1\.1 · USB ID 046d:c077 · Blocked/);
        await apply.click();
        await page.getByRole('button',{name:'Block USB input'}).waitFor();
        await page.locator('#usb-form .status-good').waitFor();
        await page.locator('#device-settings').screenshot({path:out+'/usb'+width+'.png'});
        await apply.click();
        await page.getByRole('button',{name:'Allow USB input'}).waitFor();
        await page.click('#display > summary');
        assert.match(await page.locator('#monitor-info').innerText(),/Samsung SMS24A450/);
        assert.match(await page.locator('#resolution option:checked').innerText(),/16:10/);
        await page.selectOption('#resolution','1366x768');
        assert.match(await page.locator('#resolution option:checked').innerText(),/16:9/);
        assert.equal(await page.locator('#rate').inputValue(),'60');
        await page.locator('#display').screenshot({path:out+'/display'+width+'.png'});
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        await page.reload();
        await page.locator('#restricted').waitFor();
        await page.click('#admin-toggle');
        await page.locator('#restricted').waitFor({state:'hidden'});
        await page.click('#logout');
        await page.getByText(/Signed out/).waitFor();
        await page.close();
        console.log('PASS PLAYER Config, PIN, admin, logout',width);
    }
} finally {
    await browser.close();
    assert.deepEqual(errors,[]);
}
