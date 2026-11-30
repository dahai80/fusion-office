import { expect } from '@playwright/test';

export async function reopenDocx(page, input, path, text, options = {}) {
  // A round trip has identical text in both views. Wait for the old input to
  // detach before asserting content or dispatching selection into the new one.
  const previous = await input.elementHandle();
  page.once('dialog', dialog => dialog.accept());
  await page.getByLabel('Open DOCX file').setInputFiles(path);
  // Opening over unsaved changes asks through an in-page confirm dialog;
  // accept it the same way a native confirm would be accepted. When the
  // document is clean no dialog appears and the wait times out harmlessly.
  const guard = page.locator('.modal-panel', { hasText: 'Open another document?' });
  await guard.getByRole('button', { name: 'Open', exact: true }).click({ timeout: 2500 }).catch(() => {});
  await expect.poll(() => previous.evaluate(el => el.isConnected), options).toBe(false);
  await previous.dispose();
  await expect(input).toHaveValue(text, options);
}
