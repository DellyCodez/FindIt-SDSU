# Team contributions

| Team member | Documented role | Repository evidence |
| --- | --- | --- |
| Alexander Hills | Application, SQLite integration, site integration, UX, deployment | [Site unification](https://github.com/DellyCodez/FindIt-SDSU/commit/09d31e2), [public site and moderation](https://github.com/DellyCodez/FindIt-SDSU/commit/18096ae), [Phase 1 contribution evidence](alexander-contributions.md) |
| Andy Thai | Database design, ER modeling, SQL verification, independent database testing | [Independent tests and CI](https://github.com/DellyCodez/FindIt-SDSU/commit/9e70758), [one-file schema and demo rebuild](https://github.com/DellyCodez/FindIt-SDSU/commit/5114685), [building names, map, match suggestions, browser tests and schema hardening](https://github.com/DellyCodez/FindIt-SDSU/commit/dfb6bc0), [recovery and format rules](https://github.com/DellyCodez/FindIt-SDSU/commit/786124e). His database tests live on in `tests/test_database.py`. |
| Samuel Shadi | Technical documentation and presentation preparation | [Setup and demonstration notes](https://github.com/DellyCodez/FindIt-SDSU/commit/6fc352e), [verified setup and evidence documentation](https://github.com/DellyCodez/FindIt-SDSU/commit/4bbafe1). Presentation preparation is a documented role. |

These roles and commit links show the team's recorded work. They do not assign every line of code to a particular person.

## Final integration

The final version combines `phase-2-polish` and `test/database-tests`. Andy's original commits remain in Git history.

- Kept Andy's database tests, browser tests, campus building names and aliases, indoor area, map, match suggestions, filter improvements, password visibility toggle and schema checks. Migration 013 adds the relevant database rules and indexes.
- Kept the existing migration history and backup process instead of deleting old databases. We also kept private staff setup, the 12–128 character password rule, required public descriptions and the separate legacy `users` table.
- Combined the matching rules and filtered out unrelated suggestions. Added upgrade and concurrency tests, a database tour, benchmark comparisons and the updated ER diagram.

## AI assistance

We used AI tools to develop and refine our ideas and help with code, design, testing and documentation. Alexander directed the application and integration work, and we selected and reviewed the changes. Our individual contributions are listed above.

Each member should confirm their own contributions and review before submission. UI references are credited in the design notes and project history.
