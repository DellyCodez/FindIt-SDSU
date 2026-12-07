# Alexander Hills: Phase 1 contributions

**Project:** FindIt SDSU (CS 514)
**My role:** building the app, connecting it to the database, putting the website together, deploying it, and testing the final version
**Branches I worked on:** `work/app` (first version of the app) and `work/unified-site` (the combined site we deployed)
**Live demo:** https://finditsdsu.pythonanywhere.com/
**Source:** https://github.com/DellyCodez/FindIt-SDSU/tree/work/unified-site

## What I worked on

I led building and putting together the working FindIt app. That included:

- The Flask/Jinja site: home page, Browse, How It Works, About, Blog and Resources, all connected to the actual lost-and-found app.
- Posting lost and found items with item type, brand, model, color, location, date, a description, and optional photos.
- Listing items from SQLite, keyword search, filters for lost/found, category and location, and item detail pages.
- Possible-match suggestions between lost and found reports, with a short explanation of why they match.
- Private claims, with a password-protected admin page to review them, checks inside a transaction, and status updates when an item gets approved or returned.
- Schema migrations, photo upload handling, form validation, CSRF protection and rate limits on public forms.
- Putting the app on PythonAnywhere and checking that the public link opens in an incognito window.

## Where to find it

| Part | Files |
| --- | --- |
| Routes, public forms and the admin area | [`app/__init__.py`](../app/__init__.py) |
| Database access, search, photos, claims and moderation | [`app/storage.py`](../app/storage.py) |
| Matching | [`app/matching.py`](../app/matching.py), [database notes](database.md) |
| Schema, foreign keys, constraints and migrations | [`database/schema.sql`](../database/schema.sql), [`database/migrations/`](../database/migrations/) |
| Pages and styling | [`app/templates/`](../app/templates/), [`app/static/styles.css`](../app/static/styles.css) |
| Tests | [`app/test_web.py`](../app/test_web.py), [`app/test_photos.py`](../app/test_photos.py), [`app/test_matching.py`](../app/test_matching.py), [`app/test_stage2_stage3.py`](../app/test_stage2_stage3.py) |
| Benchmark on fake data | [database evaluation](database-evaluation.md) |
| Deployment steps | [PythonAnywhere guide](pythonanywhere.md) |
| Final Phase 1 commit | [`18096ae`](https://github.com/DellyCodez/FindIt-SDSU/commit/18096ae02e6f6d736874568dbf2fd1fae0f81af1) |

## Testing and limits

At the end of Phase 1, **23 automated tests passed**, and I went through the whole flow in a browser: posting a report, uploading a photo, searching, seeing a possible match, sending a claim and approving it as admin. The benchmark database had **4,812 fake reports** and **zero foreign-key violations**. That's about our test data, not real users or how accurate matching would be in real life.

I updated the PythonAnywhere site and checked it loads in an incognito window. That doesn't mean I retested every form on the live site, so we still need to do a full check on the live site before presenting.

## Who did what

- **Alexander Hills:** the app and database integration, the combined website, deployment and the product demo.
- **Andy Thai:** the database diagram, independent SQL checks, data integrity testing and QA.
- **Samuel Shadi:** the presentation, technical documentation, explanations on the Resources page and the final presentation materials.

Each of us is turning in our own ER diagram, test evidence and presentation pieces. This page only covers my part, and it doesn't replace the private teammate evaluations.

## AI assistance

I used AI coding assistants for parts of the code, trying out visual designs and writing tests. I decided what we needed, put the pieces together, checked the results, handled GitHub and did the deployment. I'm **not** saying I wrote every line by hand without AI.
