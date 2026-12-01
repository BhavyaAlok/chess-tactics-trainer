"""Build Phase 0 packs (13 learn chapters, 50 tagged check, 100 untagged test)."""
from __future__ import annotations

from tactics.phase0 import build_phase0_packs


def main() -> None:
    report = build_phase0_packs()
    print(
        f"Phase 0 built: {report['learn_chapters']} chapters "
        f"({report['learn_examples']} examples), "
        f"{report['tagged_count']} tagged ({report['tagged_range'][0]}-{report['tagged_range'][1]}), "
        f"{report['mixed_count']} mixed ({report['mixed_range'][0]}-{report['mixed_range'][1]})."
    )


if __name__ == "__main__":
    main()
