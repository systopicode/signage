<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>fluxo PLAYER</title>
<style nonce="<?= $nonce ?>">
body{margin:0;display:grid;place-items:center;height:100dvh;background:#171c1e;color:white;font:18px system-ui;user-select:none;-webkit-touch-callout:none}
iframe{position:fixed;inset:0;width:100%;height:100%;border:0;background:#171c1e}
</style>
<body><div role="status">Connecting to CMS…</div>
<script nonce="<?= $nonce ?>">
const originUrl = <?= json_encode($origin, JSON_HEX_TAG) ?>;
const secret = location.hash.slice(1);
const statusBox = document.querySelector('[role=status]');
let lastReport = 0, playing = 0, pending, current, timeout, socket, retry, attempt=0, busy=false, again=false, denied=false;
let renewed = false;
function listen(events) {
    if (!events || socket || denied) return;
    const url = new URL(events.path, 'wss://'+location.host);
    if(url.protocol!=='wss:' || url.host!==location.host) return;
    let expired=false;
    const ws=socket=new WebSocket(url);
    ws.onopen=()=>ws.send(JSON.stringify({id:1,connect:{token:events.token}}));
    ws.onmessage=({data})=>{
        for(const line of data.trim().split('\n')){
            const msg=JSON.parse(line);
            if(!Object.keys(msg).length) {
                ws.send('{}');
                if(Date.now()-lastReport>=50000) report();
            }
            else if(msg.error) { expired=msg.error.code===109; ws.close(); }
            else if(msg.connect) {
                attempt=0;
                renewed=false;
                check(); // Close the gap between the initial snapshot and subscription.
            } else if(msg.push?.channel===events.channel && msg.push.pub?.data?.type==='reload') check();
        }
    };
    ws.onclose=event=>{
        socket=null;
        if(denied) return;
        if(expired || event.code===3005 || event.code===3500) {
            if(renewed) {
                statusBox.textContent="Connection expired. Reload to reconnect.";
                return;
            }
            renewed=true;
            check();
            return;
        }
        retry=setTimeout(()=>listen(events),Math.min(30000,1000*2**attempt++));
    };
}
function revoke(){
    denied=true;
    clearTimeout(retry);
    socket?.close();
    discard();
    current?.remove();
    statusBox.textContent='Access denied. Check the PLAYER link in the CMS.';
}
async function report(){
    if(denied || !socket || socket.readyState!==WebSocket.OPEN) return;
    lastReport=Date.now();
    try {
        const response=await fetch(location.pathname,{method:'POST',credentials:'omit',redirect:'error',
            signal:AbortSignal.timeout(8000),headers:{'X-Fluxo-Screen':secret,'X-Fluxo-Playing':String(playing),'X-Fluxo-Report':'1'}});
        if(response.status===403) revoke();
    } catch {}
}

function discard() {
    clearTimeout(timeout);
    pending?.remove();
    pending = null;
}
window.addEventListener('message', event => {
    if (!pending || event.origin !== originUrl || event.source !== pending.contentWindow ||
        event.data !== 'fluxo:page-ready') return;
    clearTimeout(timeout);
    current?.remove();
    current = pending;
    pending = null;
    current.style.visibility = 'visible';
    statusBox.textContent = '';
    playing = Number(current.dataset.version);
    report();
});
async function check() {
    if(denied) return;
    if(busy){again=true;return;}
    busy=true;
    try {
        const response = await fetch(location.pathname, {
            method:'POST', credentials:'omit', redirect:'error', cache:'no-store',
            signal:AbortSignal.timeout(12000),
            headers:{'X-Fluxo-Screen':secret, 'X-Fluxo-Playing':String(playing)}
        });
        if (response.status === 403) return revoke();
        if (!response.ok) throw Error();
        const {version,src,events} = await response.json();
        if(denied) return;
        listen(events);
        if (!version) {
            statusBox.textContent = 'Connected. Waiting for the first publication.';
        } else if (version !== playing && version !== Number(pending?.dataset.version) && new URL(src).origin === originUrl) {
            discard();
            statusBox.textContent = 'Loading content…';
            pending = document.createElement('iframe');
            pending.title = 'PLAYER';
            pending.sandbox = 'allow-scripts allow-same-origin';
            pending.allow = 'autoplay';
            pending.style.visibility = 'hidden';
            pending.dataset.version = version;
            pending.src = src;
            document.body.append(pending);
            timeout = setTimeout(() => {
                discard();
                statusBox.textContent = 'Content unavailable. Check the published page.';
            }, 60000);
        }
    } catch {
        if (!current) statusBox.textContent = 'CMS unavailable. Reconnecting…';
    } finally {
        busy=false;
        if(again){again=false;check();}
    }
}
window.addEventListener('online',check);
check();
</script></body></html>
