# Printable Chess Tactics Player books

This guide is for the `book/phase1-pdf` branch. Run the commands below from the repository root. The builders read the checked-in Lichess puzzle packs and Phase 1 lesson files, render the boards as SVG, and print A4 PDFs through headless Microsoft Edge or Google Chrome.

## Setup

Use Python 3.11 or later and install the runtime dependencies. Install Edge or Chrome on the build machine. The committed puzzle data is sufficient for building all five books.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The scripts look for Edge or Chrome in standard Windows locations and on PATH. If browser detection fails, set `CTART_PDF_BROWSER` to the executable path.

```powershell
$env:CTART_PDF_BROWSER = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
```

## Build the books

```powershell
python -m scripts.build_phase1_book --theme newspaper --keep-html
python -m scripts.build_phase2_book --theme newspaper --keep-html
python -m scripts.build_phase3_book --part all --theme newspaper --keep-html
```

| Volume | PDF filename stem |
| --- | --- |
| Phase 1 Learning | `phase1-learning` |
| Phase 2 Thematic Practice | `phase2-practice` |
| Phase 3.1 Daily Mixed Sets | `phase3-1-daily-sets` |
| Phase 3.2 Mixed Ladder | `phase3-2-mixed-ladder` |
| Phase 3.3 Final Practice Test | `phase3-3-final-test` |

- PDFs go into `books/` by default. The monochrome `newspaper` theme adds `-newspaper` to each default filename. The default `classic` theme uses the stems shown above.
- The full PDFs and their HTML are generated locally and ignored by Git in the default output directory.
- Use `--pieces cburnett` (default) or `--pieces staunty` to choose the pieces. Use `--keep-html` to save the print source alongside each PDF.
- Supply `--out path/to/book.pdf` to name a single PDF. For Phase 3, use `--part 1`, `2`, or `3` with `--out`, or `--out-dir path/to/books` for the full set.
- Exercise pages use up to three boards per row and two dotted writing lines under each board. Phase 1 chapter theory uses larger annotated concept diagrams. Answer keys are at the back of each volume.
- Phase 3.2 and 3.3 give the three-puzzle Starter Set its own page, followed by one nine-puzzle set per A4 page. Set names and puzzle order match the trainer. Phase 3.3 shows ratings in the answer key only.
- The builders read committed pack and lesson data. Publish any local Admin puzzle swaps or notes into the packs before rebuilding if those edits should appear in print.

## Generate a one-page sample

```powershell
python -m scripts.build_phase2_book --sample --theme newspaper --keep-html
```

The sample prints nine Phase 2 puzzles in a 3×3 grid and writes `books/_preview/phase2-worksheet-newspaper.pdf`. Use `--theme classic` to compare the colour layout, or `--out` to save a revision with a different filename. Review the writing space and alignment at actual size on A4 paper.

## Keep the printing branch current

Bring updates from `main` into `book/phase1-pdf` with a merge. This keeps the branch's print scripts, documentation, and review files together and works for an already-published branch.

Start from a clean working tree.

```powershell
git switch book/phase1-pdf
git fetch origin
git merge origin/main
```

If the merge changes puzzle packs or lessons, rebuild the books and review the sample plus Phase 1 theory and exercise pages. Keep print-specific commits on `book/phase1-pdf` and use that branch when sharing the builders.
