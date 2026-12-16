// Block Chromium's long-press menu and link dragging only in the kiosk.
// Leave taps, touch moves and the site's own navigation untouched.
for (const type of ['contextmenu', 'dragstart', 'selectstart']) {
    window.addEventListener(type, event => event.preventDefault(), { capture: true });
}

// Some Chromium builds still deliver a normal click on release after a hold.
let press;
window.addEventListener('pointerdown', event => {
    const link = event.target.closest('a[href]');
    press = event.pointerType === 'touch' && link ? { link, start: event.timeStamp } : null;
}, { capture: true, passive: true });
window.addEventListener('click', event => {
    const held = press;
    press = null;
    if (held && event.isTrusted && event.detail && event.timeStamp - held.start >= 500 &&
        held.link.contains(event.target)) {
        event.preventDefault();
        event.stopImmediatePropagation();
    }
}, { capture: true });

// Prepare the chapter images under the cover, without delaying interaction.
document.addEventListener('DOMContentLoaded', () => {
    // The staging host has no default favicon. Avoid a 404 on each kiosk start.
    if (!document.querySelector('link[rel~="icon"]')) {
        const icon = document.createElement('link');
        icon.rel = 'icon';
        icon.href = 'data:,';
        document.head.append(icon);
    }
    for (const image of document.querySelectorAll('[data-island=insel02] img[loading=lazy]')) {
        image.loading = 'eager';
        image.decode().catch(() => { /* Keep normal browser loading on source changes. */ });
    }
}, { once: true });
