// Runs in Chromium's isolated world. Page scripts have no access to the binding.
(() => {
  if (window !== top) return;
  if (location.href === __OFFLINE_URL__) {
    addEventListener('click', e => {
      if (e.isTrusted && e.target.id === 'retry') window.fluxoService('retry');
    });
  }
  let down, first, last = 0, taps = 0, suppress = false;
  function reset() { down = first = null; taps = 0; }
  addEventListener('pointerdown', e => {
    if (!e.isTrusted) return;
    suppress = false;
    if (!e.isPrimary || e.button !== 0 || down) return reset();
    down = e;
  }, true);
  addEventListener('pointercancel', reset, true);
  addEventListener('pointermove', e => {
    if (down && Math.hypot(e.clientX-down.clientX, e.clientY-down.clientY)>14) reset();
  }, {capture:true, passive:true});
  addEventListener('pointerup', e => {
    if (!e.isTrusted || !down || e.pointerId !== down.pointerId || e.timeStamp-down.timeStamp >= 500) return reset();
    down = null;
    if (!first || e.timeStamp-last >= 650 || Math.hypot(e.clientX-first.clientX,e.clientY-first.clientY)>48) {
      first = e;
      taps = 0;
    }
    last = e.timeStamp;
    if (++taps === 7) {
      reset();
      suppress = true;
      e.stopImmediatePropagation();
      window.fluxoService('menu');
    }
  }, true);
  addEventListener('click', e => {
    if (suppress) { suppress=false; e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);
})();
