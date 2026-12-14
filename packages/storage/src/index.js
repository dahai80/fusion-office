import { log } from './log.js'
import { configureRemote, deleteRemote, listRemote, pullFile, pushFile, remoteEnabled, wireShellRemote } from './remote.js'

export { log } from './log.js'
export { configureRemote, remoteEnabled, wireShellRemote } from './remote.js'

const IDB_NAME = 'fusion-office-storage'
const IDB_VERSION = 1
const KV_STORE = 'kv'
const INDEX_STORE = 'files'

let rootHandle = null
let backendName = null
let idb = null

export function backend() {
    return backendName
}

async function openIdb() {
    if (idb) return idb
    idb = await new Promise((resolve, reject) => {
        const req = indexedDB.open(IDB_NAME, IDB_VERSION)
        req.onupgradeneeded = () => {
            const db = req.result
            if (!db.objectStoreNames.contains(KV_STORE)) db.createObjectStore(KV_STORE)
            if (!db.objectStoreNames.contains(INDEX_STORE)) db.createObjectStore(INDEX_STORE)
        }
        req.onsuccess = () => resolve(req.result)
        req.onerror = () => reject(req.error)
    })
    return idb
}

function idbOp(store, mode, fn) {
    return openIdb().then((db) => new Promise((resolve, reject) => {
        const tx = db.transaction(store, mode)
        const req = fn(tx.objectStore(store))
        tx.oncomplete = () => resolve(req && req.result)
        tx.onerror = () => reject(tx.error)
    }))
}

async function opfsRoot() {
    if (rootHandle) return rootHandle
    rootHandle = await navigator.storage.getDirectory()
    backendName = 'opfs'
    log('storage', 'OPFS root acquired')
    return rootHandle
}

async function fsaRoot() {
    if (rootHandle) return rootHandle
    if (typeof showDirectoryPicker !== 'function') {
        throw new Error('fsa-unavailable')
    }
    rootHandle = await showDirectoryPicker({ id: 'fusion-office', mode: 'readwrite', startIn: 'documents' })
    backendName = 'fsa'
    log('storage', 'FSA root acquired')
    return rootHandle
}

async function root() {
    if (rootHandle) return rootHandle
    try {
        return await fsaRoot()
    } catch (err) {
        // A dismissed picker, or automation without a user gesture, must leave the app
        // working: the local files it writes go to OPFS instead of a chosen directory.
        if (err && err.name === 'AbortError') log('storage', 'FSA picker dismissed, falling back to OPFS')
        else log('storage', 'FSA unavailable, falling back to OPFS', String(err))
        return await opfsRoot()
    }
}

async function dirFor(path, create) {
    const base = await root()
    const parts = String(path).split('/').filter(Boolean)
    const fileName = parts.pop()
    let dir = base
    for (const part of parts) {
        dir = await dir.getDirectoryHandle(part, { create: !!create })
    }
    return { dir, fileName }
}

export async function writeFile(path, data) {
    const { dir, fileName } = await dirFor(path, true)
    const handle = await dir.getFileHandle(fileName, { create: true })
    const writable = await handle.createWritable()
    await writable.write(data)
    await writable.close()
    const record = { path, size: data && data.size, at: Date.now() }
    // Issue #71: write-through to the artifacts-engine store of record.
    // Fail-soft: a missing or refusing proxy leaves the local write intact.
    if (remoteEnabled()) {
        try {
            const prior = await idbOp(INDEX_STORE, 'readonly', (s) => s.get(path)).catch(() => null)
            const artifactId = await pushFile(path, data, prior && prior.artifactId)
            if (artifactId) record.artifactId = artifactId
        } catch (err) {
            log('storage', 'remote push failed (local write kept)', path, String(err))
        }
    }
    await idbOp(INDEX_STORE, 'readwrite', (s) => s.put(record, path)).catch(() => {})
    log('storage', 'writeFile ok', path)
}

export async function readFile(path) {
    const { dir, fileName } = await dirFor(path, false)
    const handle = await dir.getFileHandle(fileName)
    const file = await handle.getFile()
    return file
}

/**
 * Issue #71: read a file whose local blob is gone but whose index record
 * still carries an artifact id (local copy evicted or deleted out-of-band).
 * Pulls from the engine via the recorded artifact id, caches the blob
 * locally, and returns it as a File so callers cannot tell the two origins
 * apart. Throws the same NotFoundError-shaped error as a local miss when
 * there is no record or no remote copy. (Cross-device pull needs a shared
 * session id and is out of scope for this leg.)
 */
