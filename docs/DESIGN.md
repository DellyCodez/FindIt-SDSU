# FindIt SDSU product interface

FindIt is a campus search board with two private workspaces. Students arrive with an item and approximate location in mind. Staff arrive with a queue, a custody record, or a person ready to collect an item. Start each surface with its next action and keep supporting campus guidance close to that action.

- The campus board pairs a neutral off-white surface and near-black ink with SDSU scarlet (`#a6192e`) actions. A return arrow inside an open location pin is the FindIt mark. Newsreader leads editorial headings and DM Sans carries navigation and forms. The homepage uses an illustrative still life. Demo reports use original, generated WebP photos with soft light and quiet surfaces. Item galleries preserve the frame of the original upload.
- Browse combines a compact search and building selector with a category rail that scrolls horizontally on phones. Result cards distinguish a confirmed FindIt receipt from a finder-reported drop-off. Comparison separates the photo pair, evidence and reported attributes. On phones the evidence follows the photos before the table.
- The student workspace starts with recent active reports and shows photo previews, actual matches and the claim that needs attention. Staff use a charcoal operations sidebar, a searchable claim queue, current custody previews and date-filtered analytics. Staff tables stack on narrow screens so the action stays available with its record.
- The reporting flow guides people through item, location, photos and review. Without JavaScript the sections remain available in one form. The review summary shows public fields and the new photo count. Server-side validation still governs all submissions.
- Amber identifies requests and reservations. Green identifies completed recovery. Text conveys each status in addition to color.
- Guest reporting and claim entry go through sign-in. Published office listings stay independent of FindIt’s confirmed inventory. Original course materials stay in the footer archive.
- The campus directory starts with the Student Union for everyday property, University Police for sensitive items and the Card Office for Red IDs. Love Library is a separate building-specific route. Report forms retain existing campus locations and supported custody offices.

## Tokens and themes

- `app/static/tokens.css` is the only place colours are defined. Every other stylesheet uses `var(--token)`. The one exception is the scarlet brand mark in the footer.
- Each token has light and dark values. Dark mode follows `prefers-color-scheme` unless the header toggle sets `data-theme` on `<html>`. The choice is saved in `localStorage` and restored by `theme-init.js` before first paint.
- The footer, staff rail and code samples sit on `--dark-surface` in both themes. In dark mode scarlet lightens to `#ee6b7c` so text stays above 4.5:1 contrast.
- Motion lasts 140 to 450 ms on a single ease-out curve (`--ease-out`). Every entrance and hover effect turns off under `prefers-reduced-motion`.
- The Content Security Policy is `default-src 'self'`, so pages ship no inline scripts and no CDN assets. The ER diagram on `/database` is SVG rendered on the server for the same reason.

## Research decisions

[Apple](https://www.apple.com/) informed the homepage's emphasis on recognizable objects and a clear first action. [Airbnb](https://www.airbnb.com/) informed category-led discovery and image-first results. [Linear](https://linear.app/) and [shadcn blocks](https://ui.shadcn.com/blocks) informed the staff rail, table density and spacing between operational sections.

[Boomerang](https://thanksboomerang.com/boomerang/) informed side-by-side review, evidence questions, custody locations, QR labels, and the separate pickup action. Its public product page was accessible. Direct screenshot files returned HTTP 403 when fetched separately.

[Laika Campus](https://laikacampus.com/) illustrated separate student browse and staff intake. Its public screenshots showed how showing less sensitive detail can preserve ownership evidence. The product uses private finder notes and keeps document guidance near uploads.

[iLost](https://ilost.co/) and [FoundIt](https://founditproject.com/browse) supported a search-first homepage and campus-specific filters. [NotLost](https://notlost.com/) informed physical inventory and photo intake. [FindBack](https://findback-official.vercel.app/) screenshots reinforced straightforward mobile sign-in and a readable claim history.

The [Texas State example](https://www.police.txst.edu/programs-and-services/lost-and-found.html) shows a public portal alongside official key and property procedures. FindIt links to published [SDSU Police](https://police.sdsu.edu/divisions-operations/property-evidence-unit), [Library](https://libinfo.sdsu.edu/faq/354069), [Card Office](https://sdsucard.sdsu.edu/lost), [Key Issue](https://police.sdsu.edu/divisions-operations/access-control-key-issue), and [Viejas Arena](https://as.sdsu.edu/viejas_arena/guide?sub=1) guidance. Competitor screenshots are research references and are not shipped as application assets.
