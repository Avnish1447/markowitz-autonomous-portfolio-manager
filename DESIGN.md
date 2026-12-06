# Design System

## Palette

- **Shell & Primary Ink (`--navy`):** `#1F2A44` — committed masthead, navigation bar, primary headings, and AUM curve line.
- **Elevated Navy (`--navy-2`):** `#2A3859` — interactive hover states inside the Navy shell.
- **Warm Beige (`--beige`):** `#E8DCC8` — shell secondary text and warm editorial accent.
- **Workspace Ground (`--bg`):** `#F4EFE6` — warm alabaster/parchment ground tinted from `#E8DCC8`.
- **Elevated Panel (`--panel`):** `#FCF9F4` — KPI cards, chart containers, and table surfaces.
- **Secondary Surface (`--panel-2`):** `#EFE7DA` — table headers, inputs, and row hover states.
- **Soft Gold (`--gold`):** `#C6A75E` — active tab underline, status indicator dot, KPI hover border, and MODERATE risk markers.
- **Deep Bronze Gold (`--gold-deep`):** `#7D5E1E` — accessible gold-toned text/pill ink on light surfaces.
- **Hairline Borders (`--border` / `--border-strong`):** `#D9CEBC` / `#BFB098`
- **Muted Text (`--muted`):** `#505D75`
- **Semantic States:** Emerald `#0F766E` (`LOW` / `ORDER_FILLED`), Amber `#B45309` (`RISK_VETO`), Crimson `#B91C1C` (`HIGH` / `ORDER_BLOCKED`).

## Typography

- **Display / Editorial Headings:** `Bodoni Moda` (`"Didot", "Bodoni MT", Georgia, serif`) — masthead title, KPI headline numerals, and card titles.
- **UI & Tabular Data:** System sans-serif (`-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`) with `font-variant-numeric: tabular-nums` across all KPIs, charts, and financial tables.

## Layout & Components

- **Shell:** Full-width `#1F2A44` Navy header + single-row `role="tablist"` navigation with `#C6A75E` 2px bottom-border active indicator.
- **KPI Strip:** Responsive auto-fit grid (2 columns on `<640px`), hairline `#D9CEBC` borders, gold hover highlight.
- **Charts & Tables:** Two-column desktop grid (`1.2fr 1fr`, single column `<960px`), sticky `#EFE7DA` table headers, right-aligned numeric columns, and `40px+` mobile scrollability.
