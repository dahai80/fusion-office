import { describe, it, expect } from 'vitest';
import { canRegisterServiceWorker } from '../src/lib/sw-origin.js';

function loc(protocol, hostname) {
    return { protocol, hostname };
}

describe('canRegisterServiceWorker', () => {
    it('allows https and loopback http origins', () => {
        expect(canRegisterServiceWorker(loc('https:', 'example.com'))).toBe(true);
        expect(canRegisterServiceWorker(loc('http:', 'localhost'))).toBe(true);
        expect(canRegisterServiceWorker(loc('http:', '127.0.0.1'))).toBe(true);
        expect(canRegisterServiceWorker(loc('http:', '127.0.0.1:11489'))).toBe(true);
    });

    it('rejects non-secure embedded origins', () => {
        expect(canRegisterServiceWorker(loc('resource:', 'rawfile'))).toBe(false);
        expect(canRegisterServiceWorker(loc('http:', '192.168.1.10'))).toBe(false);
        expect(canRegisterServiceWorker(loc('file:', ''))).toBe(false);
    });

    it('rejects without a location', () => {
        expect(canRegisterServiceWorker(null)).toBe(false);
    });
});
