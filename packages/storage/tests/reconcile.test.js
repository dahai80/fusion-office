import { describe, expect, test } from 'vitest'
import { planReconcile } from '../src/index.js'

// Issue #71: the reconciliation planner decides, per local index record,
// what the sweep must do to make the store of record whole again. Pure
// function, so the drift matrix is tested without an IndexedDB.

const artifact = (id, officePath) => ({ id, metadata: { office_path: officePath } })

describe('planReconcile (#71)', () => {
    test('a live record needs no action', () => {
        const records = [{ path: 'docs/a.txt', artifactId: 'art-1' }]
        const remote = [artifact('art-1', 'docs/a.txt')]
        expect(planReconcile(records, remote)).toEqual([])
    })

    test('a record with no artifact id is pushed', () => {
        const records = [{ path: 'docs/a.txt' }]
        expect(planReconcile(records, [])).toEqual([{ type: 'push', path: 'docs/a.txt', artifactId: null }])
    })

    test('a record whose artifact vanished but the path exists remotely is relinked', () => {
        const records = [{ path: 'docs/a.txt', artifactId: 'art-gone' }]
        const remote = [artifact('art-9', 'docs/a.txt')]
        expect(planReconcile(records, remote)).toEqual([{ type: 'relink', path: 'docs/a.txt', artifactId: 'art-9' }])
    })

    test('a record whose artifact vanished with no path match is pushed; the unseen remote path also pulls', () => {
        const records = [{ path: 'docs/a.txt', artifactId: 'art-gone' }]
        const remote = [artifact('art-9', 'docs/other.txt')]
        expect(planReconcile(records, remote)).toEqual([
            { type: 'push', path: 'docs/a.txt', artifactId: null },
            { type: 'pull', path: 'docs/other.txt', artifactId: 'art-9' },
        ])
    })

    test('remote artifacts without office metadata are ignored for matching', () => {
        const records = [{ path: 'docs/a.txt', artifactId: 'art-gone' }]
        const remote = [{ id: 'art-9', metadata: {} }, { id: 'art-10' }]
        expect(planReconcile(records, remote)).toEqual([{ type: 'push', path: 'docs/a.txt', artifactId: null }])
    })

    test('records without a local path entry stay in the plan; the executor reports the read failure', () => {
        const records = [{ path: 'docs/lost.txt' }]
        expect(planReconcile(records, [])).toHaveLength(1)
    })

    test('a mixed index produces one action per drifted record only', () => {
        const records = [
            { path: 'docs/live.txt', artifactId: 'art-1' },
            { path: 'docs/new.txt' },
            { path: 'docs/stale.txt', artifactId: 'art-x' },
        ]
        const remote = [artifact('art-1', 'docs/live.txt'), artifact('art-2', 'docs/stale.txt')]
        expect(planReconcile(records, remote)).toEqual([
            { type: 'push', path: 'docs/new.txt', artifactId: null },
            { type: 'relink', path: 'docs/stale.txt', artifactId: 'art-2' },
        ])
    })

    test('a remote artifact this browser never saw is planned as a pull (#120)', () => {
        const records = []
        const remote = [artifact('art-1', 'docs/from-other-browser.txt')]
        expect(planReconcile(records, remote)).toEqual([{ type: 'pull', path: 'docs/from-other-browser.txt', artifactId: 'art-1' }])
    })

    test('a live local record stays put while an unseen remote path pulls (#120)', () => {
        const records = [{ path: 'docs/live.txt', artifactId: 'art-1' }]
        const remote = [artifact('art-1', 'docs/live.txt'), artifact('art-2', 'docs/remote-only.txt')]
        expect(planReconcile(records, remote)).toEqual([{ type: 'pull', path: 'docs/remote-only.txt', artifactId: 'art-2' }])
    })

    test('duplicate remote artifacts for one path pull only once', () => {
        const records = []
        const remote = [artifact('art-1', 'docs/a.txt'), artifact('art-2', 'docs/a.txt')]
        expect(planReconcile(records, remote)).toEqual([{ type: 'pull', path: 'docs/a.txt', artifactId: 'art-2' }])
    })
})
