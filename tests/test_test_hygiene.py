"""A test step a person would not take is a product finding, never a test fix.

Elsewhere in the fleet, tests were bent around product bugs and stayed green:
a retry loop pressing a key until a list opened, a blur plus a 300 ms wait
between two picks, a synthetic focus event before every keystroke. So this
scans EVERY Playwright file (suite, docs tour, configs) and EVERY pytest file
- a glob, not a list - for the shapes those took. A use that stays is in an
allowlist with its count and its reason; a use that goes must leave the list.

The use cases (`e2e/tests/usecases/`) carry a rule of their own. They exist
because the other specs set a chain up with form POSTs (`app.post`) and read
its outcome from the page HTML (`app.balance`) or the API, so what one person
did was rarely what the next one saw: the mail a member gets after an expense,
a deactivation or an email change was never read (2026-11-22). A use-case spec
reaches the app only through somebody's browser and the mail at their address;
the background facts it is not about come from `given` in its `lib.ts`, the one
file that posts.
"""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
E2E_FILES = sorted(p for p in (ROOT / 'e2e').rglob('*.ts') if 'node_modules' not in p.parts)
UNIT_FILES = sorted((ROOT / 'tests').rglob('*.py'))

_ACTION = re.compile(
    r'\.(?:click|dblclick|press|fill|type|check|uncheck|selectOption|setInputFiles|hover|tap|focus|blur'
    r'|goto|reload|goBack|pressSequentially)\(|\bgoto\(|\bkeyboard\.|\bmouse\.'
)
# A page script that changes the page instead of reading it.
_SETS_STATE = re.compile(
    r'(?<![=!<>])=(?![=>])|\.(?:click|remove|focus|blur|submit|dispatchEvent|scrollTo|scrollBy|scrollIntoView)\('
)

E2E_RULES: dict[str, re.Pattern[str]] = {
    'wait': re.compile(r'\bwaitForTimeout\(|(?<!test\.)\bsetTimeout\('),
    'raf-wait': re.compile(r'^.*\brequestAnimationFrame\(', re.M),
    'force': re.compile(r'\bforce:\s*true'),
    'dispatch': re.compile(r'\.dispatchEvent\('),
    'synthetic-event': re.compile(r'\bnew (?:Focus|Mouse|Pointer|Keyboard|Input)Event\('),
    'focus-blur': re.compile(r'\.(?:focus|blur)\(\)'),
    # Nobody presses Save and leaves in the same instant - and leaving cancels
    # the request the click started. Wait for what the person sees in between.
    'click-then-leave': re.compile(r'\.(?:dbl)?click\([^)]*\)\n\s*await [\w.]+\.(?:reload|goto|close|goBack)\('),
    # A click on a heading only moves the focus away (a blur by other means).
    'click-heading': re.compile(r"""(?:locator\(\s*['"]h[1-6]\b|getByRole\(\s*['"]heading['"])[^\n]*\.click\("""),
}
USECASE_SPECS = sorted((ROOT / 'e2e' / 'tests' / 'usecases').glob('*.spec.ts'))
USECASE_RULES: dict[str, re.Pattern[str]] = {
    # The suite's helpers that post forms, read page HTML or the mailbox past the
    # browser, or run in the containers (fixtures.ts, global/*.spec.ts, docs/seed.ts).
    'api-call': re.compile(
        r'(?<![.\w])(?:fetch|toast|mails|seedDemo|execFileSync|execSync|spawnSync)\(|(?<![.\w])app\.\w|\bnew App\('
    ),
    # page.request / playwright.request, or the `request` fixture itself.
    'request-context': re.compile(r'\.request\b|\{[^{}]*\brequest\b[^{}]*\}\s*\)\s*=>'),
    # A browser whose state was not made by the person's own steps.
    'stored-session': re.compile(r'\baddCookies\(|\bstorageState\b'),
    'other-import': re.compile(r'\bimport\(|\brequire\('),
}
# A use case is written against its own helpers and nothing else.
USECASE_IMPORTS = {'./lib', '@playwright/test'}
_IMPORT_FROM = re.compile(r'^import\b[^;]*?\bfrom\s+[\'"]([^\'"]+)[\'"]', re.M)
UNIT_RULES: dict[str, re.Pattern[str]] = {
    'sleep': re.compile(r'\b(?:time\.)?sleep\('),
}


