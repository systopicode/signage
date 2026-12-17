/** Invoked by smoke_player_settings against its temporary Caddy CA and Linux fixture. */
import assert from 'node:assert/strict';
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
        await page.click('#admin-toggle');
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        await page.screenshot({path:out+'/linux'+width+'.png',fullPage:true});
        await page.fill('#admin-password','fixture-pin-1234');
        await page.click('#unlock button');
        await page.locator('#restricted').waitFor();
        assert(await page.locator('#url').evaluate(el=>el.readOnly));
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
