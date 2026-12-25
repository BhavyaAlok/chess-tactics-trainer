# UI Redesign Specification

> **Status:** Implemented on the training branch. The revised Home layout below supersedes the earlier reference.
> **Branch:** `feature/training-runs-indexeddb` (dual FastAPI + static/GitHub Pages build)
> **Constraint:** No changes to storage schema (`puzzle_state`, `collections`, `rating_history`, `meta`, `phase0_learn_progress`), run scoring rules, or Elo math. All changes are presentation, aggregation, and navigation only.

---

## 1. Core Design Principles

1. **Eliminate middot text walls**
   Remove raw `runText()` dumps (`Run 3 · 31/50 visited · 87% solved · 8.8s per correct · 5:15 elapsed · Last 44/50...`) from cards, list rows, and Home. Replace with crisp aligned numbers, progress bars, and clear CTAs.
2. **Separation of concerns: Training pages vs. Progress Dashboard**
   - **Training pages (`Home`, `1. Learning`, `2. Practice`, `3. Apply`)** stay calm and factual: **Progress bar** + **`Runs | Avg time | Accuracy`** + **clickable `N to fix →`**.
   - **Trends, comparisons, and improvement insights** live exclusively inside the **Progress Dashboard** (`/stats`).
3. **No heatmaps, no giant dropdowns, no exploded button walls**
   - No 123/180-square heatmaps.
   - No 185-item `<select>` dropdown in Compare Runs.
   - No 13-button or 123-chip pickers cluttering pages.
   - Use **grouped range bands** (`Sets 1–20`, `21–40`, …) for Phase 3 browsing and set-wise inspection.
4. **Honest CTAs & consistent row rhythm**
   - Active runs show **`Resume 31/50 →`** (never `Start`).
   - Completed collections show **`Rerun`** / **`Start Overall Cycle 2`**.
   - List rows keep uniform vertical height (zero hanging blue caption lines underneath titles).
5. **No raw puzzle IDs in learner-facing review**
   - Mistake Notebook groups mistakes by **Phase** and **Motif** rather than forcing learners to pick IDs like `PQNFKR` or `KFNEOS`.
6. **Clickable `Fix` counts everywhere**
   - Every `N to fix →` badge on Home, Phase 1, Phase 2, Phase 3, and Progress Dashboard links directly to `/review` pre-filtered to that exact pack / track (e.g., `/review?pack=p2_1&track=mate_in_2`).
7. **Theme compatibility**
   - Reuse existing theme tokens across `base.css` and all 5 themes (`pastel`, `xp`, `dark`, `light`, `retro90s`). Keep retro crisp borders/shadows consistent with each theme.

---

## 2. Page-by-Page Changes

### 2.1 Home (`/`)
**Problems solved:** Stops the 12-row vertical wall of active runs with ambiguous labels like `Set 19` and long middot lines.

- **Your training path** comes first. Beside the heading, show two labeled icon links, **Mistake Notebook** with the current open count and **Progress** with current puzzle Elo. Both links remain available at zero activity and wrap below the title on narrow screens.
- Show three equal phase cards (Learning, Practice, Apply the Concepts), each with its number, chess piece, lifetime coverage percentage, bar, and compact chapter, track or set status. Use mint, gold and lavender in Retro Pastel and existing theme tokens elsewhere.
- **Continue training** sits below the cards. Show at most one active collection per subphase (1.2, 1.3, 2.1 including All Thematic, 3.1, 3.2, 3.3). Choose the most recently updated in each group, sort newest first and omit inactive groups and aggregate cycles. Hide the section if empty.
- Highlight only the first row as **Last played** with the primary Resume action. Keep other Resume buttons secondary. Align subphase badge, unambiguous name, progress bar and fraction, completed runs, average clean time and accuracy. On mobile keep the action and progress together with labeled stats.
- **Try the trainer** is a collapsed disclosure after Continue, with completed sets out of four in the summary. Preserve the guide, reset, direct #trial access and per-set progress out of nine with accuracy.
- Today's training time and additional recommendations are future ideas. The existing lifetime counter does not identify time spent today.

### 2.2 Phase 1 · Learning (`/phase1`)
**Problems solved:** Fixes conflicting `solved` vs `visited` numbers, `Start` button on active runs, and 3-line wrapped captions.

