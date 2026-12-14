import { log, warn } from './log.js'

// Issue fusion-office#71 (RFC #64 H1): artifacts-engine is the store of
// record for office files. This module is the remote leg of the storage
// package: every local file is mirrored to the engine through the gateway
// session-authed JSON-RPC proxy (POST /api/v1/office/artifacts — the
// owner-scoped office plane, where the gateway stamps caller identity from
// the shell session and the engine enforces per-owner access). All remote
// work is fail-soft at the call sites in index.js — when the proxy is
// absent, unreachable, or refuses the caller, local-first behavior is
// unchanged. The client never sends identity fields: caller_user_id /
// owner_user_id are gateway-stamped from session claims, and a client-sent
// value would be overwritten anyway.

const DEFAULT_RPC_PATH = '/api/v1/office/artifacts'
const DEFAULT_ME_PATH = '/api/v1/shell/me'

let remoteConfig = { rpcPath: DEFAULT_RPC_PATH, mePath: DEFAULT_ME_PATH, headers: {}, enabled: true, fetchImpl: null, kvGet: null, kvSet: null }

export function configureRemote(options = {}) {
    remoteConfig = { ...remoteConfig, ...options }
    accountSidPromise = null
    log('storage', 'remote configured', 'enabled=' + !!remoteConfig.enabled, remoteConfig.rpcPath)
}

export function remoteEnabled() {
    return !!remoteConfig.enabled && typeof remoteConfig.fetchImpl === 'function'
}

async function rpc(method, params) {
    const fetchImpl = remoteConfig.fetchImpl || fetch
    const res = await fetchImpl(remoteConfig.rpcPath, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...remoteConfig.headers },
        body: JSON.stringify({ jsonrpc: '2.0', id: 'st-' + Date.now() + '-' + Math.random().toString(36).slice(2, 8), method, params }),
    })
    const body = await res.json().catch(() => null)
    if (!res.ok || !body || body.error) {
        const code = body?.error?.code ?? res.status
        const message = body?.error?.message || ('http ' + res.status)
        throw new Error('rpc-' + method + ':' + code + ':' + message)
    }
    return body.result
}

// Issue #120: the engine scopes artifacts to session ids, so the id must be
// stable across browsers of the same account or a fresh session sees an
// empty library. Under the shell the gateway answers GET <mePath> with the
// session's user id (cookie-authed, same-origin), so the id derives from the
// account. Any failure falls back to the legacy per-browser UUID, loudly
// logged, so standalone and offline behavior is unchanged. The resolution is
// memoized per configuration; a failure clears the memo so a later push can
// retry once the session is healthy.
let accountSidPromise = null

function accountSessionId() {
    if (accountSidPromise) return accountSidPromise
    accountSidPromise = (async () => {
        const fetchImpl = remoteConfig.fetchImpl || fetch
        const res = await fetchImpl(remoteConfig.mePath, { method: 'GET', headers: { Accept: 'application/json' } })
        if (!res.ok) throw new Error('http ' + res.status)
        const me = await res.json().catch(() => null)
        const uid = me && (me.user_id || me.id)
        if (!uid) throw new Error('user_id missing')
        return 'office-storage-u-' + uid
    })().catch((err) => {
        warn('storage', 'account session id unavailable, per-browser fallback', String(err && err.message || err))
        accountSidPromise = null
        return null
    })
    return accountSidPromise
}

// The engine scopes artifacts to sessions, and the browser holds no engine
// session of its own. The account-derived id above when resolvable, one
// synthetic session per browser otherwise; idempotent replays (#141) dedupe
// within whichever id applies.
async function sessionId() {
    const kvGet = remoteConfig.kvGet, kvSet = remoteConfig.kvSet
    if (typeof kvGet !== 'function' || typeof kvSet !== 'function') throw new Error('remote-kv-unwired')
    const accountSid = await accountSessionId()
    if (accountSid) return accountSid
    let sid = await kvGet('remote-session-id')
    if (!sid) {
        sid = 'office-storage-' + crypto.randomUUID()
        await kvSet('remote-session-id', sid)
    }
    return sid
}

