# Our 8-minute presentation and demo

| Speaker | Slides | Time |
| --- | --- | --- |
| Alexander Hills | 1–4, introduction through the product | 2:40 |
| Andy Thai | 5–8, architecture, relational design, integrity, and performance | 2:40 |
| Samuel Shadi | 9–12, demonstration, verification, contributions, and close | 2:40 |
| All three | Questions | 2:00 |

## Before the demo

Make a fresh demo database. It is all fake data, and the command prints the demo password:

```sh
python -m tools.demo_overhaul --database instance/final-demo.sqlite3
```

To reset it after a practice run, add `--replace`. That only works on a file the demo tool made (every address in it ends in `@example.test`), so it can never wipe the real database. Then run the site against it (the README has the commands), sign out, and practice locally even if the live site is working.

## Live demo (about 2 minutes)

1. **Browse, signed out.** Search "AirPods". Two identical found pairs sit side by side as separate reports. Open one: the private clues and contact details are not on the public page.
2. **Student.** Sign in as `student@example.test`. On the found AirPods, **Possible matches** shows the lost reports that share real details, with plain reasons ("Same building", "Matching model"), and says a match is a clue, not proof. Click **Claim this item** to show the blind questions, then open **My claims** and **Black wireless earbuds**, where staff asked a question.
3. **Staff.** Sign out and use **Staff sign in** in the footer with `staff@example.test`.
4. Under **Claims > Needs a decision**, open the **Black Sierra bottle**. Two people claimed the same plain bottle: one matches 0 of 2 answers, the other 2 of 2. The site points it out; staff still decide.
5. Open the **White AirPods Pro** claim: the answers, the photo comparison (click 2x and move over a photo) and the Find My check at the desk.
6. Under **Ready for pickup**, open the **Burgundy cap**, pick how they proved it, tick the box and click **Confirm handover**. That writes the recovery row and returns the item in one transaction.
7. **Inside the database** (footer). Show the live ER diagram, then **Rules the database enforces itself**: a second approval refused by `one_reserved_claim`, a disputed item that cannot be released, and the handover that rolls back halfway. Finish on the index comparison.

Step 6 really closes that claim. The **Silver MacBook Air** is a second pickup you can use for another run. Step 7 never changes anything: every demonstration runs on an in-memory copy.

If the browser or Wi-Fi breaks, use the screenshots in the slides and the technical PDF and say which steps you're showing from pictures.