- **3 equal-height cards (`1.1 Chapters`, `1.2 Tagged`, `1.3 Untagged`):**
  - **1.1 Chapters:** Progress bar (`60/65 examples`), `12 / 13` chapters badge, `Browse chapters →`.
  - **1.2 Tagged & 1.3 Untagged:**
    - Top-right: clickable **`N to fix`** link (when > 0).
    - Progress bar matches **active run** (when a run is active, e.g., `31/50 · Run 3`) or lifetime coverage when idle.
    - Clean 3-column mini-stat strip: **`Runs | Avg time | Accuracy`** (no dumbbell dots or "Last 44/50…" captions).
    - CTA button accurately reflects state: **`Resume 31/50 →`**, **`Start run →`**, or **`Rerun`**.

---

### 2.3 Phase 2 · Thematic Practice (`/phase2`)
**Problems solved:** Fixes uneven row heights, duplicated `106 solved · 63 to fix` vs `Run 3 · 68/150 visited…`, and hanging blue sentences.

- **All Thematic header strip:**
  - Shows overall `All Thematic` progress bar, compact `N runs · avg · acc`, clickable **`N to fix →`** (filtered to `pack=p2_1`), and **`Resume All Tracks →`**.
- **13-track fixed-height table/list:**
  - Columns: **`# / Track` | `Progress` (`bar + done/total`) | `Runs` | `Avg` | `Acc` | `Fix` (clickable `N to fix →`) | `Action` (`Resume` / `Rerun` / `Start`)**.
  - Mobile (`< 640px`): clean 2-line compact grid without horizontal overflow.
  - Clicking the row body opens the track play view (or chooser if completed); clicking **`N to fix →`** navigates to `/review?pack=p2_1&track=<track>`.

---

### 2.4 Phase 3 · Apply the Concepts (`/phase3`)
**Problems solved:** Replaces long scrolling 123–180-set walls while keeping the clearly labeled `3.1` / `3.2` / `3.3` switcher buttons.

- **Top switcher (full clear labels, matching current app):**
  - **`3.1 Daily Mixed Sets`** (shows `N done · acc`)
  - **`3.2 Mixed Ladder`** (shows `Cycle N (done/123) · acc`)
  - **`3.3 Final Practice Test`** (shows `N cycle(s) done · acc`)
- **Active section summary card:**
  - Progress bar (`done / total sets completed`) + clickable **`N to fix →`** (`/review?pack=p3_x`).
  - 3-column stat strip: **`Runs / Cycle | Avg time | Accuracy`**.
  - Primary CTA button: `Resume Daily Set 25 →` / `Resume Set 18 →` / `Start Overall Cycle 2` (when cycle archived).
- **Grouped range bands (instead of 123–180 scrolling rows):**
  - Groups sets in blocks of **20** (`Sets 1–20`, `21–40`, … — only 6–9 rows total).
  - Each band shows: range label, progress bar (`done/total`), avg accuracy (`% avg`), and `View ▼` / `Hide ▲`.
  - Expanding a band reveals clean mini-cards for just those ≤20 sets: `Set #`, accuracy (`%` / `Active` / `—`), and `runs · avg`.
  - Note: Preserve existing `Starter Set` naming for set 1 in `3.2` and `3.3`.

---

### 2.5 Mistake Notebook (`/review`)
**Problems solved:** Replaces raw puzzle-ID table (`PQNFKR`, `KFNEOS`) and dropdowns with human-friendly grouped practice.

- **Top summary & hero action:**
  - Headline: **`N open · M resolved`** (two consecutive clean independent solves clear a puzzle).
  - Prominent **`Practice Random Mistake →`** button (opens random mistake from current filter, or across all open mistakes if unfiltered).
- **Filter banner (when navigated via a `Fix` link or query params):**
  - Shows active scope (e.g., `Filtered: 2.1 Mate in 2`) with one-click **`Clear filter`**.
- **Segmented view toggle (`By Phase` | `By Motif`):**
  - **By Phase:** Clickable horizontal bars for `1.2`, `1.3`, `2.1`, `3.1`, `3.2`, `3.3` showing open count and direct **`Fix →`** (launches `/play?mode=mistakes&pack=<pack>`).
  - **By Motif:** Ranked horizontal bars across all motifs with open count and direct **`Fix →`** (launches `/play?mode=mistakes&track=<track>`).
- **Optional drill-down (future/secondary):** If a learner clicks a phase bar and wants sub-set granularity, show sub-cards rather than raw puzzle IDs.

---

### 2.6 Progress Dashboard (`/stats`, renamed from Stats)
**Problems solved:** Replaces the 185-item Compare Runs dropdown and removes the standalone *"First and latest result by motif"* table from a cluttered single column. Centralizes **all** improvement and analytical views in 4 clean sub-tabs.

