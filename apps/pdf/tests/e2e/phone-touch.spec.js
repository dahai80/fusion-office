import { test, expect } from '@playwright/test';
import { PDFDocument, StandardFonts } from 'pdf-lib';

// Touch on a phone: the quick tools name themselves for assistive technology without
// hover while staying icon-only (the bar keeps one row, so the page never moves under a
// tap), panel controls meet the 44px finger minimum, and a double tap opens what a
// desktop dblclick opens.
test.skip(({ isMobile }) => !isMobile, 'phone layout');

async function openPdf(page, doc) {
    await page.route('**/puter-sdk.js', (route) => route.abort());
    await page.goto('/#library');
    const chooser = page.waitForEvent('filechooser');
    await page.getByRole('button', { name: /^Open a PDF/ }).click();
    await (await chooser).setFiles({
        name: 'touch.pdf',
        mimeType: 'application/pdf',
        buffer: Buffer.from(await doc.save()),
    });
    await expect(page.locator('.page-caption')).toHaveText(`Page 1 of ${doc.getPageCount()}`);
    await expect(page.locator('.editor')).toHaveAttribute('aria-busy', 'false');
}

async function pages(count) {
    const doc = await PDFDocument.create();
    const font = await doc.embedFont(StandardFonts.Helvetica);
    for (let i = 0; i < count; i++)
        doc.addPage([400, 500]).drawText(`Page ${i + 1} words`, { x: 40, y: 400, size: 20, font });
    return doc;
}

test('quick tools name themselves without hover and keep the page still', async ({ page }) => {
    await openPdf(page, await pages(1));
    for (const name of ['Select', 'Text', 'Note']) {
        const btn = page.getByRole('button', { name, exact: true });
        // The icon-only bar hides the text label, but the accessible name survives.
        await expect(btn).toHaveAccessibleName(name);
    }
    // Icons only: the bar keeps one row so opening a tool never moves the page.
    const bar = await page.locator('.quick-tools').boundingBox();
    expect(bar.height, 'quick-tools bar height').toBeLessThanOrEqual(70);
    // Other chrome answers a finger at its visible size.
    const tools = page.getByRole('button', { name: 'Tools', exact: true });
    const box = await tools.boundingBox();
    expect(box.height, 'Tools button height').toBeGreaterThanOrEqual(44);
    expect(box.width, 'Tools button width').toBeGreaterThanOrEqual(44);
});

test('a touch double tap on an organize tile opens that page', async ({ page }) => {
    await openPdf(page, await pages(3));
    await page.getByRole('button', { name: 'Tools', exact: true }).click();
    await page.getByRole('complementary', { name: 'Tools' }).getByRole('button', { name: 'Organize pages', exact: true }).click();
    const grid = page.getByRole('listbox', { name: 'Pages' });
    await expect(grid).toBeVisible();
    const tile = grid.getByRole('option', { name: 'Page 2', exact: true });
    const box = await tile.boundingBox();
    // Two taps inside the double-tap window; a single tap only selects.
    await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2);
    await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2);
    await expect(page.getByRole('listbox', { name: 'Pages' })).toBeHidden();
    await expect(page.locator('.page-caption')).toHaveText('Page 2 of 3');
});
