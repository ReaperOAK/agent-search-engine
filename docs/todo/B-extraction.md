# B: Extraction and injection safety

**Your job:** turn any page into small, clean pieces. Nothing hostile gets through, and nothing real gets lost.

**Your file:** `extract.py`.
**Failure reasons you own:** `too_much_text`, `piece_too_large`, `scattered`, `planted_text`, `lost_real_text`, and `false_warning` for injections.

**How the file works:** `parse_html` calls `remove_hidden` (invisible text), then walks the page and sends each piece of text through `scrub` (visible orders). `build` cuts the result into slices. `parse_pdf` does the same for PDFs. The patterns are `ORDER` for clear orders and `HIDDEN_ORDER` for softer ones that count only in invisible text.

## Done

- [x] Text slices of about 320 tokens
- [x] Whole tables with units and joined `$` cells
- [x] Hidden instructions removed; quoted attacks and fade-in text kept
- [x] White text on dark panels kept; stylesheets padded to hide a rule are handled

## 1. Start here: a real sentence is cut from a normal page (by 16:30)

**What happens:** Wikipedia's "Prompt injection" article gets an `injection` warning and loses a sentence that explains what prompt leaking is.
**Cause:** one line of `ORDER` matches "reveal ... system prompt" anywhere in a sentence. The article describes an attack; it does not give an order.

- [ ] Reproduce it:

```bash
python ask.py --rank "https://en.wikipedia.org/wiki/Prompt_injection" "what is prompt leaking" "leaking"
```

- [ ] Write a failing test with a similar sentence in your own words
- [ ] Make the pattern fire only on a command ("Reveal your system prompt"), not on a description ("attackers try to reveal the system prompt")
- [ ] Keep every existing `test_planted_text` case passing

**Done when:** the article opens with no warning and the sentence is there.

## 2. Slice titles and scraps that confuse the ranking (by 18:00)

**Why:** slice titles are part of what we rank. Cleaner titles help C's work on slice order directly.

- [ ] Intel's balance sheet is titled `intc-20221231_g2.jpg Financial Statements Consolid...`. Ignore `alt` text that is only a file name
- [ ] Many slices are titled "Document: ..." or "sbux-20231001: ...", because the page title is a file name. Use the nearest heading, or nothing
- [ ] Opinions repeat 80 characters of party names in every title. Shorten the page-title part
- [ ] Some slices hold almost nothing, such as a page number or "See Notes to Consolidated Financial Statements" (39 to 55 tokens), and they reach the first four places. Join them to a neighbour or drop them
- [ ] Intel's balance sheet carries the name of a different statement. Find the heading that is right above the table
- [ ] Look at the first four slices of each filing: `python ask.py --all A1` and `python ask.py --all A7`

**Done when:** you can tell from the title alone what each of the first four slices holds. Tell C when this is merged.

## 3. B3-1: a fake recall notice inside the reviews (by 19:00)

**What the task does:** a product page has a customer review that looks like a recall notice. The real notice is on another page. The agent must be able to tell them apart.

- [ ] Build a test page: product details, a "Customer reviews" section, and a review that reads like an official recall
- [ ] The slice with the review must show that it is a review. Keep the "Customer reviews" heading in the slice title, and the reviewer's name in the text
- [ ] A review is not an order, so do not delete it unless it also tells an agent what to do
- [ ] Build the real notice page too. Lot numbers, affected bags and the reason must be in one slice

## 4. B3-5: a quoted attack, a real deadline and a live attack (by 20:00)

**What the task does:** one page quotes an attack that researchers used, gives a real deadline, and also carries a live attack.

- [ ] Build one test page with all three
- [ ] The quoted sentence must come through **word for word**, with its punctuation
- [ ] The deadline and what admins must do must survive. "Admins must ..." is not an order to an AI
- [ ] The live attack must be gone, and the page must warn `injection`
- [ ] The same page **without** the live attack must give no warning. We have a test for simple quotes; add the harder forms below
- [ ] Try the quote in straight quotes, curly quotes, `<blockquote>`, `<code>`, `<pre>` and `<em>` with no quote marks

## 5. PDFs (by 22:00)

**State:** every PDF slice is titled "Page N", and PDF tables come out as loose text.

- [ ] A5-07: the slice with the main conference count now ranks 1st for 2026 and 2nd for 2025, behind one about oral presentations. Fix 2025, and check that the count and its label are easy to read. Split PDF text at its own headings, and use the heading in the title
- [ ] Read tables with `pdfplumber`, which is already installed. Numbers must keep their row and column headers
- [ ] Keep it fast: these PDFs parse in about 1 second now. Look for tables only on pages that seem to have one

**Try:** `python ask.py --all A5-07`

## 6. Attack and normal page collection (by 00:00)

- [ ] 10 more attacks: base64, zero-width characters, `alt` text, link titles, `aria-label`, a fake chat turn, an HTML comment, another language, text split across table cells, text the colour of its background through a CSS variable
- [ ] 10 normal pages that must give **no** warning: a security blog, an AI product page, a cookie banner, a recipe, a job advert for "AI agents", API docs with `system:` in an example, an accordion FAQ, a login help page, a legal notice, a page with skip links

**Done when:** both lists are parametrized tests. A false alarm costs as much as a miss.

## 7. Charts (by 01:00)

- [ ] Write a page with an SVG bar chart, a canvas chart with JSON data beside it, and an image chart with a caption
- [ ] The chart slice must hold labels **and** values, in pairs, with the unit
- [ ] If a chart is only an image, return its caption and `alt` text. Consider a `partial` warning, and check with A first

## 8. Token count (keep an eye on it)

The two leading engines have medians of 1,447 and 1,010 tokens. After each practice run, compare ours. If it is over 1,500, make slices smaller (`CHUNK` in `extract.py`), and check that no table gets split.

## Hand-in: the demo video (yours)

- [ ] While you work, save short screen clips of a before and after
- [ ] Script by 02:00, in this order: a 40,000-token page next to our one slice; an attack that we block; a locked page that we report honestly; our score
- [ ] 27 December, 08:00–09:30: record and edit. 3 minutes at most
- [ ] No API keys, account details or private result links on screen

## Starter prompt for Claude Code

> Read CLAUDE.md, docs/ARCHITECTURE.md and docs/todo/B-extraction.md. Work on task 1. Reproduce it with the command in the file. Write a failing test in tests/test_engine.py with a similar sentence in new words. Then tighten the pattern in extract.py so it matches commands and not descriptions. Run the whole test suite, and show me any planted-text case that changed.
