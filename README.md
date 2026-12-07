# FindIt SDSU — initial database planning

This branch contains our early database design for the CS 514 FindIt SDSU project.

**Current database schema and running application:** [`work/unified-site`](https://github.com/DellyCodez/FindIt-SDSU/tree/work/unified-site) · [Live prototype](https://finditsdsu.pythonanywhere.com/) · [Independent QA](https://github.com/DellyCodez/FindIt-SDSU/tree/test/database-tests)

## Project overview

FindIt lets students report lost and found items, search by category or location, find possible matches and submit ownership claims.

The original model separated `users`, `items`, `categories`, `locations`, and `claims`. The implemented schema later expanded to seven tables, including `item_photos` and `submission_attempts`. For the implemented fields, relationships and constraints, see [the current database documentation](https://github.com/DellyCodez/FindIt-SDSU/blob/work/unified-site/docs/database.md) rather than this early snapshot.

## Team contributions

- **Alexander Hills:** Flask application and SQLite integration.
- **Andy Thai:** Database modeling, ER diagram and independent SQL verification.
- **Samuel Shadi:** Documentation and presentation.

We kept this branch to show our original database design. It is **not** the current runnable application.

*Independent CS 514 student project; not an official SDSU service.*
