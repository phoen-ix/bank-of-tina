import { acceptNextDialog, expect, expectToast, inbox, openMail, sendNow, test } from './lib';

/* What the operator sets in Settings, read in the mail of the person it is for
 * (COVERAGE.c.md, U4-U5): the site admin's summary, the weekly email's text. */

test('U4 the site admin the operator picks gets the admin summary of every active member but themselves, until it is switched off', async ({
  page,
  person,
  given,
}) => {
  const [tina, member, gone] = [await given.member(), await given.member(), await given.inactive()];

  await page.goto('/settings?tab=general');
  await page.getByLabel('Site Admin', { exact: true }).selectOption({ label: `${tina.name} (${tina.email})` });
  await page.locator('#tab-general').getByRole('button', { name: 'Save' }).click();
  await expectToast(page, 'General settings saved.');
  await page.goto('/settings?tab=email');
  await page.getByLabel('Send admin summary email').check();
  await page.getByRole('button', { name: 'Save Settings' }).click();
  await expectToast(page, 'Settings saved.');
  await sendNow(page);

  const hers = await person();
  await openMail(hers, tina.email, /Admin Summary/);
  await expect(hers.getByText('All Active Users')).toBeVisible();
  const table = hers.getByRole('table');
  await expect(table).toContainText(member.name);
  await expect(table).not.toContainText(gone.name);
  await expect(table).not.toContainText(tina.name);

  await page.goto('/settings?tab=email');
  await page.getByLabel('Send admin summary email').uncheck();
  await page.getByRole('button', { name: 'Save Settings' }).click();
  await expectToast(page, 'Settings saved.');
  await sendNow(page);
  const subjects = await inbox(tina.email);
  expect(subjects.filter((s) => s.includes('Admin Summary'))).toHaveLength(1);
  expect(subjects.filter((s) => s.includes('Weekly Balance Update'))).toHaveLength(2);
});

test('U5 the weekly email text the operator writes is the email a member gets, until it is reset to the default', async ({
  page,
  person,
  given,
}) => {
  const member = await given.member();
  const weekly = page.locator('.card').filter({ hasText: 'Weekly Balance Email' });

  await page.goto('/settings?tab=templates');
  await weekly.getByLabel('Subject').fill('Tina says hello ([Date])');
  await weekly.getByLabel('Greeting').fill('Servus [Name]!');
  await weekly.getByLabel('Footer line 2').fill('Your balance: [Balance] ([BalanceStatus])');
  await page.getByRole('button', { name: 'Save Templates' }).click();
  await expectToast(page, 'Templates saved.');
  await sendNow(page);

  const theirs = await person();
  await openMail(theirs, member.email, /^Tina says hello \(\d{4}-\d{2}-\d{2}\)$/);
  await expect(theirs.getByText(`Servus ${member.name}!`)).toBeVisible();
  await expect(theirs.getByText('Your balance: €0.00 (Your balance is settled)')).toBeVisible();

  await page.goto('/settings?tab=templates');
  const confirmed = acceptNextDialog(page);
  await page.getByRole('button', { name: /Reset to Defaults$/ }).click();
  await expectToast(page, 'Templates reset to defaults.');
  expect(await confirmed).toBe('Reset all templates and colors to defaults?');
  await sendNow(page);
  await openMail(theirs, member.email, /^Bank of Tina - Weekly Balance Update/);
  await expect(theirs.getByText(`Hi ${member.name},`)).toBeVisible();
  await expect(theirs.getByText(/^Your balance:/)).toHaveCount(0);
  expect(await inbox(member.email)).toHaveLength(2);
});
