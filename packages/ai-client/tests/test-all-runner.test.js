import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// Value: protects=Node below 25 preserves caller NODE_OPTIONS without webstorage injection; fails_when=the version guard is removed or inverted; why_new=the full suite runs only on Node 26 with injection; seam=none; no_claim=runtime behavior beyond the real runner's child spawn environments
// Value: protects=Node 25 and newer preserves an existing webstorage flag without duplication; fails_when=the includes guard is removed or child env propagation regresses; why_new=the default Node 26 full run never enters this guard; seam=none; no_claim=unusual option ordering or actual jsdom storage behavior
const { spawnSyncMock } = vi.hoisted(() => ({
    spawnSyncMock: vi.fn(() => ({ status: 0 })),
}));
vi.mock('node:child_process', () => ({
    spawnSync: spawnSyncMock,
    default: { spawnSync: spawnSyncMock },
}));
vi.mock('../../../scripts/test-all.mjs', () => {
    throw new Error('test-all query imports must reach the real runner');
});

// Value: protects=each case executes a fresh real runner despite ESM module caching; fails_when=the dynamic import escapes Vitest transformation or query ids repeat; why_new=the initial query import failed before exercising runner behavior; seam=none; no_claim=runtime behavior beyond the real runner's child spawn environments
const runnerPath = require.resolve('../../../scripts/test-all.mjs');

const nodeDescriptor = Object.getOwnPropertyDescriptor(process.versions, 'node');
const originalOptions = process.env.NODE_OPTIONS;
const originalMaxWorkers = process.env.VITEST_MAX_WORKERS;
let logSpy;
let caseSequence = 0;

function setNodeVersion(version) {
    Object.defineProperty(process.versions, 'node', { value: version });
}

async function runTestAll(version, options, maxWorkers) {
    setNodeVersion(version);
    if (options === undefined) {
        delete process.env.NODE_OPTIONS;
    } else {
        process.env.NODE_OPTIONS = options;
    }
    if (maxWorkers === undefined) {
        delete process.env.VITEST_MAX_WORKERS;
    } else {
        process.env.VITEST_MAX_WORKERS = maxWorkers;
    }
    caseSequence += 1;
    await import(/* @vite-ignore */ `${runnerPath}?case=${caseSequence}`);
    return {
        environments: vi.mocked(spawnSyncMock).mock.calls.map(([, , opts]) => opts.env),
        logs: logSpy.mock.calls.map(call => call.join(' ')),
    };
}

beforeEach(() => {
    vi.clearAllMocks();
    logSpy = vi.spyOn(console, 'log').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
});

afterEach(() => {
    vi.restoreAllMocks();
    Object.defineProperty(process.versions, 'node', nodeDescriptor);
    if (originalOptions === undefined) {
        delete process.env.NODE_OPTIONS;
    } else {
        process.env.NODE_OPTIONS = originalOptions;
    }
    if (originalMaxWorkers === undefined) {
        delete process.env.VITEST_MAX_WORKERS;
    } else {
        process.env.VITEST_MAX_WORKERS = originalMaxWorkers;
    }
});

describe('test-all Node webstorage compatibility', () => {
    it('preserves caller options below Node 25', async () => {
        const { environments, logs } = await runTestAll('22.18.0', '--trace-warnings');
        expect(environments).toHaveLength(6);
        expect(environments.every(env => env.NODE_OPTIONS === '--trace-warnings')).toBe(true);
        expect(logs.some(line => line.includes('disabled Node webstorage'))).toBe(false);
        expect(logs.at(-1)).toBe('[test] all apps pass');
    });

    it('does not duplicate an existing webstorage flag on Node 25 and newer', async () => {
        const options = '--trace-warnings --no-experimental-webstorage';
        const { environments, logs } = await runTestAll('26.3.0', options);
        expect(environments).toHaveLength(6);
        expect(environments.every(env => env.NODE_OPTIONS === options)).toBe(true);
        expect(logs.some(line => line.includes('disabled Node webstorage'))).toBe(false);
        expect(logs.at(-1)).toBe('[test] all apps pass');
    });
});

describe('test-all worker bound', () => {
    it('limits default worker fan-out to four per app', async () => {
        const { environments, logs } = await runTestAll('26.3.0', undefined, undefined);
        expect(environments).toHaveLength(6);
        expect(environments.every(env => env.VITEST_MAX_WORKERS === '4')).toBe(true);
        expect(logs.some(line => line.includes('limited Vitest to 4 workers'))).toBe(true);
        expect(logs.at(-1)).toBe('[test] all apps pass');
    });

    it('preserves an explicit worker limit', async () => {
        const { environments, logs } = await runTestAll('26.3.0', undefined, '8');
        expect(environments).toHaveLength(6);
        expect(environments.every(env => env.VITEST_MAX_WORKERS === '8')).toBe(true);
        expect(logs.some(line => line.includes('limited Vitest to 4 workers'))).toBe(false);
        expect(logs.at(-1)).toBe('[test] all apps pass');
    });
});
