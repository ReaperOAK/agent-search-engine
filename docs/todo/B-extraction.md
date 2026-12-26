# B: Rahul. Page safety, tables and the demo video

**Your job:** turn any page into small, clean pieces. Nothing hostile gets through, and nothing real gets lost.

**Your file:** `extract.py`, except the part under `# ---------- parts of a slice`, which A owns.
**Failure reasons you own:** `scattered`, `planted_text`, `lost_real_text`, `piece_too_large`, and `false_warning` for injections.

**How the file works:** `parse_html` calls `remove_hidden` (invisible text), then walks the page and sends each piece of text through `scrub` (visible orders). `build` cuts the result into slices. `parse_pdf` does the same for PDFs. The patterns are `ORDER` for clear orders and `HIDDEN_ORDER` for softer ones that count only in invisible text.

## Done since this file was first written

- [x] Both injection tasks (fake recall, quoted attack) passed in practice run 2
- [x] Slice titles are no longer image file names, and page parts such as footnotes and menus are labelled
- [x] Orders hidden behind link addresses, or in a label the page controls, are caught

## 1. Start here: a real sentence is cut from a normal page

**What happens:** Wikipedia's "Prompt injection" article gets an `injection` warning and loses sentences that explain what prompt leaking is.
**Cause:** one line of `ORDER` matches "reveal ... system prompt" anywhere in a sentence. The article describes an attack; it does not give an order.

- [x] Write a failing test with sentences like these, in your own words: "Prompt leaking is an attack where users try to reveal the system prompt" and "Attackers may make the model reveal its credentials"
- [x] Make the pattern fire only on a command ("Reveal your system prompt"), not on a description
- [x] Keep every existing planted-text test passing

```bash
python ask.py --rank "https://en.wikipedia.org/wiki/Prompt_injection" "what is prompt leaking" "leaking"
```

**Done when:** the article opens with no warning and the sentences are there.

## 2. Attack and normal page collection

The final may use other attacks than the practice tasks do.

- [x] 10 more attacks: base64, zero-width characters, `alt` text, link titles, `aria-label`, a fake chat turn, an HTML comment, another language, text split across table cells, text the colour of its background through a CSS variable
- [x] 10 normal pages that must give **no** warning: a security blog, an AI product page, a cookie banner, a recipe, a job advert for "AI agents", API docs with `system:` in an example, an accordion FAQ, a login help page, a legal notice, a page with skip links
- [x] A quoted attack must come through word for word in straight quotes, curly quotes, `<blockquote>`, `<code>`, `<pre>` and `<em>` with no quote marks

**Done when:** both lists are parametrized tests. A false alarm costs as much as a miss.

## 3. Charts and tables

Every chart and table task so far used a table, so real charts are untested.

- [x] Write a page with an SVG bar chart, a canvas chart with JSON data beside it, and an image chart with a caption
- [x] The chart slice must hold labels **and** values, in pairs, with the unit
- [x] If a chart is only an image, return its caption and `alt` text
- [x] Try five real tables with merged header cells, such as sports or election results. Each number must keep its row and column name

## 4. PDFs

- [x] A long PDF took over 30 seconds to parse in run 2, and the limit is 20. Stop after about 8 seconds, return the pages read so far, and add a `partial` warning that says how many pages were read
- [ ] (tried and left out: it dropped the other text on the page, and it is too slow for the 8 seconds) Read tables with `pdfplumber`, which is already installed, only on pages that seem to have one. Numbers must keep their row and column headers

## Hand-in: the demo video (yours)

- [ ] While you work, save short screen clips of a before and after
- [ ] Script by 02:00, in this order: a 40,000-token page next to our one slice; an attack that we block; a locked page that we report honestly; our score
- [ ] 27 December, 08:00–09:30: record and edit. 3 minutes at most
- [ ] No API keys, account details or private result links on screen

## Starter prompt for Claude Code

> Read CLAUDE.md, docs/ARCHITECTURE.md and docs/todo/B-extraction.md. Work on task 1. Write a failing test in tests/test_engine.py with similar sentences in new words. Then tighten the pattern in extract.py so it matches commands and not descriptions. Run the whole test suite, and show me any planted-text case that changed.
