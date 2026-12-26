# Agent Search Engine: One-Page Write-Up

## Problem

Agents receive whole pages, stale rules and noisy search results. The project turns a question into ranked source pages and small, addressable slices that can be opened and cited.

## What We Built

The engine provides `/find`, `/inspect` and `/open`, direct sources for SEC filings, court opinions and proceedings, table and opinion slice ranking, role and freshness signals, injection protection, multi-part query decomposition and date-sensitive rule scoring.

## Surprising Findings

1. A page title or a quoted claim alone can be misleading; combining both views produced more stable ranking.
2. General court-language signals outperform a case-specific rule.
3. Wikipedia search is fast for named entities but can return list pages for descriptive or namesake queries.

## Produck

Produck workflow setup and verified reuse: **placeholder pending manual setup**.

## Score

Verified local result: **85 tests passed**. Final benchmark score: **not claimed until an official run is available**.
