// Theme only Fluxo status screens, including previously published loaders.
(() => {
  if (window !== top || location.protocol !== 'https:') return;
  function apply() {
    if (document.title !== 'Fluxo Signage' || !document.documentElement.classList.contains('signage-loading')) return false;
    const css = __SCREEN_CSS__;
    if (typeof CSSStyleSheet !== 'undefined' && CSSStyleSheet.prototype.replaceSync && 'adoptedStyleSheets' in document) {
      const theme = new CSSStyleSheet();
      theme.replaceSync(css);
      document.adoptedStyleSheets = [...document.adoptedStyleSheets, theme];
    } else {
      const style = document.createElement('style');
      style.textContent = css;
      document.head.appendChild(style);
    }
    return true;
  }
  if (apply() || document.readyState !== 'loading') return;
  const detect = new MutationObserver(() => {
    if (apply() || document.body) detect.disconnect();
  });
  detect.observe(document, {childList:true, subtree:true});
  addEventListener('DOMContentLoaded', () => detect.disconnect(), {once:true});
})();
