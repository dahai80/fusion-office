import { test, expect } from '@playwright/test';
import { PDFDocument, StandardFonts, PDFName, PDFHexString, PDFNull } from 'pdf-lib';
import { mockGateway } from './gateway-mock.js';

const PUTER_MOCK = `window.puter = { env: 'web', auth: { isSignedIn: () => true, getUser: async () => ({username:'test-user'}), signIn: async () => {}, signOut: async () => {} }, fs: { readdir: async () => [], write: async () => ({}) }, ui: { onLaunchedWithItems: () => {}, onItemsOpened: () => {} } };`;

async function mockPuter(page) {
    await page.route('**/puter-sdk.js', (route) =>
        route.fulfill({ contentType: 'application/javascript', body: PUTER_MOCK }),
    );
}

async function openPdf(page, doc, name = 'reading.pdf') {
    const chooser = page.waitForEvent('filechooser');
    await page.getByRole('button', { name: /Open a PDF/ }).click();
    await (await chooser).setFiles({
        name,
        mimeType: 'application/pdf',
        buffer: Buffer.from(await doc.save()),
    });
    await expect(page.locator('.page-caption')).toHaveText(`Page 1 of ${doc.getPageCount()}`);
}

function addOutline(doc, tree) {
    const context = doc.context;
    const root = context.nextRef();
    const build = (items, parent) => {
        const refs = items.map(() => context.nextRef());
        items.forEach((item, i) => {
            const dict = context.obj({
                Title: PDFHexString.fromText(item.title),
                Parent: parent,
                Dest: [doc.getPage(item.page).ref, 'XYZ', PDFNull, PDFNull, PDFNull],
            });
            if (i > 0) dict.set(PDFName.of('Prev'), refs[i - 1]);
            if (i < refs.length - 1) dict.set(PDFName.of('Next'), refs[i + 1]);
            context.assign(refs[i], dict);
        });
        return [refs[0], refs.at(-1), refs.length];
    };
    const [first, last, count] = build(tree, root);
    context.assign(
        root,
        context.obj({ Type: 'Outlines', First: first, Last: last, Count: count }),
    );
    doc.catalog.set(PDFName.of('Outlines'), root);
}

async function fourPagePdf({ outlined = false } = {}) {
    const doc = await PDFDocument.create();
    const font = await doc.embedFont(StandardFonts.Helvetica);
    const lines = [
        'Hello world from page one',
        'Second page has no greeting',
        'Hello again on page three',
        'Fourth page closes it',
    ];
    for (const line of lines) {
        const sheet = doc.addPage([420, 560]);
        sheet.drawText(line, { x: 40, y: 500, size: 16, font });
    }
    if (outlined)
        addOutline(doc, [
            { title: 'Introduction', page: 0 },
            { title: 'Methods', page: 1 },
            { title: 'Analysis', page: 3 },
        ]);
    return doc;
}

async function start(page, doc) {
    // An unpicked model fails the request before anything is sent (issue #28).
    await page.addInitScript(() =>
        localStorage.setItem('fusion-office.ai-model', 'reading-test-model'),
    );
    await mockPuter(page);
    await page.goto('/#library');
    await openPdf(page, doc);
}

/** Enter or leave read mode from the View menu (or the folded phone menu).
    Checked items render as menuitemcheckbox (src/lib/menu.js). */
async function toggleReadMode(page) {
    const bar = page.getByRole('menubar', { name: 'PDF menus' });
    const item = page
        .getByRole('menu')
        .getByRole('menuitemcheckbox', { name: 'Read mode', exact: true });
    if (await bar.isVisible()) {
        await bar.getByRole('menuitem', { name: 'View', exact: true }).click();
        await item.click();
        return;
    }
    await page.getByRole('button', { name: 'Menu', exact: true }).click();
    if (await item.count()) return item.click();
    for (const section of ['Page', 'Edit', 'View', 'Insert']) {
        await page.getByRole('menu').getByRole('menuitem', { name: section, exact: true }).click();
        if (await item.count()) return item.click();
        await page.keyboard.press('Escape');
    }
    throw new Error('Read mode is not in the phone menu');
}

/** Select the words of the current page through the selection API; a touch
    triple-click is unreliable, and this matches what a drag selection ends at.
    The layer can be re-rendered while the display switches, so the selection
    is retried until the popup settles on it. */
async function selectWords(page) {
    await page.evaluate(() => {
        const layer = document.querySelector('.textLayer');
        const range = document.createRange();
        range.selectNodeContents(layer);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
    });
}