def _balanced(src: str, start: int) -> str:
    """The text from `start` (an opening bracket) to its matching closing bracket."""
    pairs = {'(': ')', '{': '}', '[': ']'}
    stack: list[str] = []
    for i in range(start, len(src)):
        c = src[i]
        if c in pairs:
            stack.append(pairs[c])
        elif stack and c == stack[-1]:
            stack.pop()
            if not stack:
                return src[start : i + 1]
    return src[start:]


def _bodies(src: str, opener: re.Pattern[str]) -> list[str]:
    """For each match of `opener` (ending at an opening bracket), the bracketed text."""
    return [_balanced(src, m.end() - 1) for m in opener.finditer(src)]


_TO_PASS = re.compile(r'expect\(\s*(?=async\s*\(\)\s*=>\s*\{(?:.(?!\}\s*\)\s*\.toPass))*.\}\s*\)\s*\.toPass)', re.S)
_POLL = re.compile(r'expect\.poll\(')
_LOOP = re.compile(r'\bfor\s*\([^;()]*;\s*;[^)]*\)\s*\{|\bdo\s*\{')
_WHILE = re.compile(r'\bwhile\s*\(')
_PAGE_SCRIPT = re.compile(r'\.(?:evaluate|evaluateAll|evaluateHandle|addInitScript)\(')


def _while_bodies(src: str) -> list[str]:
    bodies = []
    for m in _WHILE.finditer(src):
        end = m.end() - 1 + len(_balanced(src, m.end() - 1))
        rest = src[end:].lstrip()
        if rest.startswith('{'):
            bodies.append(_balanced(src, len(src) - len(rest)))
    return bodies


def _e2e_findings(src: str) -> dict[str, int]:
    found = {name: len(rule.findall(src)) for name, rule in E2E_RULES.items()}
    retried = _bodies(src, _LOOP) + _while_bodies(src) + _bodies(src, _POLL)
    retried += [_balanced(src, src.index('{', m.end())) for m in _TO_PASS.finditer(src)]
    found['retry-action'] = sum(bool(_ACTION.search(body)) for body in retried)
    found['script-sets-state'] = sum(bool(_SETS_STATE.search(body)) for body in _bodies(src, _PAGE_SCRIPT))
    return {k: v for k, v in found.items() if v}


def _usecase_findings(src: str) -> dict[str, int]:
    found = {name: len(rule.findall(src)) for name, rule in USECASE_RULES.items()}
    return {k: v for k, v in found.items() if v}


def _unit_findings(src: str) -> dict[str, int]:
    found = {name: len(rule.findall(src)) for name, rule in UNIT_RULES.items()}
    return {k: v for k, v in found.items() if v}


# (file, rule) -> (count, why it is not a workaround).
E2E_ALLOWED: dict[tuple[str, str], tuple[int, str]] = {
    ('e2e/tests/analytics.spec.ts', 'dispatch'): (
        2,
        'beforeprint/afterprint: headless Chromium opens no print dialog, so the print events are fired by hand',
    ),
    ('e2e/tests/analytics.spec.ts', 'script-sets-state'): (
        3,
        'window.print is stubbed to count the call, and the two print events above',
    ),
    ('e2e/tests/errors.spec.ts', 'script-sets-state'): (
        1,
        'removes the csrf_token inputs: stands in for a form left open past the token lifetime',
    ),
    ('e2e/tests/fixtures.ts', 'retry-action'): (
        1,
        'page.goto again after net::ERR_NETWORK_CHANGED (a Docker network came or went on the host), '
        'at most 3 times; a 5xx of the dropped load still fails the test',
    ),
    ('e2e/docs/tour.spec.ts', 'script-sets-state'): (
        3,
        'screenshots only: no layout before the icon font, Chart.js without animation, scroll to the top',
    ),
    ('e2e/docs/tour.spec.ts', 'raf-wait'): (
        2,
        'screenshots only: two frames for the relayout after the icon font and the chart resize',
    ),
    ('e2e/docs/tour.spec.ts', 'click-heading'): (
        1,
        'screenshot only: moves the focus ring off the date field; the total follows input events',
    ),
}
UNIT_ALLOWED: dict[tuple[str, str], tuple[int, str]] = {}


