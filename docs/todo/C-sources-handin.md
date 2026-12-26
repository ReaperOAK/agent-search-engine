# C: Sources, freshness, multi-hop and hand-in

File: `sources.py`. Reasons you own: `wrong_source`, `missing_fact`, `wrong_value`, `stale_value`.

## Engine (until 02:00)

- [x] SEC filings by company and period
- [x] Case law by citation
- [x] ACL Anthology, newest two editions
- [ ] **Start here.** A2-05 and A2-08: the slice with the deciding sentence must come first for Rafiyev v. Mukasey and Phillips v. AWH
- [ ] H-FV-01: a limit changed by amendments, a suspension and a future change. Return the text in force on the date asked, and never a later rule. Build a small test site for it
- [ ] H-MH-02: Fraser River, Simon Fraser's birth year, Harvard's founding year. Each search returns a page that states the fact
- [ ] Opinions after 2020, which `static.case.law` may not have
- [ ] Companies missing from the SEC ticker list, such as ones that were bought

## Hand-in

- [ ] Today: ask on the Produck Discord which deadline is right, and whether telemetry off affects the build trace
- [ ] Today: pair the Produck plugin, open the brief with `/draw-theme`, and save one workflow from this build
- [ ] Record screen clips as features land, so the video is not a morning job
- [ ] Video of 3 minutes or less. Start with a 40,000-token page against our slice, then show a blocked injection
- [ ] Write-up: what it does and how we used Produck
- [ ] Architecture diagram and final scores in the README
- [ ] 27 Dec, 08:00: scan the history for secrets, then make the repo public

Before you install the plugin: it hooks your Claude Code prompts and tool calls and sends masked workflow data to Produck. Use a separate Claude profile with no work history in it.
