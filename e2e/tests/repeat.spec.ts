import { expect, expectToast, test, uid } from './fixtures';

/* The same thing done twice in a row, by mouse and keyboard alone.
 *
 * Every other spec does each action once on a fresh page, which is how the
 * edit-member dialog shipped keeping what was typed into it before Cancel: the
 * next Save stored it (fixed 2026-11-22). Here the SECOND use is the point, and
 * between the two nothing happens that a person would not do. The repeats that
 * change global settings live with their own spec in global/ ("twice: ..."). */

test('edit member dialog: Cancel, × and Escape drop what was typed, the next Save stores none of it', async ({
  page,
  app,
}) => {
  const u = await app.addUser();
  await page.goto(`/user/${u.id}`);
  const dialog = page.getByRole('dialog', { name: 'Edit User' });
  const name = dialog.getByLabel('Name', { exact: true });
  const optIn = dialog.getByLabel('Send weekly balance email');
  const close = [
    () => dialog.getByRole('button', { name: 'Cancel' }).click(),
    () => dialog.getByRole('button', { name: 'Close' }).click(),
    () => page.keyboard.press('Escape'),
  ];
  for (const leave of close) {
    await page.getByRole('button', { name: 'Edit User' }).click();
    await expect(name).toHaveValue(u.name);
    await expect(optIn).toBeChecked();
    await name.fill(`Typed then dropped ${uid()}`);
    await optIn.uncheck();
    await leave();
    await expect(dialog).toBeHidden();
  }
  await page.getByRole('button', { name: 'Edit User' }).click();
  await expect(name).toHaveValue(u.name);
  await dialog.getByRole('button', { name: 'Save Changes' }).click();
  await expectToast(page, 'User updated successfully!');
  await expect(page.locator('.card-header').first()).toContainText(u.name);
  await page.getByRole('button', { name: 'Edit User' }).click();
  await expect(optIn).toBeChecked();
});

test('two members added in a row on the Users tab', async ({ page }) => {
  const [first, second] = [`Row One ${uid()}`, `Row Two ${uid()}`];
  await page.goto('/settings?tab=users');
  const tab = page.locator('#tab-users');
  for (const name of [first, second]) {
    await expect(tab.getByLabel('Name', { exact: true })).toHaveValue('');
    await tab.getByLabel('Name', { exact: true }).fill(name);
    await tab.getByLabel('Email', { exact: true }).fill(`${name.replaceAll(' ', '.').toLowerCase()}@e2e.example`);
    await tab.getByRole('button', { name: 'Add' }).click();
    await expectToast(page, `User ${name} added successfully!`);
  }
  await expect(tab.getByRole('link', { name: first })).toBeVisible();
  await expect(tab.getByRole('link', { name: second })).toBeVisible();
});

test('two expenses in a row: the second form starts empty, both are recorded', async ({ page, app }) => {
  const [buyer, a] = [await app.addUser(), await app.addUser()];
  const desc = `Twice ${uid()}`;
  await page.goto('/transaction/add');
  for (const price of ['4.20', '5.30']) {
    const rows = page.locator('.expense-item');
    await expect(rows).toHaveCount(3);
    await expect(page.locator('#totalAmount')).toHaveText('0.00');
    await expect(page.getByLabel('Description', { exact: true })).toHaveValue('');
    await page.getByLabel('Who paid?').selectOption({ label: buyer.name });
    await page.getByLabel('Description', { exact: true }).fill(desc);
    await rows.nth(0).getByLabel('Item name').fill('Soup');
    await rows.nth(0).getByLabel('Price').fill(price);
    await rows.nth(0).getByLabel('Who owes?').selectOption({ label: a.name });
    await page.getByRole('button', { name: 'Record Expense' }).click();
    await expectToast(page, 'Expense recorded successfully!');
    await expect(page).toHaveURL('/');
    await page.getByRole('link', { name: 'Record Expense' }).click();
  }
  expect(await app.balance(a)).toBe('€-9.50');
  expect(await app.transactionIds(desc)).toHaveLength(2);
});