async function toBase64(data) {
    const buf = data instanceof ArrayBuffer ? data : data instanceof Blob ? await data.arrayBuffer() : new TextEncoder().encode(String(data)).buffer
    const bytes = new Uint8Array(buf)
    let bin = ''
    const chunk = 0x8000
    for (let i = 0; i < bytes.length; i += chunk) {
        bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk))
    }
    return btoa(bin)
}

function fromBase64ToBlob(b64, mime) {
    const bin = atob(b64)
    const bytes = new Uint8Array(bin.length)
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
    return new Blob([bytes], { type: mime || 'application/octet-stream' })
}

async function contentDigest(data) {
    const buf = data instanceof ArrayBuffer ? data : data instanceof Blob ? await data.arrayBuffer() : new TextEncoder().encode(String(data)).buffer
    const digest = await crypto.subtle.digest('SHA-256', buf)
    return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, '0')).join('')
}

/**
 * Mirror one local file to the engine. First write creates the artifact
 * (idempotency_key = path + content digest, so offline retries and crash
 * recoveries dedupe per #141); later writes of the same path update the
 * existing artifact as a new version. Returns the artifact id, or null when
 * the remote leg is disabled.
 */
export async function pushFile(path, data, knownArtifactId) {
    if (!remoteEnabled()) return null
    const content = await toBase64(data)
    const digest = await contentDigest(data)
    const mime = data instanceof Blob && data.type ? data.type : 'text/plain'
    const idem = await contentDigest(new TextEncoder().encode(path + '\0' + digest))
    const sid = await sessionId()
    if (knownArtifactId) {
        await rpc('artifact.update', { artifact_id: knownArtifactId, content, change_log: 'office-storage sync ' + new Date().toISOString() })
        log('storage', 'remote update ok', path, knownArtifactId)
        return knownArtifactId
    }
    const result = await rpc('artifact.create', {
        session_id: sid,
        name: path,
        type: 'data',
        content,
        summary: 'office file ' + path,
        change_log: 'office-storage sync',
        metadata: { office_path: path, encoding: 'base64', mime, content_sha256: digest },
        idempotency_key: idem,
    })
    const artifactId = result?.artifact?.id
    log('storage', 'remote push ok', path, artifactId, result?.deduplicated ? 'dedup' : 'new')
    return artifactId || null
}

/**
 * Read one mirrored file back as a Blob. Encoding and mime come from the
 * artifact metadata written at push time.
 */
export async function pullFile(artifactId) {
    const result = await rpc('artifact.get_content', { artifact_id: artifactId })
    const content = typeof result === 'string' ? result : result?.content
    if (typeof content !== 'string') throw new Error('remote-content-missing')
    const meta = result?.artifact?.metadata || result?.metadata || {}
    if (meta.encoding === 'base64') return fromBase64ToBlob(content, meta.mime)
    return new Blob([content], { type: meta.mime || 'text/plain' })
}

export async function deleteRemote(artifactId) {
    await rpc('artifact.delete', { artifact_id: artifactId, soft_delete: true })
    log('storage', 'remote delete ok', artifactId)
}

/**
 * List this session's mirrored artifacts (name, id, metadata). Used by the
 * reconciliation sweep in index.js to compare the local index against the
 * store of record. Returns [] when the plane forbids listing (fail-soft is
 * the caller's decision; here the error propagates).
 */
export async function listRemote() {
    const sid = await sessionId()
    const result = await rpc('artifact.list', { session_id: sid })
    const artifacts = Array.isArray(result?.artifacts) ? result.artifacts : []
    log('storage', 'remote list ok', String(artifacts.length))
    return artifacts
}

/**
 * First-consumer wiring (issue #71): inside the union shell every page is
 * same-origin with the gateway, so the session cookie authenticates the
 * office artifacts plane with no key material in the client. Call once at
 * app boot; standalone and dev builds keep the remote leg off. Extra
 * options (kvGet/kvSet for the session id) pass through to configureRemote.
 */
export function wireShellRemote(options = {}) {
    if (typeof window === 'undefined' || !window.location.pathname.startsWith('/shell/')) return false
    configureRemote({
        fetchImpl: (url, init) => fetch(url, { ...init, credentials: 'include' }),
        ...options,
    })
    log('storage', 'shell remote leg wired', remoteConfig.rpcPath)
    return true
}
