# E2E coverage, part c: use cases (`tests/usecases/`)

`COVERAGE.md` maps every route and feature to a test. This part maps every HAND-OVER: a chain in which
one person gives something to another - an expense, a setting, a mailed link, a backup - and the next
person uses it. The app has no login; the people it knows are its members (a buyer, a debtor), whoever
runs it (the operator, in Settings), the site admin who gets the admin mails, and the mail it sends them.

**Why it exists.** The feature specs set a chain up with form POSTs (`app.post`) and read its outcome
from the page HTML (`app.balance`) or the API. Read from all specs on 2026-11-22: of 12 hand-overs, 4
were followed to the next person, 7 partly, 1 not; the mail a member gets after an expense, a
deactivation or an email change was never read, and no scheduled run ever fired.

**The rules** (the last one pinned by `tests/test_test_hygiene.py`):

- Every person uses the app in a browser of their own (`person()`), with their own client address
  (the per-client rate limits); the test's `page` is the operator.
- What is handed over is the SAME thing that is used: the mail sent to that address, opened in the
  person's browser (`openMail`, Mailpit's view of its HTML) and its link clicked; the file the operator's
  browser downloaded.
- The outcome is read on the affected person's screen, and on the giver's where they are told.
- A use-case spec posts nothing and imports only `./lib`. Background facts a use case is not about (a
  member who already exists, a deposit made earlier, a site admin picked earlier) come from `given` in
  `tests/usecases/lib.ts`, the one file that posts. Every use case starts from the baseline (`GENERAL`,
  Mailpit as the mail server, no schedule, default templates) and puts it back.

**Found (2026-11-28):** no product bug; all seven chains held. Each was seen to fail where
the product breaks, on a mutation copy: inactive members mailed (U2 and the summary, U4), an
unsubscribe link that outlives an email change (U3), the weekly job sending in the wrong language (U7).

- **Run:** `scripts/e2e.sh tests/usecases --no-deps` (alone), or as the last project (`usecases`, one
  at a time) of the whole suite.
- **Items:** 12 hand-overs - 7 followed here (U1-U7), 1 by phase 2, 4 by the feature specs (below).

## Members - `members.spec.ts`

| #   | Hand-over                                                    | Followed to                                                                                                                                                                                                                 | Test                                                                                                                       | Before  | Found   |
| --- | ------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- | ------- | ------- |
| U1  | A buyer records an expense in the add form                   | the debtor finds their row on the dashboard, opens their page: balance, entry, item; their weekly email: balance and the line "→ buyer"; the buyer deletes it from their page: the debtor's page and next email are settled | `U1 an expense the buyer records reaches the debtor on their page and in their weekly email, and leaves both when deleted` | partial | nothing |
| U2  | The operator deactivates a member on the Users tab (confirm) | Send Now: no email at their address; reactivated: the next one arrives                                                                                                                                                      | `U2 a member the operator deactivates gets no weekly email, and gets it again once reactivated`                            | partial | nothing |
| U3  | The operator changes a member's address in the edit dialog   | the unsubscribe link in the mail at the OLD address says it is no longer valid; the mail at the new address carries one that asks for the new address and works; the operator sees the opt-out in the dialog                | `U3 after the operator changes an address, the old mail's unsubscribe link is dead and the new mail's works`               | partial | nothing |

## Settings - `settings.spec.ts`

| #   | Hand-over                                                                           | Followed to                                                                                                                       | Test                                                                                                                          | Before  | Found   |
| --- | ----------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- | ------- | ------- |
| U4  | The operator picks a site admin (General) and switches the admin summary on (Email) | the admin's summary lists an active member, not an inactive one, not the admin; switched off, the next run sends weekly mail only | `U4 the site admin the operator picks gets the admin summary of every active member but themselves, until it is switched off` | partial | nothing |
| U5  | The operator writes the weekly email's subject, greeting and footer (Templates)     | the member's mail has that subject and text with the placeholders filled; after Reset to Defaults (confirm), the default one      | `U5 the weekly email text the operator writes is the email a member gets, until it is reset to the default`                   | partial | nothing |

## Operations - `operations.spec.ts`

| #   | Hand-over                                                                                                                                     | Followed to                                                                                                                                                                                                                                | Test                                                                                                                                                       | Before  | Found   |
| --- | --------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------- | ------- | ------- |
| U6  | The operator takes a backup and downloads it; a member pays in more later                                                                     | the operator uploads THAT file and restores it: the member's page is back at the old balance, the later deposit gone; the safety backup the toast names restores the later state                                                           | `U6 a backup the operator downloads and uploads again brings back what was, and the safety backup undoes that`                                             | partial | nothing |
| U7  | The operator schedules the weekly email, auto-collect and the backup with its status mail for the next 5-minute mark, then switches to German | on the clock: the member's weekly email, in German; the site admin's backup status mail, in German, naming the file the operator then sees in the backup list; the item two expenses had in common is offered in another person's add form | `U7 the schedules the operator sets fire on the clock: the weekly email in the language set, auto-collect, and the backup with its mail to the site admin` | none    | nothing |

U7 waits for the scheduled run itself: the selects go in 5-minute steps, so the run is 1.5 to 6.5
minutes away and the test may take that long (`test.setTimeout`).

## Followed elsewhere

| Hand-over                                                                                                                  | Test                                                                                                                                              |
| -------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| Auto-collect: what members entered → the suggestion in the next person's add form                                          | `global/autocollect.spec.ts › twice: Run Now a second time adds nothing more, and never an empty suggestion` (phase 2 reads the add form's lists) |
| Send Now → the weekly mail at that address                                                                                 | `global/email.spec.ts › Send Now: every opted-in user gets their balance, the admin a summary`, and U1-U5                                         |
| The unsubscribe link in the mail → the page → no next mail                                                                 | `global/email.spec.ts › unsubscribe: the link asks first, its button and the one-click POST stop the weekly email`                                |
| A receipt the buyer uploads → opened from the debtor's page                                                                | `add-transaction.spec.ts › expense › receipt: a PDF is stored and linked, other file types are refused`                                           |
| Operator settings → what everyone sees (language, timezone, separators, theme, site admin hidden, dashboard, autocomplete) | `global/general.spec.ts`, `global/templates.spec.ts`, `global/autocollect.spec.ts`                                                                |
