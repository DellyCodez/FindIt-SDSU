# Design notes

These are our notes on how the site looks and why.

## The basic idea

Two kinds of people use FindIt. Students show up because they lost something (or found something) and want to deal with it fast. Staff show up with a pile of claims and items on a shelf. So every page tries to put the one thing you probably want to do next at the top, and hides the rest until you need it.

- **Colors and fonts:** off-white background, near-black text, and SDSU scarlet (`#a6192e`) for buttons. Headings use Newsreader and everything else uses DM Sans. The logo is a scarlet luggage tag with a check mark cut out of it.
- **Photos:** the demo items use made-up photos we generated. Item pages keep the original shape of whatever photo someone uploads.
- **Browse:** a search box, a building picker, and a row of categories that scrolls sideways on phones. Cards say whether an item is actually at a desk or the finder only says they dropped it off.
- **Reporting:** the report form goes item, place, photos, then a review step. The place step has full building names, an optional general area (never the exact spot, which stays private) and a campus map in a dialog: the official interactive map when it loads, or a draggable, zoomable image that works offline and with the keyboard. After a lost report, a dialog shows found reports that share real details, three at a time. It still works as one long form without JavaScript, and the server checks everything again anyway.
- **Claims:** the claim form only asks the owner questions up front. Extra proof (serial number, receipt, older photo) is optional and folded away so it doesn't scare anyone off.
- **Staff pages:** a dark sidebar on the left. Each claim page starts with one box that asks "Is this item theirs?" with three buttons: Approve, Ask a question, Reject. Anything less common is under "More options". We did this so staff who aren't techy can use it without training.
- **Status colors:** amber means waiting on something, green means it got returned. We always show the word too, not just the color.
- **Campus directory:** points people to the Student Union for normal stuff, University Police for wallets and the Card Office for Red IDs.

## Colors, dark mode and motion

- All colors are in `app/static/tokens.css`. The other stylesheets only use `var(--something)`, except the scarlet logo in the footer.
- Every color has a light and dark version. Dark mode follows your device unless you click the moon/sun button, which saves your choice in `localStorage`. `theme-init.js` applies it before the page draws so it doesn't flash.
- In dark mode the scarlet gets lighter (`#ee6b7c`) so text on it is still readable (4.5:1 contrast).
- Animations are short (140 to 450 ms) and all of them turn off if your device has reduced motion turned on.
- Our Content Security Policy is `default-src 'self'`, so there are no inline scripts and nothing loads from a CDN.

## Sites we looked at

We looked at a bunch of real lost-and-found products and other sites before designing ours:

- [Apple](https://www.apple.com/) for showing objects big and having one clear first button, and [Airbnb](https://www.airbnb.com/) for browsing by category with photos first.
- [Linear](https://linear.app/) and [shadcn blocks](https://ui.shadcn.com/blocks) for the staff sidebar and tables.
- [Boomerang](https://thanksboomerang.com/boomerang/) for comparing claims side by side, owner questions, QR labels and keeping pickup as its own step.
- [Laika Campus](https://laikacampus.com/) for splitting the student side from staff intake, and for hiding details that only the owner would know.
- [iLost](https://ilost.co/), [FoundIt](https://founditproject.com/browse), [NotLost](https://notlost.com/) and [FindBack](https://findback-official.vercel.app/) for search-first home pages, campus filters, photo intake and a simple claim history.
- The [Texas State lost and found](https://www.police.txst.edu/programs-and-services/lost-and-found.html), which links to official campus procedures. We did the same with [SDSU Police](https://police.sdsu.edu/divisions-operations/property-evidence-unit), the [Library](https://libinfo.sdsu.edu/faq/354069), the [Card Office](https://sdsucard.sdsu.edu/lost), [Key Issue](https://police.sdsu.edu/divisions-operations/access-control-key-issue) and [Viejas Arena](https://as.sdsu.edu/viejas_arena/guide?sub=1).

We only used these for ideas. None of their screenshots or assets are in the app.
