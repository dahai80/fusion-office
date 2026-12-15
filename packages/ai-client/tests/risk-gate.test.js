import { describe, it, expect } from 'vitest';
import { classifyRisk, needsApproval, formatConfirmBlock } from '../src/risk-gate.js';

describe('risk gate classification', () => {
    it('L0 read-only tools never change anything', () => {
        expect(classifyRisk({ changes: () => false })).toBe('L0');
    });

    it('explicit risk wins over destructive flag', () => {
        expect(classifyRisk({ changes: () => true, destructive: true, risk: 'L1' })).toBe('L1');
    });

    it('destructive maps to L2 when no explicit risk', () => {
        expect(classifyRisk({ changes: () => true, destructive: true })).toBe('L2');
    });

    it('non-destructive change maps to L1 when no explicit risk', () => {
        expect(classifyRisk({ changes: () => true, destructive: false })).toBe('L1');
    });

    it('adversarial: an L2 tool that mislabels itself non-destructive still gates', () => {
        expect(classifyRisk({ changes: () => true, destructive: false, risk: 'L2' })).toBe('L2');
        expect(needsApproval('L2', 'destructive', false)).toBe(true);
        expect(needsApproval('L2', 'never', 'never-mode')).toBe(true);
    });

    it('unknown explicit risk values are rejected loudly', () => {
        expect(() => classifyRisk({ changes: () => true, risk: 'L3' })).toThrow(/invalid risk/i);
    });
});

describe('needsApproval matrix', () => {
    it('L0 never approves in any mode', () => {
        expect(needsApproval('L0', 'always')).toBe(false);
        expect(needsApproval('L0', 'destructive')).toBe(false);
        expect(needsApproval('L0', 'never')).toBe(false);
    });

    it('L1 approves only in always mode', () => {
        expect(needsApproval('L1', 'always')).toBe(true);
        expect(needsApproval('L1', 'destructive')).toBe(false);
        expect(needsApproval('L1', 'never')).toBe(false);
    });

    it('L2 always approves regardless of mode', () => {
        expect(needsApproval('L2', 'always')).toBe(true);
        expect(needsApproval('L2', 'destructive')).toBe(true);
        expect(needsApproval('L2', 'never')).toBe(true);
    });
});

describe('structured confirm block', () => {
    it('renders action, targets, params and reversibility', () => {
        const text = formatConfirmBlock({
            action: 'share_link', targets: ['report.docx'], params: { scope: 'org' }, reversible: false,
        });
        expect(text).toContain('[AWAITING CONFIRMATION]');
        expect(text).toContain('share_link');
        expect(text).toContain('report.docx');
        expect(text).toContain('scope');
        expect(text).toContain('irreversible');
    });

    it('rejects a block without an action', () => {
        expect(() => formatConfirmBlock({ targets: ['x'] })).toThrow(/action/i);
    });
});
