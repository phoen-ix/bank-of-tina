import { acceptNextDialog, expect, expectToast, inbox, openMail, sendNow, test, uid } from './lib';

/* What reaches a member (COVERAGE.c.md, U1-U3): the expense another member
 * records, the operator's deactivation, the operator's change of their
 * address - on their own page and in the weekly email at their address. */

test('U1 an expense the buyer records reaches the debtor on their page and in their weekly email, and leaves both when deleted', async ({
  page,
  person,
  given,
}) => {
  const [buyer, debtor] = [await given.member(), await given.member()];
  const what = `Pizza run ${uid()}`;

  const buyers = await person();
  await buyers.goto('/');
  await buyers.getByRole('link', { name: 'Record Expense' }).click();
  await buyers.getByLabel('Who paid?').selectOption({ label: buyer.name });
  await buyers.getByLabel('Description', { exact: true }).fill(what);
  const item = buyers.locator('.expense-item').first();
  await item.getByLabel('Item name').fill('Margherita');
  await item.getByLabel('Price').fill('7.50');
  await item.getByLabel('Who owes?').selectOption({ label: debtor.name });
  await buyers.getByRole('button', { name: 'Record Expense' }).click();
  await expectToast(buyers, 'Expense recorded successfully!');

  const debtors = await person();
  await debtors.goto('/');
  await expect(debtors.getByRole('row').filter({ hasText: debtor.name })).toContainText('€-7.50');
  await debtors.getByRole('link', { name: debtor.name }).click();
  await expect(debtors.locator('h4.balance-negative')).toHaveText('€-7.50');
  const entry = debtors.locator('.list-group-item').filter({ hasText: what });
  await expect(entry).toContainText(`Paid €7.50 to ${buyer.name}`);
  await expect(entry).toContainText('Margherita (€7.50)');

  await sendNow(page);
  const mail = await person();
  await openMail(mail, debtor.email, /Weekly Balance Update/);
  await expect(mail.getByRole('heading', { name: '€-7.50' })).toBeVisible();
  const line = mail.getByRole('row').filter({ hasText: what });
  await expect(line).toContainText(`→ ${buyer.name}`);
  await expect(line).toContainText('-€7.50');

  // The buyer deletes it from their own page.
  await buyers.goto('/');
  await buyers.getByRole('link', { name: buyer.name }).click();
  await expect(buyers.locator('h4.balance-positive')).toHaveText('€7.50');
  const confirmed = acceptNextDialog(buyers);
  await buyers.locator('.list-group-item').filter({ hasText: what }).getByRole('button', { name: 'Delete' }).click();
  await expectToast(buyers, 'Transaction deleted.');
  expect(await confirmed).toBe('Delete this transaction? Balances will be reversed.');

  await debtors.reload();
  await expect(debtors.locator('h4.balance-positive')).toHaveText('€0.00');
  await expect(debtors.getByText('No transactions yet for this user.')).toBeVisible();
  await sendNow(page);
  await openMail(mail, debtor.email, /Weekly Balance Update/);
  await expect(mail.getByRole('heading', { name: '€0.00' })).toBeVisible();
  await expect(mail.getByText('No recent transactions')).toBeVisible();
  expect(await inbox(debtor.email)).toHaveLength(2);
});

test('U2 a member the operator deactivates gets no weekly email, and gets it again once reactivated', async ({
  page,
  person,
  given,
}) => {
  const member = await given.member();
  const card = (title: string) =>
    page.locator('#tab-users .card').filter({ hasText: title }).locator('tr').filter({ hasText: member.name });

  await page.goto('/settings?tab=users');
  const confirmed = acceptNextDialog(page);
  await card('Active Users').getByRole('button', { name: 'Deactivate' }).click();
  await expectToast(page, `User ${member.name} has been deactivated.`);
  expect(await confirmed).toBe(`Deactivate ${member.name}?`);
  await sendNow(page);
  expect(await inbox(member.email)).toEqual([]);

  await page.goto('/settings?tab=users');
  await card('Deactivated Users').getByRole('button', { name: 'Reactivate' }).click();
  await expectToast(page, `User ${member.name} has been activated.`);
  await sendNow(page);
  const theirs = await person();
  await openMail(theirs, member.email, /Weekly Balance Update/);
  await expect(theirs.getByText(`Hi ${member.name},`)).toBeVisible();
  expect(await inbox(member.email)).toHaveLength(1);
});

test("U3 after the operator changes an address, the old mail's unsubscribe link is dead and the new mail's works", async ({
  page,
  person,
  given,
  guard,
}) => {
  guard.allow(/404/); // the dead link's page answers 404
  const member = await given.member();
  const moved = `moved.${uid()}@e2e.example`;
  await sendNow(page);
  const theirs = await person();
  await openMail(theirs, member.email, /Weekly Balance Update/);

  await page.goto('/');
  await page.getByRole('link', { name: member.name }).click();
  await page.getByRole('button', { name: 'Edit User' }).click();
  const dialog = page.getByRole('dialog', { name: 'Edit User' });
  await dialog.getByLabel('Email', { exact: true }).fill(moved);
  await dialog.getByRole('button', { name: 'Save Changes' }).click();
  await expectToast(page, 'User updated successfully!');
  await expect(page.getByText(moved)).toBeVisible();

  // The mail still in the old inbox.
  await theirs.getByRole('link', { name: 'Unsubscribe from these emails' }).click();
  await expect(theirs.getByText('This unsubscribe link is no longer valid.')).toBeVisible();

  await sendNow(page);
  expect(await inbox(member.email)).toHaveLength(1);
  await openMail(theirs, moved, /Weekly Balance Update/);
  await theirs.getByRole('link', { name: 'Unsubscribe from these emails' }).click();
  await expect(theirs.getByText(`Stop the weekly balance email to ${moved}?`)).toBeVisible();
  await theirs.getByRole('button', { name: 'Unsubscribe' }).click();
  await expect(theirs.getByText(`${member.name} no longer gets the weekly balance email.`)).toBeVisible();

  // The operator sees it on the member's page.
  await page.goto('/');
  await page.getByRole('link', { name: member.name }).click();
  await page.getByRole('button', { name: 'Edit User' }).click();
  await expect(dialog.getByLabel('Send weekly balance email')).not.toBeChecked();
});
