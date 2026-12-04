"""Load the curated packs once at startup and expose lookup helpers.

Admin Mode swaps are applied in memory from ``data/admin.json``. The pack JSON
files themselves are never rewritten, so the original curriculum can always be
restored and rebuilt.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field

from tactics.config import (
    MANIFEST_PATH,
    PACK_FILES,
    PART1_TRACKS,
    PHASE0_CHAPTERS_DIR,
    PHASE0_LEARN_FILE,
    PHASE0_PACK_FILES,
    PREALIGNMENT_PACK_FILE,
)

from . import admin_state, candidates

SLOT_FIELDS = (
    "track",
    "track_index",
    "curriculum_index",
    "ladder_index",
    "deck_index",
    "set_index",
    "set_position",
    "pre_index",
    "target_rating",
    "subtheme",
)


@dataclass
class PackStore:
    packs: dict[str, dict] = field(default_factory=dict)
    originals: dict[str, list[dict]] = field(default_factory=dict)
    by_id: dict[str, dict] = field(default_factory=dict)
    effective_by_id: dict[str, dict] = field(default_factory=dict)
    manifest: dict = field(default_factory=dict)
    learn_chapters: list[dict] = field(default_factory=list)
    learn_by_track: dict[str, dict] = field(default_factory=dict)
    learn_examples_by_id: dict[str, dict] = field(default_factory=dict)

    def load(self) -> "PackStore":
        self.packs.clear()
        self.originals.clear()
        self.by_id.clear()
        self.effective_by_id.clear()
        self.learn_chapters.clear()
        self.learn_by_track.clear()
        self.learn_examples_by_id.clear()
        for key, path in PACK_FILES.items():
            if not path.exists():
                raise FileNotFoundError(
                    f"Missing pack {path}. Run: python -m scripts.build_packs"
                )
            payload = json.loads(path.read_text(encoding="utf-8"))
            entries = payload["puzzles"]
            for entry in entries:
                entry["pack"] = key
                entry["slot_id"] = entry["id"]
            self.originals[key] = entries
            self.packs[key] = payload
        for key, path in PHASE0_PACK_FILES.items():
            if not path.exists():
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
            entries = payload["puzzles"]
            for entry in entries:
                entry["pack"] = key
                entry["slot_id"] = entry["id"]
            self.originals[key] = entries
            self.packs[key] = payload
        if PREALIGNMENT_PACK_FILE.exists():
            payload = json.loads(PREALIGNMENT_PACK_FILE.read_text(encoding="utf-8"))
            entries = payload["puzzles"]
            for entry in entries:
                entry["pack"] = "pre"
                entry["slot_id"] = entry["id"]
            self.originals["pre"] = entries
            self.packs["pre"] = payload
        if PHASE0_LEARN_FILE.exists():
            learn_payload = json.loads(PHASE0_LEARN_FILE.read_text(encoding="utf-8"))
            for ch in learn_payload.get("chapters", []):
                track = ch["track"]
                ch.setdefault("title", track)
                ch.setdefault("tagline", "")
                ch.setdefault("basic_theory", "")
                ch.setdefault("checklist", [])
                ch.setdefault("concepts", [])
                chapter_file = PHASE0_CHAPTERS_DIR / track / "lesson.json"
                if chapter_file.exists():
                    override = json.loads(chapter_file.read_text(encoding="utf-8"))
                    for field_name in ("title", "tagline", "basic_theory", "checklist"):
                        if field_name in override:
                            ch[field_name] = override[field_name]
                    if "concepts" in override:
                        ch["concepts"] = override["concepts"]
                for i, concept in enumerate(ch.get("concepts", [])):
                    concept.setdefault("id", f"{track}_c{i + 1}")
                    concept.setdefault("status", "draft")
                self.learn_chapters.append(ch)
                self.learn_by_track[track] = ch
                for ex in ch.get("examples", []):
                    ex["pack"] = "p0_learn"
                    self.learn_examples_by_id[ex["id"]] = ex
        self.manifest = (
            json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            if MANIFEST_PATH.exists()
            else {}
        )
        self._apply_admin()
        return self

    def _apply_admin(self) -> None:
        swaps = admin_state.all_swaps()
        reserved = {
            entry["id"]
            for entries in self.originals.values()
            for entry in entries
        }
        for key, originals in self.originals.items():
            pack_swaps = swaps.get(key, {})
            effective: list[dict] = []
            for entry in originals:
                # Original ids stay resolvable so review can still show a
                # puzzle after it has been swapped out.
                self.by_id[entry["id"]] = entry
                new_id = pack_swaps.get(entry["id"])
                replacement = (
                    admin_state.get_custom(new_id) or candidates.get(new_id)
                    if new_id
                    else None
                )
                if (
                    replacement is not None
                    and replacement["id"] not in reserved
                    and replacement["id"] not in self.by_id
                ):
                    swapped = self._replacement_entry(key, entry, replacement)
                    effective.append(swapped)
                    self.by_id[swapped["id"]] = swapped
                else:
                    effective.append(entry)
                    self.effective_by_id[entry["id"]] = entry
            self.packs[key]["puzzles"] = effective
            for entry in effective:
                self.effective_by_id[entry["id"]] = entry

    @staticmethod
    def _replacement_entry(pack: str, slot: dict, replacement: dict) -> dict:
        entry = {
            "id": replacement["id"],
            "fen": replacement["fen"],
            "start_fen": replacement["start_fen"],
            "moves": list(replacement["moves"]),
            "solver_moves": list(replacement["solver_moves"]),
            "rating": replacement["rating"],
            "rd": replacement.get("rd", 0),
            "popularity": replacement.get("popularity", 0),
            "plays": replacement.get("plays", 0),
            "themes": sorted(replacement.get("themes") or []),
            "game_url": replacement.get("game_url") or "",
            "opening_tags": list(replacement.get("opening_tags") or []),
            "pack": pack,
            "slot_id": slot["id"],
            "swapped_from": slot["id"],
        }
        for field_name in SLOT_FIELDS:
            if field_name in slot:
                entry[field_name] = slot[field_name]
        return entry

    def get(self, puzzle_id: str) -> dict | None:
        return self.by_id.get(puzzle_id)

    def entries(self, pack: str) -> list[dict]:
        return self.packs[pack]["puzzles"]

    def meta(self, pack: str) -> dict:
        return self.packs[pack]["meta"]

    def ordered(
        self, pack: str, track: str | None = None, set_no: int | None = None
    ) -> list[dict]:
        entries = self.entries(pack)
        if pack == "p1":
            if track and track != "all":
                entries = [p for p in entries if p.get("track") == track]
                entries = sorted(entries, key=lambda p: p.get("track_index", 0))
            else:
                entries = sorted(entries, key=lambda p: p.get("curriculum_index", 0))
        elif pack in ("p2", "p0_tagged"):
            entries = sorted(entries, key=lambda p: p.get("ladder_index", 0))
        elif pack in ("p3", "p0_mixed"):
            entries = sorted(entries, key=lambda p: p.get("deck_index", 0))
        elif pack == "pre":
            entries = sorted(
                entries,
                key=lambda p: (p.get("set_index", 0), p.get("set_position", 0)),
            )
            if set_no is not None:
                entries = [p for p in entries if p.get("set_index") == set_no]
        return entries

    def pre_sets(self) -> list[dict]:
        """Per-set metadata for the Pre-alignment hub."""
        entries = self.entries("pre")
        out: list[dict] = []
        for set_index in sorted({p.get("set_index", 0) for p in entries}):
            items = [p for p in entries if p.get("set_index") == set_index]
            ratings = [p["rating"] for p in items]
            out.append(
                {
                    "set_index": set_index,
                    "count": len(items),
                    "min_rating": min(ratings) if ratings else 0,
                    "max_rating": max(ratings) if ratings else 0,
                }
            )
        return out

    def phase0_chapters(self) -> list[dict]:
        return list(self.learn_chapters)

    def phase0_chapter(self, track: str) -> dict | None:
        return self.learn_by_track.get(track)

    def phase0_example(self, example_id: str) -> dict | None:
        return self.learn_examples_by_id.get(example_id)

    def all_ids(self) -> set[str]:
        return set(self.by_id)

    def effective_ids(self) -> set[str]:
        return set(self.effective_by_id)

    def resolve(self, puzzle_id: str) -> tuple[str, dict | None, dict] | None:
        """Return ``(pack, effective, original_slot)`` for an id.

        ``effective`` is None when the puzzle has been swapped out but is still
        reachable through its original id (for review history).
        """
        effective = self.effective_by_id.get(puzzle_id)
        if effective is not None:
            pack = effective["pack"]
            slot_id = effective.get("slot_id", effective["id"])
            original = self.slot_entry(pack, slot_id)
            return (pack, effective, original or effective)
        original = self.by_id.get(puzzle_id)
        if original is not None:
            return (original["pack"], None, original)
        return None

    def slot_entry(self, pack: str, slot_id: str) -> dict | None:
        for entry in self.originals.get(pack, []):
            if entry["id"] == slot_id:
                return entry
        return None

    def track_labels(self) -> list[dict]:
        counts = Counter(p.get("track") for p in self.entries("p1"))
        out = [
            {"key": t.key, "label": t.label, "count": t.count, "present": counts.get(t.key, 0)}
            for t in PART1_TRACKS
        ]
        if counts.get("extra"):
            out.append(
                {
                    "key": "extra",
                    "label": "Extra tactics",
                    "count": counts["extra"],
                    "present": counts["extra"],
                }
            )
        return out


store = PackStore()
