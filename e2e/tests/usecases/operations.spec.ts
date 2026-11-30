import type { Page } from '@playwright/test';

import { acceptNextDialog, download, expect, expectToast, nextSlot, openMail, test, uid } from './lib';

/* What whoever runs the app does to everyone's data and clock (COVERAGE.c.md,
 * U6-U7): a backup taken home and restored, and the schedules firing. */

const row = (page: Page, file: string) => page.locator('#tab-backup tr').filter({ hasText: file });

/** Restore `file` from the backup list, confirmed; the safety backup the toast names. */
async function restore(page: Page, file: string): Promise<string> {
  const confirmed = acceptNextDialog(page);
  await row(page, file).getByRole('button', { name: 'Restore' }).click();
  const done = page
    .locator('#toastContainer .toast-body')
    .filter({ hasText: `Restore from ${file} completed successfully.` });
  await expect(done).toBeAttached();
  expect(await confirmed).toContain('Restore from this backup?');
  return /saved as (bot_backup_\S+\.tar\.gz)\.$/.exec((await done.textContent())!.trim())![1]!;
}

test('U6 a backup the operator downloads and uploads again brings back what was, and the safety backup undoes that', async ({
  page,
  person,
  given,
}) => {
  const member = await given.member();
  await given.deposit(member, '10', `Before ${uid()}`);

  await page.goto('/settings?tab=backup');
  await page.getByRole('button', { name: 'Create Backup Now' }).click();
  const created = page.locator('#toastContainer .toast-body').filter({ hasText: 'Backup created: ' });
  await expect(created).toBeAttached();
  const taken = (await created.textContent())!.replace('Backup created: ', '').trim();
  const file = await download(page, row(page, taken).getByRole('link', { name: 'Download' }));

  // Later, the member pays in more.
  const later = `After ${uid()}`;
  const theirs = await person();
  await theirs.goto('/');
  await theirs.getByRole('link', { name: 'Add Money' }).click();
  const deposit = theirs.locator('#deposit');
  await deposit.getByLabel('User').selectOption({ label: member.name });
  await deposit.getByLabel('Amount (€)').fill('5');
  await deposit.getByLabel('Description (optional)').fill(later);
  await deposit.getByRole('button', { name: 'Add Money' }).click();
  await expectToast(theirs, 'Deposit of €5.00 added successfully!');
  await theirs.getByRole('link', { name: member.name }).click();
  await expect(theirs.locator('h4.balance-positive')).toHaveText('€15.00');

  // The operator uploads the file their browser saved, and restores it.
  await page.locator('#backupFileInput').setInputFiles(file);
  await page.locator('#uploadBtn').click();
  await expect(page.locator('#uploadStatus')).toContainText('Upload complete: bot_backup_');
  const uploaded = (await page.locator('#uploadStatus').textContent())!.replace('Upload complete: ', '').trim();
  await expect(row(page, uploaded)).toBeVisible(); // the page reloads by itself
  const safety = await restore(page, uploaded);

  await theirs.reload();
  await expect(theirs.locator('h4.balance-positive')).toHaveText('€10.00');
  await expect(theirs.getByText(later)).toHaveCount(0);

  await restore(page, safety);
  await theirs.reload();
  await expect(theirs.locator('h4.balance-positive')).toHaveText('€15.00');
  await expect(theirs.getByText(later)).toBeVisible();
});

test('U7 the schedules the operator sets fire on the clock: the weekly email in the language set, auto-collect, and the backup with its mail to the site admin', async ({
  page,
  person,
  given,
}) => {
  // The schedule selects go in 5-minute steps: the run is up to 6.5 minutes away.
  test.setTimeout(9 * 60_000);
  const id = uid();
  const [member, tina, buyer] = [await given.member(), await given.member(), await given.member()];
  await given.siteAdmin(tina);
  for (const n of [1, 2]) await given.expense(buyer, `Lunch ${n} ${id}`, [[`Bao ${id}`, '3.10', member]]);
  const { hour, minute, at } = nextSlot();

  await page.goto('/settings?tab=email');
  const email = page.locator('#tab-email');
  await email.getByLabel('Enable automatic schedule').check();
  await email.getByLabel('Day').selectOption('Every day');
  await email.getByLabel('Time (24-hour)').selectOption(hour);
  await email.getByLabel('Minute').selectOption(minute);
  await email.getByRole('button', { name: 'Save Schedule' }).click();
  await expectToast(page, 'Schedule saved and enabled.');
  await expect(page.getByText(`Emails will be sent every day at ${hour}:${minute} (Europe/Vienna).`)).toBeVisible();

  await page.goto('/settings?tab=common-items');
  const common = page.locator('#tab-common-items');
  await common.getByLabel('Enable auto-collect').check();
  await common.getByLabel('Item names').check();
  for (const threshold of await common.getByLabel('Min occurrences:').all()) await threshold.fill('2');
  await common.getByLabel('Run', { exact: true }).selectOption('Every day');
  await common.getByLabel('Hour').selectOption(hour);
  await common.getByLabel('Minute').selectOption(minute);
  await common.getByRole('button', { name: 'Save Auto-Collect' }).click();
  await expectToast(page, 'Auto-collect schedule saved and enabled.');

  await page.goto('/settings?tab=backup');
  const backup = page.locator('#tab-backup');
  await backup.getByLabel('Enable automatic backups').check();
  await backup.getByLabel('Send backup status email to site admin').check();
  await backup.getByLabel('Run', { exact: true }).selectOption('Every day');
  await backup.getByLabel('Hour').selectOption(hour);
  await backup.getByLabel('Minute').selectOption(minute);
  await backup.getByRole('button', { name: 'Save Schedule' }).click();
  await expectToast(page, 'Backup schedule saved and enabled.');

  // Last, the app speaks German - to everyone, and in what the jobs send.
  await page.goto('/settings?tab=general');
  await page.getByLabel('Language').selectOption('Deutsch');
  await page.locator('#tab-general').getByRole('button', { name: 'Save' }).click();
  await expectToast(page, 'Allgemeine Einstellungen gespeichert.');

  const wait = at - Date.now() + 60_000;
  const theirs = await person();
  await openMail(theirs, member.email, /^Bank of Tina - Wöchentliches Saldo-Update \(\d{4}-\d{2}-\d{2}\)$/, wait);
  await expect(theirs.getByText(`Hallo ${member.name},`)).toBeVisible();
  await expect(theirs.getByText('Aktueller Saldo')).toBeVisible();
  await expect(theirs.getByRole('heading', { name: '€-6.20' })).toBeVisible();

  const hers = await person();
  await openMail(hers, tina.email, /^Bank of Tina - Backup Erfolgreich \(\d{4}-\d{2}-\d{2}\)$/, wait);
  await expect(hers.getByText('Geplanter Backup-Bericht')).toBeVisible();
  await expect(hers.getByText('Backup erfolgreich erstellt')).toBeVisible();
  const file = (await hers.getByText(/^bot_backup_\S+\.tar\.gz$/).textContent())!.trim();
  await page.goto('/settings?tab=backup');
  await expect(row(page, file)).toBeVisible();

  const buyers = await person();
  await buyers.goto('/transaction/add');
  await expect(buyers.locator(`#commonItemsList option[value="Bao ${id}"]`)).toBeAttached();
});