def _scan(files, findings) -> dict[tuple[str, str], int]:
    out: dict[tuple[str, str], int] = {}
    for p in files:
        for rule, n in findings(p.read_text()).items():
            out[(str(p.relative_to(ROOT)), rule)] = n
    return out


def test_no_playwright_step_a_person_would_not_take():
    assert len(E2E_FILES) >= 18, f'scanned only {len(E2E_FILES)} files - is the glob still right?'
    assert _scan(E2E_FILES, _e2e_findings) == {k: n for k, (n, _why) in E2E_ALLOWED.items()}


def test_no_pytest_file_sleeps():
    assert len(UNIT_FILES) >= 15, f'scanned only {len(UNIT_FILES)} files - is the glob still right?'
    found = _scan([p for p in UNIT_FILES if p.name != pathlib.Path(__file__).name], _unit_findings)
    assert found == {k: n for k, (n, _why) in UNIT_ALLOWED.items()}


def test_a_use_case_reaches_the_app_only_through_a_browser():
    assert len(USECASE_SPECS) >= 3, f'found only {len(USECASE_SPECS)} use-case specs - is the glob still right?'
    assert _scan(USECASE_SPECS, _usecase_findings) == {}
    for p in USECASE_SPECS:
        imported = set(_IMPORT_FROM.findall(p.read_text()))
        assert imported and imported <= USECASE_IMPORTS, (p.name, imported)


def test_every_allowlisted_use_has_a_reason():
    for allowed in (E2E_ALLOWED, UNIT_ALLOWED):
        for key, (n, why) in allowed.items():
            assert n > 0 and len(why) > 20, key


