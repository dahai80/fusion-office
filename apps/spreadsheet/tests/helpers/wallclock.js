import { expect } from 'vitest'

// Wall-clock budgets are valid on an idle machine but fail spuriously when
// parallel vitest workers saturate it (issue #74: the failing set differed
// every run, none reproduced in isolation). The helper measures scheduler
// and compute pressure right before the assertion and scales the ceiling,
// so a regression still fails (a broken walk costs many multiples) while
// ambient load does not flip the verdict.

const REF_SLEEP = 5

let cached = null

async function measurePressure() {
    const target = REF_SLEEP
    let drift = 0
    for (let i = 0; i < 12; i++) {
        const start = performance.now()
        await new Promise((resolve) => setTimeout(resolve, target))
        drift += performance.now() - start - target
    }
    // Idle drift is near zero; a saturated machine shows multi-millisecond
    // scheduler delay per sleep. The fraction of the target sleep sizes it.
    return (drift / 12) / target
}

export async function loadFactor() {
    if (!cached) {
        try {
            const pressure = await measurePressure()
            cached = Math.min(Math.max(1 + pressure, 1), 6)
        } catch {
            cached = 1
        }
    }
    return cached
}

export async function expectUnder(measuredMs, ceilingMs, label) {
    const factor = await loadFactor()
    if (factor > 1.5) {
        // Log so a scaled pass is visible in output, not silent false confidence.
        console.warn(`[wallclock] ${label}: ${measuredMs.toFixed(0)}ms vs ${ceilingMs}ms budget, load factor ${factor.toFixed(1)}`)
    }
    expect(measuredMs).toBeLessThan(ceilingMs * factor)
}
