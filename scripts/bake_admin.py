"""Bake local Admin swaps, custom FEN puzzles, and notes into committed pack JSONs."""
from __future__ import annotations

from tactics.bake_admin import bake_admin_to_packs


def main() -> None:
    summary = bake_admin_to_packs()
    if not summary["files"]:
        print("Nothing to bake (no pending Admin swaps or notes).")
        return
    print(
        f"Baked {summary['swaps']} swap(s) and {summary['notes']} note(s) "
        f"into: {', '.join(summary['files'])}"
    )


if __name__ == "__main__":
    main()