async function selectWordsUntilPopup(page, popup) {
    await expect
        .poll(async () => {
            await selectWords(page);
            return popup.isVisible();
        })
        .toBe(true);
}

test.describe('desktop reading', () => {
    test.skip(({ isMobile }) => isMobile, 'Desktop read mode tests use the wide layout.');

    test('read mode switches to a spread and Escape restores the previous display', async ({
        page,
    }) => {
        await page.addInitScript(() => localStorage.setItem('pdf-editor:page-display', 'single'));
        await start(page, await fourPagePdf());
        await toggleReadMode(page);
        await expect(page.locator('.page-stack')).toHaveClass(/two-up/);
        await expect(page.locator('.editor')).toHaveClass(/read-mode/);
        await expect(page.locator('.appbar')).toBeHidden();
        await expect(page.locator('.tools-pane')).toBeHidden();
        await page.keyboard.press('Escape');
        await expect(page.locator('.editor')).not.toHaveClass(/read-mode/);
        await expect(page.locator('.page-stack')).toHaveClass(/single-page/);
        await expect(page.locator('.page-stack')).not.toHaveClass(/two-up/);
        await expect(page.locator('.appbar')).toBeVisible();
    });

    test('selecting words while reading offers AI actions by the selection', async ({ page }) => {
        const errors = [];
        page.on('pageerror', (error) => errors.push(error.message));
        const requests = await mockGateway(page, { answer: 'Hello means hello.' });
        await start(page, await fourPagePdf());
        await toggleReadMode(page);
        const popup = page.locator('.reading-popup');
        await selectWordsUntilPopup(page, popup);
        await popup.getByRole('button', { name: 'Translate' }).click();
        await expect(popup.locator('.reading-popup-answer')).toHaveText('Hello means hello.');
        expect(requests).toHaveLength(1);
        expect(requests[0].stream).toBe(false);
        expect(requests[0].messages.at(-1).content).toContain('Hello world');
        // Collapsing the selection dismisses the popup again.
        await page.mouse.click(20, 20);
        await expect(popup).toBeHidden();
        expect(errors).toEqual([]);
    });

    test('a gateway that is down explains itself instead of throwing', async ({ page }) => {
        const errors = [];
        page.on('pageerror', (error) => errors.push(error.message));
        await page.route('**/__fusion_gateway/v1/chat/completions', (route) => route.abort());
        await start(page, await fourPagePdf());
        await toggleReadMode(page);
        const popup = page.locator('.reading-popup');
        await selectWordsUntilPopup(page, popup);
        await popup.getByRole('button', { name: 'Summarize' }).click();
        await expect(popup.locator('.reading-popup-status')).toHaveText(
            'The AI service could not be reached. Check that the AI service is running.',
        );
        await expect(popup.locator('.reading-popup-answer')).toBeHidden();
        expect(errors).toEqual([]);
    });

    test('the outline can still steer reading while read mode hides the tools', async ({ page }) => {
        await start(page, await fourPagePdf({ outlined: true }));
        await toggleReadMode(page);
        await expect(page.locator('.appbar')).toBeHidden();
        // The side panel and its tabs stay reachable in read mode.
        if (!(await page.locator('#page-sidebar').isVisible()))
            await page.getByRole('button', { name: 'Toggle pages panel', exact: true }).click();
        const tabs = page.getByRole('tablist', { name: 'Side panel' });
        await tabs.getByRole('tab', { name: 'Outline', exact: true }).click();
        const tree = page.getByRole('tree', { name: 'Document outline' });
        await tree.getByRole('treeitem', { name: 'Analysis', exact: true }).click();
        await expect(page.locator('.page-caption')).toHaveText('Page 4 of 4');
        await expect(page.locator('.editor')).toHaveClass(/read-mode/);
    });
});

test.describe('phone reading', () => {
    test.skip(({ isMobile }) => !isMobile, 'Phone-only layout check.');

    test('read mode on a phone keeps one column and the popup still answers', async ({ page }) => {
        const requests = await mockGateway(page, { answer: 'The pages greet you.' });
        await start(page, await fourPagePdf());
        await toggleReadMode(page);
        await expect(page.locator('.appbar')).toBeHidden();
        await expect(page.locator('.page-stack')).not.toHaveClass(/two-up/);
        const popup = page.locator('.reading-popup');
        await selectWordsUntilPopup(page, popup);
        await popup.getByRole('button', { name: 'Summarize' }).click();
        await expect(popup.locator('.reading-popup-answer')).toHaveText('The pages greet you.');
        expect(requests).toHaveLength(1);
    });
});