#### Tab 1 · Overview
- **6 KPI cards:** `Rating` (+delta), `Coverage` (`done/total`), `Clean rate` (with first-try rate), `Avg / correct` (with delta vs Run 1 when available), `Trained` (`Xh Ym`), `Mistakes` (`open / resolved`).
- **Headline insight + Elo climb sparkline:** Plain-English summary of repeat-run accuracy/speed gains + smooth SVG Elo chart.
- **3 clickable Phase summary cards (`1. Learning`, `2. Practice`, `3. Apply the Concepts`):** Coverage bar, `covered`, `clean %`, `avg time`. Clicking jumps directly to **Tab 2 · By Phase & Sets** on that phase.
- **Two-column bottom row:**
  - **Biggest improvements (`First ○ → Latest ●`):** Dumbbell dots showing first-run vs latest-run accuracy on repeated collections.
  - **Weakest motifs right now:** Top 6 lowest-accuracy motifs with colored bars and clickable **`N fix`** links.

#### Tab 2 · By Phase & Sets
- **Phase selector buttons:** `1. Learning` | `2.1 Thematic Practice` | `3.1 Daily Mixed Sets` | `3.2 Mixed Ladder` | `3.3 Final Practice Test`.
- **1. Learning:** 3 cards (`1.1`, `1.2`, `1.3`) with compact run-by-run accuracy/speed rows (using actual run history from `collections.data.history`).
- **2.1 Thematic Practice:** Full 13-track analytics table: `Track | Progress | Runs | Avg | First ○ → Latest ● | Clickable Mistakes`.
- **3.1 / 3.2 / 3.3:**
  - 4 summary KPIs (`Completion`, `Avg accuracy`, `Avg / correct`, `Open mistakes`).
  - **Set range bands table** (`Sets 1–20`, `21–40`, …): `Completed bar`, `Avg accuracy`, `Low – High`, `Inspect ▼`.
  - **Expandable set-wise table** inside the selected band: `Set #`, `Runs`, `Accuracy`, `Avg time`, `Status`.

#### Tab 3 · By Motif
- Cross-curriculum motif table covering all practiced motifs.
- Sort toggle: **`Weakest` | `Most missed` | `Slowest` | `Most improved`**.
- Columns: `Motif | Accuracy bar + % | Avg time | Gain (pp) | Mistakes (clickable open + resolved count) | Drill →`.

#### Tab 4 · Accuracy & Speed
- **Accuracy by puzzle rating band:** `< 1200`, `1200–1499`, `1500–1799`, `1800–2099`, `2100–2399`, `2400+` showing clean first-try solve %, avg time, and puzzle count.
- **First try vs Latest accuracy by phase:** Dumbbell chart comparing `1.2`, `1.3`, `2.1`, `3.1`, `3.2`, `3.3`.

> **Data note for Tab 4 & Cross-Phase Motif stats:**
> `puzzle_state` already stores `puzzle_id`, `pack`, `track`, `first_result`, `status`, `first_time_ms`, `latest_time_ms`, `times_failed`, and `recovery_count`. To compute **accuracy by rating band** and **cross-curriculum motif breakdown** accurately on both FastAPI and GitHub Pages static builds, we join `puzzle_state` against the loaded pack metadata (`rating` + `track`/`themes`) via a lightweight helper (already available in memory on FastAPI and via static JSON metadata on Pages).

---

## 3. Implementation and verification

- Home, Learning, Practice, Apply, Notebook and Progress use shared renderers in `app/static/js/dashboard.js` with page templates under `app/templates/`. Progress uses URL fragments to support browser navigation between views.
- `runs.js` supplies read-only summary, accuracy, timing and range helpers. `play.js` shuffles only explicitly randomized mistake decks and preserves the selected scope on return.
- FastAPI serves `/api/training` with a progress snapshot and metadata for attempted IDs. The static adapter reads the equivalent IndexedDB tables and the generated `data/training.json` catalog. Both use `app/services/deck.py` for motif classification. The v2 export remains unchanged.
- `app/static/css/training.css` uses the existing theme variables. Retro Pastel adds the phase colors in `themes/pastel.css`.
- Browser coverage in `tests/browser/` checks bounded resume, Fix links, filtered random practice, grouped sets, run histories, all four Progress tabs and theme layout on both FastAPI and a static build mounted at `/tactics`.

---

## 4. Implementation decisions

- Rename Stats to Progress and keep /stats. Average time always means time per clean response. Missing historical times stay unknown.
- Use 20-set groups, with a shorter final group. Preserve the first completion in each overall cycle and distinguish independent replays.
- Shuffle the filtered open deck for random mistake practice. Keep the two-clean-solve recovery rule. Use the assigned track or the existing priority classifier on puzzle themes when no track exists, including for review filters.
- Keep optional Pre-alignment separate and disabled by default. Do not change scoring, backup format, or storage.
