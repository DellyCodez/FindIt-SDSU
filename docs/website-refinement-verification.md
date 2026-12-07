# Phase 1 final website check

This is what we tested before turning in Phase 1 (October 19, 2026, on the `work/unified-site` branch). It's about the version running locally. We didn't change the PythonAnywhere site during this check.

## What changed in that round

- The About page explains what FindIt does (reporting, search, matching, claims) and who on the team did what.
- Fonts, form spacing, long headings and the search box focus style got cleaned up.
- The campus photo on the home page stopped overflowing on phones and tablets.
- We fixed the spelling of Samuel Shadi's name in About, the Blog, the README and the technical report.
- No changes to the database schema, matching, login or dependencies.

## Automated tests

```bash
.venv/bin/python -m pytest -q
```

**24 passed** at the time of this pass (the suite now covers both `tests/` and `app/test_*.py` and is larger). These cover reports, claims, form validation, CSRF, the private admin page, uploads, matching, moderation, schema constraints, foreign keys, two people claiming the same item, data surviving a restart, and the PDF link on the Resources page.

## Checking it in a browser

We used Playwright with Chromium on a throwaway database full of fake data:

- Nine public pages (Home, About, Browse, Report, item details, claim form, Blog, How It Works, Resources) at **1440, 768 and 375 pixels** wide. All **27** loaded with no broken images, sideways scrolling or JavaScript errors.
- The phone menu, the skip link, the mobile filters and all **18** internal links worked.
- We posted a bad report (it got rejected), then a fake lost notebook and a matching found notebook with real photos. Search found them and the match showed up.
- We sent a fake claim, approved it as admin, and the item showed as Returned. The private contact info and claim details never appeared on public pages.
- After restarting Flask, all **8 reports, 1 claim, the users and 2 photos** were still there. SQLite's `integrity_check` said `ok` and `foreign_key_check` found nothing.

The screenshots and test database stayed on our machine and aren't in Git.

## Technical report fix

The Phase 1 PDF (`/static/docs/phase1-technical-report.pdf`) had Samuel's name misspelled on pages 1 and 9. We didn't have the original editable file, so we fixed just those two spots in the PDF and checked that the other eight pages, the links and the images didn't change. The editable report should get the same fix before it's exported again.

## Limits

We only tested in Chromium, not real phones or Safari, and this wasn't a security audit. To update the live site, follow the [PythonAnywhere guide](pythonanywhere.md#reload-and-verify) and click Reload in the Web tab.
