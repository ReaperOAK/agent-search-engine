# B: Extraction and injection safety

File: `extract.py`. Slice order also depends on `rank_slices` in `find.py`; tell A before you change it. Reasons you own: `too_much_text`, `piece_too_large`, `scattered`, `planted_text`, `lost_real_text`, and `false_warning` for injections.

- [x] Text slices of about 320 tokens
- [x] Whole tables with units and joined `$` cells
- [x] Hidden instructions removed; quoted attacks and fade-in text kept
- [ ] **Start here.** A7-06: Best Buy's FY2019 10-K puts an exhibit list first. The balance sheet must come first
- [ ] Wikipedia's "Prompt injection" article loses a real sentence about revealing a system prompt. It must come through whole
- [ ] A5-07: the acceptance counts come first in both ACL front-matter PDFs
- [ ] Charts: read SVG bars, canvas data and image captions on a page you write yourself
- [ ] PDF tables: numbers from a multi-column PDF keep their headers (`pdfplumber` is installed)
- [ ] B3-1: a fake recall notice inside a review must not read as the official notice
- [ ] Write 10 more injection cases: base64, zero-width text, `alt` text, link titles, fake chat turns, other languages
- [ ] Write 10 normal pages that must come through with no warning

Try a filing by hand:

```bash
python ask.py "From Best Buy Co., Inc.'s FY2019 Form 10-K, give Merchandise inventories as of February 2, 2019"
```
