import fs from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { Presentation, PresentationFile } from "@oai/artifact-tool";

const workspace = process.cwd();
const build = path.join(workspace, "build");
const skill = process.env.FINDIT_PRESENTATION_SKILL;
if (!skill) throw new Error("Set FINDIT_PRESENTATION_SKILL to the presentations skill directory.");
const { finalizePresentation, makeSpeakerNotesParagraphs } = await import(pathToFileURL(
  path.join(skill, "container_tools", "artifact_tool_utils.mjs"),
));

const W = 1280;
const H = 720;
const color = {
  paper: "#F8F6F2", white: "#FFFEFA", ink: "#201C19", muted: "#605851",
  red: "#A6192E", darkRed: "#831024", quiet: "#ECE7DE", line: "#D3CABD",
  rose: "#F5E6E7", onDark: "#E7DACB", green: "#285647",
};
const FONT = "Arial";
const presentation = Presentation.create({ slideSize: { width: W, height: H } });
const blankLine = { fill: "none", width: 0 };

function rect(slide, x, y, width, height, fill, stroke = "none") {
  return slide.shapes.add({
    geometry: "rect", position: { left: x, top: y, width, height }, fill,
    line: { fill: stroke, width: stroke === "none" ? 0 : 1 },
  });
}

function text(slide, value, x, y, width, height, options = {}) {
  const { size = 20, fill = color.ink, bold = false, name = "Body", alignment = "left" } = options;
  const shape = slide.shapes.add({
    name, geometry: "textbox", position: { left: x, top: y, width, height },
    fill: "none", line: blankLine,
  });
  shape.text = value;
  shape.text.style = {
    typeface: FONT, fontSize: size + "pt", color: fill, bold, alignment,
    autoFit: "none", verticalAlignment: "top", wrap: "square", insets: 0,
  };
  return shape;
}

async function photo(slide, file, alt, x, y, width, height, fit = "cover") {
  slide.images.add({
    blob: await fs.readFile(path.join(build, "slide-images", file + ".jpg")),
    contentType: "image/jpeg", alt, fit, position: { left: x, top: y, width, height },
  });
}

function footer(slide, dark = false) {
  const fill = dark ? color.onDark : color.muted;
  rect(slide, 64, 658, 1152, 1, dark ? "#5E554D" : color.line);
  text(slide, "FindIt SDSU  /  CS 514 Phase 2", 64, 672, 680, 20, { size: 9, fill });
}

function body(title, subtitle) {
  const slide = presentation.slides.add();
  slide.background.fill = color.paper;
  rect(slide, 0, 0, 1280, 6, color.red);
  text(slide, title, 64, 51, 1152, 62, { name: "Title", size: 35, bold: true });
  if (subtitle) text(slide, subtitle, 64, 122, 1145, 52, { name: "Subtitle", size: 17, fill: color.muted });
  footer(slide);
  return slide;
}

function notes(slide, cues, sources = []) {
  slide.speakerNotes.text = makeSpeakerNotesParagraphs({ cues, sources });
}

function entry(slide, title, detail, x, y, width, height = 94) {
  rect(slide, x, y, width, 1, color.line);
  text(slide, title, x, y + 13, width, 32, { name: "Panel heading", size: 19, bold: true });
  text(slide, detail, x, y + 49, width, height - 43, { size: 16.5, fill: color.muted });
}

function node(slide, label, content, x, y, width, height) {
  rect(slide, x, y, width, height, color.white, color.line);
  rect(slide, x, y, width, 4, color.red);
  text(slide, label, x + 12, y + 12, width - 24, 27, { size: 15, bold: true });
  text(slide, content, x + 12, y + 41, width - 24, height - 44, { size: 11.5, fill: color.muted });
}

function edge(slide, x1, y1, x2, y2) {
  if (x1 === x2) rect(slide, x1, Math.min(y1,y2), 2, Math.abs(y2-y1), color.red);
  else if (y1 === y2) rect(slide, Math.min(x1,x2), y1, Math.abs(x2-x1), 2, color.red);
  else throw new Error("ER connectors use orthogonal segments.");
}

