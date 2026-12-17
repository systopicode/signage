// Playback only. Keep the browser's normal scroll, tap and pointer events.
(() => {
  for (const type of ['contextmenu', 'dragstart', 'selectstart']) {
    window.addEventListener(type, event => {
      event.preventDefault();
      event.stopImmediatePropagation();
    }, true);
  }
  // Some WebViews start a selection via native handles or Select All without selectstart.
  document.addEventListener('selectionchange', () => {
    const selection = document.getSelection();
    if (selection && !selection.isCollapsed) selection.removeAllRanges();
  });
  const css = '* { -webkit-touch-callout:none !important; -webkit-user-drag:none !important; -webkit-user-select:none !important; user-select:none !important; }';
  if ('adoptedStyleSheets' in document && CSSStyleSheet.prototype.replaceSync) {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(css);
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
  } else {
    const install = () => {
      const style = document.createElement('style');
      style.textContent = css;
      document.head.appendChild(style);
    };
    if (document.head) install();
    else addEventListener('DOMContentLoaded', install, {once:true});
  }

  // Some touch browsers synthesize a click when a long press ends.
  let press;
  addEventListener('pointerdown', event => {
    const link = event.target.closest?.('a[href]');
    press = event.pointerType === 'touch' && link ? {link, start:event.timeStamp} : null;
  }, {capture:true, passive:true});
  addEventListener('pointercancel', () => { press = null; }, true);
  addEventListener('click', event => {
    const held = press;
    press = null;
    if (held && event.isTrusted && event.detail && event.timeStamp - held.start >= 500 &&
        held.link.contains(event.target)) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
  }, true);
})();