def test_the_scan_catches_what_it_is_for():
    # This repo's own, as they were (2026-11-22).
    assert _e2e_findings("await page.getByRole('button', { name: 'Apply' }).click({ force: true })") == {'force': 1}
    assert _e2e_findings("await page.evaluate(() => window.dispatchEvent(new Event('beforeprint')))") == {
        'dispatch': 1,
        'script-sets-state': 1,
    }
    removed = "await page.locator('input').evaluateAll((els) => els.forEach((e) => e.remove()))"
    assert _e2e_findings(removed) == {'script-sets-state': 1}
    goto_again = """
      for (let attempt = 1; ; attempt++) {
        const res = await goto(url, options)
        if (!changed || attempt === 3) return res
      }
"""
    assert _e2e_findings(goto_again) == {'retry-action': 1}
    left_at_once = (
        "  await commonTab(page).getByRole('button', { name: 'Save' }).click()\n  await page.goto('/transaction/add')\n"
    )
    assert _e2e_findings(left_at_once) == {'click-then-leave': 1}
    assert _e2e_findings("  await page.locator('h1, .card-header').first().click()\n") == {'click-heading': 1}
    assert _e2e_findings('await page.evaluate(() => new Promise((r) => requestAnimationFrame(r)))') == {'raf-wait': 1}
    # The shapes that hid bugs elsewhere.
    arrow_down = """
  await expect(async () => {
    if (!(await opt.isVisible())) await box.press('ArrowDown')
    await expect(opt).toBeVisible({ timeout: 1_000 })
  }).toPass()
"""
    assert _e2e_findings(arrow_down) == {'retry-action': 1}
    assert _e2e_findings('await picker.blur()\nawait page.waitForTimeout(300)\n') == {'focus-blur': 1, 'wait': 1}
    assert _e2e_findings("await expect.poll(async () => { await page.reload(); return rows.count() }).toBe(2)") == {
        'retry-action': 1
    }
    assert _e2e_findings("while (!(await done.isVisible())) await page.getByText('More').click()\n") == {}
    assert _e2e_findings("while (!(await done.isVisible())) {\n  await page.getByText('More').click()\n}\n") == {
        'retry-action': 1
    }
    assert _e2e_findings("await page.addInitScript(() => { window.print = () => {} })") == {'script-sets-state': 1}
    assert _e2e_findings("await input.dispatchEvent(new FocusEvent('focus'))") == {'dispatch': 1, 'synthetic-event': 1}
    assert _e2e_findings("await page.waitForTimeout(300)\ntest.setTimeout(180_000)") == {'wait': 1}
    assert _unit_findings('time.sleep(0.5)') == {'sleep': 1}

    # What the use cases replaced, verbatim: the setting posted, the outcome
    # read from the page HTML or the API, the mailbox and the one-click POST
    # read past the browser, the downloaded file fetched by the test.
    posted = "await app.post('/settings/general', { ...GENERAL, site_admin_id: String(admin.id) })"
    assert _usecase_findings(posted) == {'api-call': 1}
    assert _usecase_findings("expect(await app.balance(u)).toBe('€15.00')") == {'api-call': 1}
    one_click = "const res = await app.api.post(await link(b.email), { form: { 'List-Unsubscribe': 'One-Click' } })"
    assert _usecase_findings(one_click) == {'api-call': 1}
    assert _usecase_findings('const [mail] = await mails(request, a.email)') == {'api-call': 1}
    fetched = 'const archive = await (await page.request.get(`/backups/download/${file}`)).body()'
    assert _usecase_findings(fetched) == {'request-context': 1}
    from_api = "const items = (await (await page.request.get('/api/common-items')).json()).map((i) => i.name)"
    assert _usecase_findings(from_api) == {'request-context': 1}
    fixture = "test('Send Now: every opted-in user gets their balance', async ({ page, app, request }) => {"
    assert _usecase_findings(fixture) == {'request-context': 1}
    before_all = "await new App(api).post('/settings/email', SMTP)"
    assert _usecase_findings(before_all) == {'api-call': 1}
    assert _usecase_findings("execFileSync('docker', ['exec', web, 'sh', '-c', 'ls'])") == {'api-call': 1}
    stored = "await context.addCookies(cookies)\ntest.use({ storageState: 'state.json' })"
    assert _usecase_findings(stored) == {'stored-session': 2}
    assert _usecase_findings("const { App } = await import('../fixtures')") == {'other-import': 1}
    # ... and what a use case is made of.
    browser_only = """
  const [buyer, debtor] = [await given.member(), await given.member()]
  const theirs = await person()
  await sendNow(page)
  await openMail(theirs, debtor.email, /Weekly Balance Update/)
  expect(await inbox(debtor.email)).toHaveLength(2)
  await theirs.getByRole('link', { name: 'Unsubscribe from these emails' }).click()
"""
    assert _usecase_findings(browser_only) == {}
    two_imports = "import type { Page } from '@playwright/test'\n\nimport {\n  expect,\n  test,\n} from './lib'\n"
    assert _IMPORT_FROM.findall(two_imports) == ['@playwright/test', './lib']

    # What is not a workaround.
    waited = (
        "  await page.getByRole('button', { name: 'Save' }).click()\n"
        "  await expectToast(page, 'Saved.')\n  await page.goto('/transaction/add')\n"
    )
    assert _e2e_findings(waited) == {}
    polling = "await expect.poll(() => page.evaluate(() => caches.has('bot-v3'))).toBe(true)"
    assert _e2e_findings(polling) == {}
    assert _e2e_findings("for (const u of users) await page.getByLabel(u.name).check()") == {}
    assert _e2e_findings('expect(await page.evaluate(() => (window as W).printed)).toBe(1)') == {}
