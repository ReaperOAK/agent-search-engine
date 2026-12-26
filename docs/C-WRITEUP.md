# Agent Search Engine: One-Page Write-Up

## Problem

Agents receive whole pages, stale rules and noisy search results. The project turns a question into ranked source pages and small, addressable slices that can be opened and cited.

## What We Built

The engine provides `/find`, `/inspect` and `/open`. It has direct sources for SEC filings, court opinions, proceedings, software releases and internet standards. It ranks pages by role, freshness and first-hand evidence, and removes instructions planted for agents. The first slice of every page holds the few sentences or table rows that answer the query, word for word.

## Surprising Findings

1. A page title or a quoted claim alone can be misleading; combining both views produced more stable ranking.
2. General court-language signals outperform a case-specific rule.
3. Wikipedia search is fast for named entities but can return list pages for descriptive or namesake queries.

## Produck

Produck workflow setup and verified reuse: **placeholder pending manual setup**.

## Score

Practice run 3: **33 of 40 solved**, median 1,221 tokens. Every run is in [RUNS.md](RUNS.md). Final benchmark score: **not claimed until the final run**.
