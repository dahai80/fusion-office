// Touch double-tap detection. dblclick is not synthesized when a page's pointer
// handlers preventDefault (gesture capture), so touch taps are paired here instead.
export function onDoubleTap(target, handler) {
    let lastTime = 0;
    let lastX = 0;
    let lastY = 0;
    target.addEventListener('pointerup', (e) => {
        if (e.pointerType !== 'touch') return;
        const now = performance.now();
        const again = now - lastTime < 350 && Math.hypot(e.clientX - lastX, e.clientY - lastY) < 30;
        lastTime = again ? 0 : now;
        lastX = e.clientX;
        lastY = e.clientY;
        // Keep the browser from also synthesizing a dblclick/click for these taps.
        if (again) {
            e.preventDefault();
            handler(e);
        }
    });
}