export async function readRemoteFile(path) {
    const record = await idbOp(INDEX_STORE, 'readonly', (s) => s.get(path))
    if (!record || !record.artifactId) {
        const miss = new Error('could not be found')
        miss.name = 'NotFoundError'
        throw miss
    }
    try {
        const blob = await pullFile(record.artifactId)
        await writeFile(path, blob)
        log('storage', 'remote pull cached', path)
        return await readFile(path)
    } catch (err) {
        log('storage', 'remote pull failed', path, String(err))
        throw err
    }
}

const NOT_FOUND = (err) => err && (err.name === 'NotFoundError' || (typeof err.message === 'string' && err.message.includes('could not be found')))

async function allIndexRecords() {
    return (await idbOp(INDEX_STORE, 'readonly', (s) => s.getAll()).catch(() => [])) || []
}

/**
 * Pure planner for the reconciliation sweep (issue #71). Given the local
 * index records and the engine's artifact list, returns one action per
 * drifted record: 'push' when the store of record has no artifact for the
 * path (no id recorded, or the recorded id vanished), 'relink' when the
 * id is stale but an artifact with the same office path exists (update it
 * in place instead of duplicating), and — issue #120 — 'pull' for an
 * artifact this browser has never seen (written by another browser of the
 * same account), so the local library rehydrates from the store of record.
 * Records whose artifact is live are absent from the plan.
 */
export function planReconcile(records, remoteArtifacts) {
    const byPath = new Map()
    for (const artifact of remoteArtifacts) {
        const officePath = artifact.metadata && artifact.metadata.office_path
        if (officePath) byPath.set(officePath, artifact.id)
    }
    const known = new Set(records.map((record) => record.path))
    const plan = []
    for (const record of records) {
        if (record.artifactId && remoteArtifacts.some((artifact) => artifact.id === record.artifactId)) continue
        const relinkId = byPath.get(record.path)
        plan.push({ type: relinkId ? 'relink' : 'push', path: record.path, artifactId: relinkId || null })
    }
    for (const artifact of remoteArtifacts) {
        const officePath = artifact.metadata && artifact.metadata.office_path
        if (!officePath || known.has(officePath)) continue
        known.add(officePath)
        plan.push({ type: 'pull', path: officePath, artifactId: byPath.get(officePath) })
    }
    return plan
}

/**
 * Issue #71 reconciliation sweep: compare the local index against the
 * artifacts-engine store of record and repair one-sided drift. A record
 * with no artifact id, or pointing at an artifact the engine no longer
 * has, is pushed again; the engine side is authoritative for existence,
 * the local blob for content (the sweep never overwrites a remote artifact
 * that still exists). Returns a report; throws only when the listing
 * itself fails, so a caller can tell "nothing to do" from "could not
 * reconcile". Fail-soft consumers should log and continue.
 */
export async function reconcileRemote() {
    if (!remoteEnabled()) return { enabled: false }
    const records = await allIndexRecords()
    const remote = await listRemote()
    const plan = planReconcile(records, remote)
    const report = { enabled: true, scanned: records.length, pushed: 0, pulled: 0, relinked: 0, errors: [] }
    for (const action of plan) {
        try {
            if (action.type === 'pull') {
                // Issue #120: rehydrate a file another browser of the same
                // account wrote. The local write-through push dedupes on the
                // engine (same path + digest idempotency key) and records the
                // artifact id in the local index.
                const blob = await pullFile(action.artifactId)
                await writeFile(action.path, blob)
                report.pulled++
                continue
            }
            const record = await idbOp(INDEX_STORE, 'readonly', (s) => s.get(action.path)).catch(() => null)
            const data = await readFile(action.path)
            const artifactId = await pushFile(action.path, data, action.type === 'relink' ? action.artifactId : null)
            if (artifactId && record) {
                record.artifactId = artifactId
                await idbOp(INDEX_STORE, 'readwrite', (s) => s.put(record, action.path)).catch(() => {})
            }
            if (action.type === 'relink') report.relinked++
            else report.pushed++
        } catch (err) {
            report.errors.push({ path: action.path, error: String(err) })
            log('storage', 'reconcile entry failed', action.path, String(err))
        }
    }
    log('storage', 'reconcile done', `scanned=${report.scanned}`, `pushed=${report.pushed}`, `pulled=${report.pulled}`, `relinked=${report.relinked}`, `errors=${report.errors.length}`)
    return report
}