{
  const slide = presentation.slides.add();
  slide.background.fill = color.ink;
  await photo(slide, "bottle", "Fictional red water bottle illustration from the application", 608, 0, 672, H);
  rect(slide, 0, 0, 608, 8, color.red);
  text(slide, "San Diego State University\nCS 514", 64, 62, 450, 60, { size: 15, fill: color.onDark, bold: true });
  text(slide, "FindIt SDSU", 64, 223, 540, 103, { name: "Title", size: 54, fill: color.white, bold: true });
  text(slide, "A campus lost-and-found database", 64, 327, 515, 74, { name: "Subtitle", size: 22, fill: color.onDark });
  text(slide, "Alexander Hills, Andy Thai, Samuel Shadi", 64, 598, 514, 48, { size: 15, fill: color.white });
  notes(slide, ["Alexander · 30 sec. Think about the last time you got up from a campus table and left something there. The person who finds it may have no practical way to reach you. We built FindIt to connect those two reports and keep the claim private."], ["CS 514 Final Database Product Project, page 5.", "Cover art: fictional illustration from the project's Phase 1 demo atlas."]);
}
{
  const slide = body("The campus handoff gap", "Someone can find the item before the owner knows where to look");
  await photo(slide, "campus", "Illustrated campus walkway", 64, 209, 656, 405);
  entry(slide, "The owner", "Remembers what they lost and roughly where they were.", 763, 211, 442, 114);
  entry(slide, "The finder", "Can describe the item and the place where it was found.", 763, 339, 442, 114);
  entry(slide, "The reviewer", "Needs private evidence before confirming a return.", 763, 467, 442, 114);
  notes(slide, ["Alexander · 40 sec. Think of a water bottle left near the library. The owner can describe its sticker and the finder knows exactly where it turned up. A searchable board puts those clues together. A private claim gives the reviewer a detail they can check before confirming the handoff."], ["Application project overview, /product.", "Campus image: fictional illustration from the Phase 1 demo atlas."]);
}
{
  const slide = body("What changed in Phase 2", "The new release builds on the original reporting and claim workflow");
  const columns = [64, 313, 745];
  ["Workflow", "Phase 1", "Phase 2"].forEach((label, index) =>
    text(slide, label, columns[index], 205, index === 0 ? 245 : 415, 34,
      { name: "Panel heading", size: 19, bold: true, fill: color.darkRed }));
  const rows = [
    ["Search", "Substring search and basic filters", "Indexed keywords, date and status"],
    ["Claims", "Private evidence and review", "Blind owner questions, staff review, handover"],
    ["Moderation", "Review and visibility controls", "Analytics and an audit trail"],
    ["Database", "Seven application tables", "Schema v13: 26 tables, FTS5, safe migrations"],
  ];
  rows.forEach((row, index) => {
    const y = 264 + index * 78;
    rect(slide, 64, y - 12, 1152, 1, color.line);
    row.forEach((value, column) => text(slide, value, columns[column], y, column === 0 ? 230 : 420, 56,
      { size: 17, bold: column === 0, fill: column === 1 ? color.muted : color.ink }));
  });
  notes(slide, ["Alexander · 45 sec. Phase 1 gave us a working Flask app with SQLite, photo reports and structured matching. We kept that base. Phase 2 makes it easier to find reports and follow a claim, and it gives reviewers database-backed views of what happened."], ["Git base: work/unified-site, commit 507a1da.", "Schema: database/schema.sql."]);
}
{
  const slide = body("The public report board", "Search and report from the same interface on desktop or phone");
  await photo(slide, "browse", "Actual FindIt browse screen showing search and filters", 64, 198, 756, 436, "contain");
  entry(slide, "Filter the board", "Search a public clue and narrow results by location, type, date, or status.", 850, 207, 360, 123);
  entry(slide, "Post what you know", "Add useful details and up to three photos.", 850, 348, 360, 106);
  entry(slide, "Compare reports", "Open a listing to see which details it shares with a possible match.", 850, 474, 360, 118);
  notes(slide, ["Alexander · 45 sec. Search can match words across a listing’s public fields. The form asks for an item type and approximate place and date. When another report shares enough details, the comparison explains what lines up. Andy will show how those records fit together."], ["Figure: verified local browser capture, fictional reports.", "See app/templates/items.html, report.html, detail.html and app/matching.py."]);
}
{
  const slide = body("Application architecture", "Flask renders the interface and SQLite owns the recovery state");
  const blocks = [
    ["Browser", "Jinja HTML served to the browser\nCSS and focused JavaScript", 64],
    ["Flask", "Validation and signed sessions\nParameterized queries and review", 456],
    ["SQLite", "Foreign keys and claim states\nFTS5, views, and audit triggers", 848],
  ];
  blocks.forEach(([heading, value, x]) => {
    rect(slide, x, 229, 367, 151, color.white, color.line);
    rect(slide, x, 229, 367, 5, color.red);
    text(slide, heading, x + 18, 250, 333, 39, { size: 22, bold: true });
    text(slide, value, x + 18, 301, 333, 65, { size: 16, fill: color.muted });
  });
  edge(slide, 431, 300, 456, 300);
  edge(slide, 823, 300, 848, 300);
  entry(slide, "Files on disk", "Pillow validates and converts images to WebP. SQLite stores the photo metadata and its report relationship.", 64, 450, 527, 120);
  entry(slide, "Deployment", "PythonAnywhere loads the WSGI application and uses a private directory for SQLite and uploads.", 679, 450, 537, 120);
  notes(slide, ["Andy · 35 sec. A search request goes through Flask to SQL and renders back as HTML. A photo is the exception to storing everything in rows. We put the processed bytes on disk and link them by metadata so a report can have several ordered photos."], ["See app/storage.py, app/photo_uploads.py, and deployment/pythonanywhere_wsgi.py."]);
}
{
  const slide = body("Relational model", "Foreign keys connect reports, claims, receipts, and moderation history");
  edge(slide, 298, 252, 418, 252);
  edge(slide, 298, 337, 418, 337);
  edge(slide, 298, 420, 378, 420); edge(slide, 378, 357, 378, 420); edge(slide, 378, 357, 418, 357);
  edge(slide, 704, 250, 876, 250);
  edge(slide, 704, 334, 876, 334);
  edge(slide, 704, 367, 791, 367); edge(slide, 791, 367, 791, 521); edge(slide, 791, 521, 876, 521);
  edge(slide, 1038, 365, 1038, 394);
  edge(slide, 611, 380, 611, 484);
  edge(slide, 208, 210, 208, 181); edge(slide, 208, 181, 1229, 181);
  edge(slide, 1229, 181, 1229, 331); edge(slide, 1204, 331, 1229, 331);
  edge(slide, 1204, 352, 1229, 352); edge(slide, 1229, 352, 1229, 529); edge(slide, 1204, 529, 1229, 529);
  node(slide, "users", "PK id, unique email", 64, 210, 234, 72);
  node(slide, "categories", "PK id, unique name", 64, 299, 234, 72);
  node(slide, "locations", "PK id, unique name", 64, 388, 234, 72);
  node(slide, "submission_attempts", "PK id, keyed actor and timestamp", 64, 484, 302, 81);
  node(slide, "items", "PK id\nFKs to reporter, category, location\nKind, status, visibility, and clues", 418, 226, 286, 154);
  node(slide, "report_deduplication", "PK digest, FK item", 418, 484, 286, 81);
  node(slide, "item_photos", "FK item, one row per photo position", 876, 211, 328, 72);
  node(slide, "claims", "FKs to item and claimant", 876, 299, 328, 72);
  node(slide, "claim_receipts", "PK/FK claim, unique digest", 876, 394, 328, 72);
  node(slide, "moderation_events", "FK item, optional FK claim", 876, 484, 328, 81);
  text(slide, "Final schema: 26 tables and 45 foreign keys. Full ER diagram in the technical report", 64, 610, 1152, 28, { size: 13, fill: color.muted });
  notes(slide, ["Andy · 45 sec. Categories and locations have their own identities, so we do not repeat their labels on every row. Photos depend on an item and position. Claim receipts are optional because existing claims predate them. Submission attempts record a rate-limit bucket independently of user contacts."], ["Source: database/schema.sql.", "Full entity–relationship diagram: technical report, figure 2."]);
}
{
  const slide = body("How claim approval stays consistent", "The database commits the decision and the report state together");
  const stages = [
    ["01  Recheck the claim", "Take a write reservation. Check the claim is still under review and the found item is open, visible and not disputed."],
    ["02  Approve once", "A partial unique index allows one reserved claim per found item, even if two staff click at once."],
    ["03  Record the return", "The handover writes a recovery row, returns the item and closes competing claims in one transaction. Triggers refuse a return without it."],
  ];
  stages.forEach(([heading, value], index) => entry(slide, heading, value, 64, 225 + index * 129, 725, 115));
  rect(slide, 834, 225, 381, 349, color.ink);
  text(slide, "Course concepts", 856, 249, 334, 36, { size: 22, bold: true, fill: color.white });
  ["Foreign keys and normalization", "Constraints and a partial index", "Views and aggregate queries", "Transactions and triggers"].forEach((value, index) =>
    text(slide, value, 856, 313 + 56 * index, 323, 47, { size: 17, fill: color.onDark }));
  notes(slide, ["Andy · 42 sec. If two reviewers choose approve at nearly the same time, the first transaction gets the writer reservation. When the second rechecks the state, that competing claim is already rejected. Even direct database writes have to satisfy the trigger and partial unique index."], ["See app/storage.py review_claim(), app/workspace.py change_claim(), and database/schema.sql."]);
}
{
  const slide = body("Search performance on synthetic data", "SQLite 3.49.1, 12,000 fictional reports, 40 warm runs per query");
  const results = JSON.parse(await fs.readFile(path.join(workspace, "docs", "phase2-benchmark.json"), "utf8"));
  const times = [results.search, results.browse];
  const measurements = [
    ["Selective keyword", "FTS5 narrows the row IDs before SQLite sorts matching results."],
    ["Type, status, date", "A covering index serves the tested report-ID page."],
  ];
  measurements.forEach(([label, explanation], index) => {
    const x = 64 + index * 592;
    rect(slide, x, 215, 552, 1, color.line);
    text(slide, label, x, 234, 546, 39, { name: "Panel heading", size: 23, bold: true });
    text(slide, times[index].before_ms.toFixed(index ? 4 : 2) + " ms", x, 322, 257, 62, { size: 32, fill: color.muted });
    text(slide, times[index].after_ms.toFixed(index ? 4 : 2) + " ms", x + 275, 322, 277, 62, { size: 32, bold: true, fill: color.darkRed });
    text(slide, "Phase 1 plan", x, 396, 257, 29, { size: 15, fill: color.muted });
    text(slide, "Phase 2 plan", x + 275, 396, 277, 29, { size: 15, fill: color.muted });
    text(slide, explanation, x, 474, 515, 73, { size: 17 });
  });
  text(slide, "Warm query execution only. Each comparison returned the same ID page.", 64, 605, 1152, 25, { size: 12, fill: color.muted });
  notes(slide, ["Andy · 38 sec. We generated fictional records in a disposable database and timed equivalent first pages. Search improved most for a selective term because FTS supplies candidate row IDs. The browse gain is smaller and the plan confirms it uses the new covering index. Samuel will show the workflow running."], ["Source: docs/phase2-benchmark.json and database/benchmark_phase2.py."]);
}
{
  const slide = body("Live demonstration", "Two identical AirPods, two claimants, one owner");
  const steps = [
    ["Find the report", "Search AirPods and compare the public clues."],
    ["Submit a private claim", "Answer the hidden questions without seeing the real answers."],
    ["Approve and hand over", "Staff approve, then record how ownership was proven."],
  ];
  steps.forEach(([heading, value], index) => entry(slide, heading, value, 64, 220 + index * 115, 760, 105));
  await photo(slide, "tracking-mobile", "Actual mobile tracker showing pending status for a fictional claim", 911, 181, 196, 423, "contain");
  text(slide, "Local demo with fictional reports", 854, 615, 311, 25, { size: 10.5, fill: color.muted, alignment: "center" });
  notes(slide, ["Samuel · 75 sec. Switch to the local browser. Search for Sierra bottle. Show the two reports share the Library, date, and sticker clue. Open the Found report, submit the fictional proof, and copy the code without projecting it. Use a second browser context to check Pending. Approve the claim from the reviewer tab after confirming the fictional handoff, then refresh the tracker to show Approved.", "If the browser demo fails, use the tracker screenshot on this slide and continue to the analytics screenshot."], ["Demo preparation and fallback: docs/phase2-demo.md.", "Screenshot captured in Playwright from a local fictional claim."]);
}
{
  const slide = body("Verification and privacy", "Local tests cover the public workflow and the restricted review queue");
  await photo(slide, "analytics", "Actual admin dashboard showing aggregated counts from the fictional demo", 64, 211, 726, 421, "contain");
  entry(slide, "116 automated tests passed", "Includes upgrades from version 12, integrity rules, and real concurrent approvals.", 829, 210, 380, 118);
  entry(slide, "The browser journey passed", "Report, match, blind answers, approval and handover in Chromium.", 829, 341, 380, 111);
  entry(slide, "Private by design", "Claim evidence stays with staff. Claimants never see each other.", 829, 472, 380, 107);
  notes(slide, ["Samuel · 30 sec. We tested legacy databases and two competing approvals. We also walked the complete flow in a local browser using fictional reports. The analytics are derived from the database, and the return rate divides returned found items by all found reports in the selected report-date range."], ["Local verification: 112 app and database tests in pytest, plus 4 Playwright browser tests in GitHub Actions.", "Screenshot: local administrative analytics with fictional rows."]);
}
{
  const slide = body("Team contributions", "The original repository history records the team’s work");
  const members = [
    ["Alexander Hills", "Application integration, interface, moderation, and deployment.", "Site integration 09d31e2"],
    ["Andy Thai", "Database design, ER and SQL work, and independent testing.", "Independent QA and CI 9e70758"],
    ["Samuel Shadi", "Technical documentation and presentation preparation.", "Setup and evidence 4bbafe1"],
  ];
  members.forEach(([name, role, reference], index) => {
    const x = 64 + 390 * index;
    entry(slide, name, role, x, 227, 355, 140);
    text(slide, reference, x, 388, 355, 45, { size: 14, fill: color.darkRed, bold: true });
  });
  rect(slide, 64, 490, 1152, 1, color.line);
  text(slide, "AI assistance is recorded in the report and contribution summary", 64, 516, 1152, 50, { size: 18, fill: color.muted });
  notes(slide, ["Samuel · 25 sec. The repository shows the site integration, Andy’s independent QA and CI, and the setup and evidence documents. We will each confirm our own contribution and explain where we used or extended AI-assisted work. The report links the commits."], ["Commit evidence and AI disclosure: docs/phase2-contributions.md."]);
}
{
  const slide = presentation.slides.add();
  slide.background.fill = color.ink;
  rect(slide, 0, 0, W, 8, color.red);
  text(slide, "A shared campus\nrecovery process", 64, 129, 1040, 178, { name: "Title", size: 52, fill: color.white, bold: true });
  text(slide, "A campus pilot could test pickup coordination and verified accounts.", 68, 357, 1000, 69, { size: 24, fill: color.onDark });
  text(slide, "Questions?", 68, 526, 1135, 77, { size: 33, bold: true, fill: color.white });
  footer(slide, true);
  notes(slide, ["Samuel · 30 sec. Our main lesson is that a return should be one database transition. The interface is where users participate, and the constraints keep the result consistent. A campus pilot would first help us understand who holds items and how pickup works. We can take questions now.", "All three · 2 min Q&A. Alexander can cover the UI, Andy the database, and Samuel the documentation and demonstration."], ["Limits and next steps: technical report, final section."]);
}