test('a double-clicked submit records once', async ({ page, app }) => {
  const [buyer, a] = [await app.addUser(), await app.addUser()];
  const [expense, deposit] = [`Double ${uid()}`, `Double ${uid()}`];
  await page.goto('/transaction/add');
  await page.getByLabel('Who paid?').selectOption({ label: buyer.name });
  await page.getByLabel('Description', { exact: true }).fill(expense);
  const row = page.locator('.expense-item').first();
  await row.getByLabel('Item name').fill('Tea');
  await row.getByLabel('Price').fill('2');
  await row.getByLabel('Who owes?').selectOption({ label: a.name });
  await page.getByRole('button', { name: 'Record Expense' }).dblclick();
  await expectToast(page, 'Expense recorded successfully!');

  await page.goto('/transaction/add?type=deposit');
  const dep = page.locator('#deposit');
  await dep.getByLabel('User').selectOption({ label: a.name });
  await dep.getByLabel('Amount (€)').fill('3');
  await dep.getByLabel('Description (optional)').fill(deposit);
  await dep.getByRole('button', { name: 'Add Money' }).dblclick();
  await expectToast(page, 'Deposit of €3.00 added successfully!');

  expect(await app.transactionIds(expense)).toHaveLength(1);
  expect(await app.transactionIds(deposit)).toHaveLength(1);
  expect(await app.balance(a)).toBe('€1.00');
});

test('Back after a deposit: the form can be sent again', async ({ page, app }) => {
  const u = await app.addUser();
  await page.goto('/');
  await page.getByRole('link', { name: 'Add Money' }).click();
  const dep = page.locator('#deposit');
  await dep.getByLabel('User').selectOption({ label: u.name });
  await dep.getByLabel('Amount (€)').fill('2');
  await dep.getByRole('button', { name: 'Add Money' }).click();
  await expectToast(page, 'Deposit of €2.00 added successfully!');
  await page.goBack();
  await expect(dep.getByRole('button', { name: 'Add Money' })).toBeEnabled();
  await dep.getByLabel('User').selectOption({ label: u.name });
  await dep.getByLabel('Amount (€)').fill('5');
  await dep.getByRole('button', { name: 'Add Money' }).click();
  await expectToast(page, 'Deposit of €5.00 added successfully!');
  expect(await app.balance(u)).toBe('€7.00');
});

test('Add Item twice: two new empty rows, both counted', async ({ page, app }) => {
  const [buyer, a] = [await app.addUser(), await app.addUser()];
  await page.goto('/transaction/add');
  await page.getByLabel('Who paid?').selectOption({ label: buyer.name });
  const rows = page.locator('.expense-item');
  const add = page.getByRole('button', { name: 'Add Item' });
  await add.click();
  await rows.nth(3).getByLabel('Item name').fill('Water');
  await rows.nth(3).getByLabel('Price').fill('1.20');
  await rows.nth(3).getByLabel('Who owes?').selectOption({ label: a.name });
  await add.click();
  await expect(rows).toHaveCount(5);
  await expect(rows.nth(4).getByLabel('Item name')).toHaveValue('');
  await expect(rows.nth(4).getByLabel('Price')).toHaveValue('');
  await rows.nth(4).getByLabel('Item name').fill('Juice');
  await rows.nth(4).getByLabel('Price').fill('2.30');
  await rows.nth(4).getByLabel('Who owes?').selectOption({ label: a.name });
  await expect(page.locator('#totalAmount')).toHaveText('3.50');
});

test('one deposit edited twice: the balance follows each edit', async ({ page, app }) => {
  const u = await app.addUser();
  const desc = `Edit twice ${uid()}`;
  await app.deposit(u, '10', desc);
  await page.goto(`/user/${u.id}`);
  for (const [amount, balance] of [
    ['12', '€12.00'],
    ['7', '€7.00'],
  ] as const) {
    await page
      .getByRole('row')
      .or(page.locator('.list-group-item'))
      .filter({ hasText: desc })
      .getByRole('link', { name: 'Edit' })
      .click();
    await page.getByLabel('Amount (€)').fill(amount);
    await page.getByRole('button', { name: 'Save Changes' }).click();
    await expectToast(page, 'Transaction updated successfully!');
    expect(await app.balance(u)).toBe(balance);
  }
});
