import type { Locator, Page } from '@playwright/test';

import {
  acceptNextDialog,
  clientIp,
  expect,
  expectToast,
  GENERAL,
  SMTP,
  test as base,
  uid,
  type App,
  type User,
} from '../fixtures';

/* Use cases: a chain in which one person hands something to another - an
 * expense, a setting, a mailed link, a backup - and the next person USES it
 * (COVERAGE.c.md).
 *
 * The app has no login. The people it knows are its members (a buyer, a
 * debtor), whoever runs it (the operator, in Settings) and the site admin, the
 * "bank" who gets the admin mails; and what it sends them by mail. The other
 * specs set these chains up with form POSTs (`app.post`) and read the outcome
 * from the page HTML (`app.balance`) or the API, so the mail a member gets
 * after an expense, a deactivation or an email change was never read, and no
 * scheduled run ever fired (audit 2026-11-22).
 *
 * The rules here, pinned by tests/test_test_hygiene.py:
 * - Every person uses the app in a browser of their own (`person()`), with
 *   their own client address; the test's `page` is the operator.
 * - What is handed over is the SAME thing that is used: the mail sent to that
 *   address, opened in the person's browser (`openMail`), its link clicked;
 *   the file the operator's browser downloaded.
 * - The outcome is read on the affected person's screen.
 * - A use-case spec posts nothing and imports only `./lib`. Facts a use case
 *   is not about (a member who already exists, a deposit made earlier) come
 *   from `given` below, the one place that posts. Every use case starts from
 *   the baseline (`GENERAL`, Mailpit as the mail server, no schedule, default
 *   templates) and puts it back, so `scripts/e2e.sh tests/usecases --no-deps`
 *   runs them alone. */

export { acceptNextDialog, expect, expectToast, uid };
export type { User };

const MAILPIT = process.env.MAILPIT_URL ?? '';

async function baseline(app: App): Promise<void> {
  await app.post('/settings/general', GENERAL);
  await app.post('/settings/email', SMTP);
  await app.post('/settings/templates/reset', {});
  // An empty form switches each schedule off.
  for (const path of ['/settings/schedule', '/settings/backup', '/settings/common-auto']) await app.post(path, {});
}

type Item = [name: string, price: string, debtor: User];

export const test = base.extend<{
  baseline: void;
  person: () => Promise<Page>;
  given: {
    member: (opts?: { name?: string; email?: string }) => Promise<User>;
    inactive: () => Promise<User>;
    siteAdmin: (who: User) => Promise<void>;
    deposit: (who: User, amount: string, description: string) => Promise<void>;
    expense: (buyer: User, description: string, items: Item[]) => Promise<void>;
  };
}>({
  baseline: [
    async ({ app }, use, info) => {
      info.skip(!MAILPIT, 'needs the Mailpit of scripts/e2e.sh (MAILPIT_URL)');
      await baseline(app);
      await use();
      await baseline(app);
    },
    { auto: true },
  ],

  /** Another person at the app: a browser of their own (cookies, the tab the
   * settings page remembers) and a client address of their own, watched for
   * errors like the test's page. */
  person: async ({ browser, guard }, use) => {
    const opened: Page[] = [];
    await use(async () => {
      const page = await (await browser.newContext({ extraHTTPHeaders: { 'X-Forwarded-For': clientIp() } })).newPage();
      guard.watch(page);
      opened.push(page);
      return page;
    });
    for (const page of opened) await page.context().close();
  },

  /** Background facts, posted through the app's forms: what a use case needs
   * but is not about. Never the act under test, and never the check of its outcome. */
  given: async ({ app }, use) => {
    await use({
      member: (opts) => app.addUser(opts),
      /** A member someone deactivated earlier. */
      inactive: async () => {
        const u = await app.addUser();
        await app.post(`/user/${u.id}/toggle-active`, {});
        return u;
      },
      /** The site admin someone picked earlier in Settings → General. */
      siteAdmin: async (who) =>
        void (await app.post('/settings/general', { ...GENERAL, site_admin_id: String(who.id) })),
      deposit: (who, amount, description) => app.deposit(who, amount, description),
      expense: (buyer, description, items) => app.expense(buyer, description, items),
    });
  },
});

interface Mail {
  ID: string;
  Subject: string;
}

async function mailsTo(address: string): Promise<Mail[]> {
  const res = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${address}"`)}`);
  expect(res.ok).toBe(true);
  return ((await res.json()) as { messages: Mail[] }).messages;
}

/** The subjects in the inbox of `address`, newest first. */
export async function inbox(address: string): Promise<string[]> {
  return (await mailsTo(address)).map((m) => m.Subject);
}

/** `who` opens the newest mail to `address` whose subject matches, once it is
 * there: its HTML, as their mail program shows it. */
export async function openMail(who: Page, address: string, subject: RegExp, timeout = 10_000): Promise<void> {
  let id = '';
  await expect
    .poll(async () => (id = (await mailsTo(address)).find((m) => subject.test(m.Subject))?.ID ?? ''), {
      timeout,
      message: `a mail to ${address} with the subject ${subject}`,
    })
    .not.toBe('');
  await who.goto(`${MAILPIT}/view/${id}.html`);
}

/** The operator presses Send Emails Now: every active member who wants it gets their weekly email. */
export async function sendNow(page: Page): Promise<void> {
  await page.goto('/settings?tab=email');
  await page.getByRole('button', { name: 'Send Emails Now' }).click();
  await expectToast(page, /^\d+ email\(s\) sent, 0 failed\.$/);
}

/** Click `trigger` and keep the file the browser downloads under its own name; its path. */
export async function download(page: Page, trigger: Locator): Promise<string> {
  const [file] = await Promise.all([page.waitForEvent('download'), trigger.click()]);
  const path = test.info().outputPath(file.suggestedFilename());
  await file.saveAs(path);
  return path;
}

/** The next time the schedule selects offer (5-minute steps) at least `lead`
 * ms from now, on the clock of the app's timezone: ['07', '35'], and when that is. */
export function nextSlot(lead = 90_000): { hour: string; minute: string; at: number } {
  const at = Math.ceil((Date.now() + lead) / 300_000) * 300_000;
  const clock = new Intl.DateTimeFormat('en-GB', {
    timeZone: GENERAL.timezone,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  });
  const [hour = '', minute = ''] = clock.format(at).split(':');
  return { hour, minute, at };
}