export async function readdir(path) {
    const base = await root()
    let dir = base
    const parts = String(path).split('/').filter(Boolean)
    try {
        for (const part of parts) {
            dir = await dir.getDirectoryHandle(part)
        }
    } catch (err) {
        // A folder that does not exist yet reads as empty, so a first boot
        // listing an app folder the visitor never wrote to is not an error.
        if (NOT_FOUND(err)) {
            log('storage', 'readdir on a missing folder read as empty', path)
            return []
        }
        throw err
    }
    const entries = []
    for await (const [name, handle] of dir.entries()) {
        const entry = { name, path: (path ? path.replace(/\/$/, '') + '/' : '') + name, kind: handle.kind }
        if (handle.kind === 'file') {
            try {
                const file = await handle.getFile()
                entry.size = file.size
                entry.mtime = file.lastModified
            } catch (err) {
                log('storage', 'readdir stat failed', entry.path, String(err))
            }
        }
        entries.push(entry)
    }
    return entries
}

export async function deleteFile(path) {
    const { dir, fileName } = await dirFor(path, false)
    // Issue #71: remove the mirrored artifact too, before the local mapping
    // that points at it is dropped. Fail-soft, same as the write path.
    if (remoteEnabled()) {
        try {
            const record = await idbOp(INDEX_STORE, 'readonly', (s) => s.get(path))
            if (record && record.artifactId) await deleteRemote(record.artifactId)
        } catch (err) {
            log('storage', 'remote delete failed (local delete proceeds)', path, String(err))
        }
    }
    await dir.removeEntry(fileName, { recursive: true })
    await idbOp(INDEX_STORE, 'readwrite', (s) => s.delete(path)).catch(() => {})
    log('storage', 'deleteFile ok', path)
}

export async function stat(path) {
    let located = null
    try {
        located = await dirFor(path, false)
    } catch (err) {
        // A missing parent folder is a missing entry, not a failure: the
        // caller reads null the same as for a missing file.
        if (NOT_FOUND(err)) return null
        throw err
    }
    const { dir, fileName } = located
    try {
        const handle = await dir.getFileHandle(fileName)
        const file = await handle.getFile()
        return { kind: 'file', name: fileName, size: file.size, mtime: file.lastModified }
    } catch (err) {
        try {
            await dir.getDirectoryHandle(fileName)
            return { kind: 'directory', name: fileName }
        } catch {
            return null
        }
    }
}

export async function rename(oldPath, newPath) {
    const file = await readFile(oldPath)
    await writeFile(newPath, file)
    await deleteFile(oldPath)
    log('storage', 'rename ok', oldPath, '->', newPath)
}

export async function get(key) {
    return await idbOp(KV_STORE, 'readonly', (s) => s.get(key))
}

export async function set(key, value) {
    return await idbOp(KV_STORE, 'readwrite', (s) => s.put(value, key))
}

export async function del(key) {
    return await idbOp(KV_STORE, 'readwrite', (s) => s.delete(key))
}

export async function pickOpenFile(filters) {
    if (typeof showOpenFilePicker !== 'function') {
        return await legacyPick(filters)
    }
    const [handle] = await showOpenFilePicker({ multiple: false, types: toTypes(filters) })
    return { kind: 'handle', handle, file: await handle.getFile() }
}

export async function pickSaveFile(suggestedName, filters) {
    if (typeof showSaveFilePicker !== 'function') {
        return null
    }
    const handle = await showSaveFilePicker({ suggestedName, types: toTypes(filters) })
    return { kind: 'handle', handle }
}

function toTypes(filters) {
    if (!filters || !filters.length) return undefined
    return filters.map((f) => ({
        description: f.description || f.name || '',
        accept: f.accept || { 'application/octet-stream': f.extensions || [] },
    }))
}

function legacyPick(filters) {
    return new Promise((resolve, reject) => {
        const input = document.createElement('input')
        input.type = 'file'
        if (filters && filters[0] && filters[0].extensions) {
            input.accept = filters[0].extensions.join(',')
        }
        input.onchange = () => {
            if (!input.files || !input.files[0]) return reject(new Error('no-file-selected'))
            resolve({ kind: 'file', file: input.files[0] })
        }
        input.click()
    })
}

export async function downloadFallback(name, blob) {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = name
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 5000)
    log('storage', 'download fallback used', name)
}
