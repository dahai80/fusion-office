/**
 * Service workers only register on secure contexts. The HarmonyOS HAP loads
 * the apps from an embedded loopback HTTP server (a secure context), but a
 * resource://-style origin would not be: attempting registration there just
 * spams the console with rejections. Callers skip registration when false.
 */
export function canRegisterServiceWorker(loc) {
    const where = loc === undefined ? (typeof window !== 'undefined' ? window.location : null) : loc
    if (!where) return false
    if (where.protocol === 'https:') return true
    if (where.hostname === 'localhost') return true
    if (/^127\./.test(where.hostname)) return true
    return false
}