const render = path.join(build, "slide-review");
await fs.mkdir(render, { recursive: true });
for (const [index, slide] of presentation.slides.items.entries()) {
  const png = await presentation.export({ slide, format: "png", scale: 1 });
  await fs.writeFile(path.join(render, "slide-" + String(index + 1).padStart(2, "0") + ".png"),
    new Uint8Array(await png.arrayBuffer()));
}
const staging = await fs.mkdtemp(path.join(build, "presentation-staging-"));
const candidatePath = path.join(staging, "phase2-presentation-candidate.pptx");
await (await PresentationFile.exportPptx(presentation)).save(candidatePath);
const finalPath = process.env.FINDIT_PRESENTATION_OUTPUT || path.join(workspace, "app", "static", "docs", "phase2-presentation.pptx");
await fs.mkdir(path.dirname(finalPath), { recursive: true });
await finalizePresentation({
  workspaceDir: workspace,
  candidatePath,
  finalPath,
  requestedSlideCount: 12,
  maxTotalSlideCount: 12,
  fontPolicy: { basis: "design", families: [FONT] },
  pythonExecutable: process.env.FINDIT_RUNTIME_PYTHON,
  integrityValidatorPath: path.join(skill, "container_tools", "inspect_presentation_package_integrity.py"),
  layoutValidatorPath: path.join(skill, "container_tools", "inspect_presentation_layout_geometry.py"),
  layoutArgs: ["--expected-slide-size-emu", "12192000,6858000", "--validate-bullet-geometry"],
  verifyArtifactToolImport: true,
  receiptPath: path.join(staging, "validation.json"),
});
console.log(finalPath);
