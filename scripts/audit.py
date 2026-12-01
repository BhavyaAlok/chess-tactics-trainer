"""Dry-run the pack selection and write a feasibility report."""
from __future__ import annotations

import json
import sys

from tactics.build import build_all, load_sample
from tactics.config import (
    AUDIT_JSON,
    AUDIT_MD,
    BUILD_SEED,
    SAMPLE_META_PATH,
    SAMPLE_PATH,
    WORK_DIR,
)


def _fmt_range(lo, hi) -> str:
    return f"{lo}–{hi}" if lo is not None and hi is not None else "—"


def main() -> int:
    if not SAMPLE_PATH.exists():
        print(f"Missing sample: {SAMPLE_PATH}", file=sys.stderr)
        print("Run: python -m scripts.sample_hf", file=sys.stderr)
        return 1

    print("Loading sample…")
    puzzles, bad = load_sample(SAMPLE_PATH)
    print(f"Parsed {len(puzzles):,} valid puzzles ({bad:,} malformed/illegal skipped)")

    print("Selecting packs (dry run)…")
    result = build_all(puzzles, BUILD_SEED)
    report = result.report

    sample_meta = json.loads(SAMPLE_META_PATH.read_text(encoding="utf-8")) if SAMPLE_META_PATH.exists() else {}
    audit = {
        "sample_meta": sample_meta,
        "parsed_puzzles": len(puzzles),
        "malformed": bad,
        "report": report,
    }
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    AUDIT_JSON.write_text(json.dumps(audit, indent=1), encoding="utf-8")

    lines: list[str] = []
    lines.append("# Lichess 100k sample — feasibility audit\n")
    lines.append(
        f"- Sample rows scanned: {sample_meta.get('rows_scanned', '?'):,}\n"
        if isinstance(sample_meta.get("rows_scanned"), int)
        else "- Sample rows scanned: ?\n"
    )
    lines.append(f"- Parsed valid puzzles: {len(puzzles):,}\n")
    lines.append(f"- Malformed/illegal skipped: {bad:,}\n")
    lines.append(f"- After FEN dedupe: {report['deduped_pool']:,}\n")
    lines.append(f"- Build seed: {report['seed']}\n\n")

    lines.append("## Part 1 tracks\n\n")
    lines.append("| Track | Requested | Selected | Actual range | Quality | Sub-buckets | Filled | Notes |\n")
    lines.append("|---|---:|---:|---|---|---|---:|---|\n")
    for t in report["part1"]["tracks"]:
        subs = ", ".join(f"{k} {v}" for k, v in t["sub_buckets"].items()) or "—"
        notes = "; ".join(t["notes"]) or "—"
        lines.append(
            f"| {t['label']} | {t['requested']} | {t['selected']} | "
            f"{_fmt_range(t['min_rating'], t['max_rating'])} | {t['quality']} | "
            f"{subs} | {t['filled']} | {notes} |\n"
        )
    lines.append(
        f"\nPart 1 total: **{report['part1']['count']}** "
        f"({_fmt_range(report['part1']['min_rating'], report['part1']['max_rating'])})\n\n"
    )

    lines.append("## Part 2 and Part 3\n\n")
    for key, label in (("part2", "Part 2 — mixed ladder"), ("part3", "Part 3 — shuffled test")):
        p = report[key]
        lines.append(
            f"- **{label}**: {p['count']} puzzles, {_fmt_range(p['min_rating'], p['max_rating'])}, "
            f"quality={p['quality']}, filled={p['filled']}\n"
        )
        top = list(p["themes"].items())[:12]
        lines.append(f"  - top themes: {', '.join(f'{k} {v}' for k, v in top)}\n")
    lines.append("\n")

    lines.append("## Notes\n\n")
    lines.append(
        "- The pool is a strict uniform 100k sample. High-rating tails may be thinner than the full DB.\n"
        "- Ratings are relaxed before counts are reduced, per project decision.\n"
        "- Lichess has no native overloading or stalemate tag; those tracks use the closest available motifs.\n"
    )

    AUDIT_MD.write_text("".join(lines), encoding="utf-8")

    # Console summary
    print("\nPart 1")
    print(f"{'Track':28} {'Req':>4} {'Sel':>4}  {'Range':>9}  {'Quality':>8}  Sub-buckets")
    for t in report["part1"]["tracks"]:
        subs = ", ".join(f"{k}={v}" for k, v in t["sub_buckets"].items()) or "-"
        print(
            f"{t['label'][:28]:28} {t['requested']:>4} {t['selected']:>4}  "
            f"{_fmt_range(t['min_rating'], t['max_rating']):>9}  {t['quality']:>8}  {subs}"
        )
    print(f"Part 1 total: {report['part1']['count']}")
    for key, label in (("part2", "Part 2"), ("part3", "Part 3")):
        p = report[key]
        print(
            f"{label}: {p['count']} puzzles, {_fmt_range(p['min_rating'], p['max_rating'])}, "
            f"quality={p['quality']}, filled={p['filled']}"
        )
    print(f"\nWrote {AUDIT_JSON}")
    print(f"Wrote {AUDIT_MD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
