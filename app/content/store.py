"""Load the curated packs once at startup and expose lookup helpers.

Admin Mode swaps are applied in memory from ``data/admin.json``. The pack JSON
files themselves are never rewritten, so the original curriculum can always be
restored and rebuilt.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from app import features
from app.domain import packs as pack_rules
from app.domain.game import orientation
from tactics.chess_utils import compute_tactical_annotations
from tactics.config import (
    MANIFEST_PATH,
    PACK_FILES,
    PART1_TRACKS,
    PHASE1_CHAPTERS_DIR,
    PHASE1_LEARN_FILE,
    PHASE1_PACK_FILES,
    PHASE_V_PACK_FILES,
    PREALIGNMENT_PACK_FILE,
    PV_HISTORIES_FILE,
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
    # Lesson examples as built (per chapter) and by id; the live ones, after
    # Admin swaps, are in learn_examples_by_id and chapter["examples"].
    learn_originals: dict[str, list[dict]] = field(default_factory=dict)
    learn_slots: dict[str, dict] = field(default_factory=dict)
    learn_examples_by_id: dict[str, dict] = field(default_factory=dict)
    pv_histories: dict[str, dict] = field(default_factory=dict)

    def load(self) -> "PackStore":
        self.packs.clear()
        self.originals.clear()
        self.by_id.clear()
        self.effective_by_id.clear()
        self.learn_chapters.clear()
        self.learn_by_track.clear()
        self.learn_originals.clear()
        self.learn_slots.clear()
        self.learn_examples_by_id.clear()
        self.pv_histories.clear()
        for key, path in PACK_FILES.items():
            if not path.exists():
                raise FileNotFoundError(
                    f"Missing pack {path}. Run: python -m scripts.build_packs"
                )
            self._read_pack(key, path)
        for key, path in PHASE1_PACK_FILES.items():
            if path.exists():
                self._read_pack(key, path)
        if PREALIGNMENT_PACK_FILE.exists() and features.enabled(features.PREALIGNMENT):
            self._read_pack(pack_rules.PRE, PREALIGNMENT_PACK_FILE)
        if features.enabled("visualize"):
            for key, path in PHASE_V_PACK_FILES.items():
                if path.exists():
                    self._read_pack(key, path)
            if PV_HISTORIES_FILE.exists():
                self.pv_histories = json.loads(PV_HISTORIES_FILE.read_text(encoding="utf-8"))
        if PHASE1_LEARN_FILE.exists():
            self._read_learn_chapters(
                json.loads(PHASE1_LEARN_FILE.read_text(encoding="utf-8"))
            )
        self.manifest = (
            json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            if MANIFEST_PATH.exists()
            else {}
        )
        self._apply_admin()
        return self

    def _read_pack(self, key: str, path: Path) -> None:
        payload = json.loads(path.read_text(encoding="utf-8"))
        entries = payload["puzzles"]
        for entry in entries:
            entry["pack"] = key
            entry["slot_id"] = entry["id"]
        self.originals[key] = entries
        self.packs[key] = payload

    def _read_learn_chapters(self, payload: dict) -> None:
        for chapter in payload.get("chapters", []):
            track = chapter["track"]
            chapter.setdefault("title", track)
            chapter.setdefault("tagline", "")
            chapter.setdefault("basic_theory", "")
            chapter.setdefault("checklist", [])
            chapter.setdefault("concepts", [])
            self._apply_chapter_override(chapter)
            for i, concept in enumerate(chapter["concepts"]):
                concept.setdefault("id", f"{track}_c{i + 1}")
                concept.setdefault("status", "draft")
            self.learn_chapters.append(chapter)
            self.learn_by_track[track] = chapter
            examples = chapter.get("examples", [])
            for example in examples:
                example["pack"] = pack_rules.LEARN
                example["slot_id"] = example["id"]
                self.learn_slots[example["id"]] = example
            self.learn_originals[track] = list(examples)

    @staticmethod
    def _apply_chapter_override(chapter: dict) -> None:
        """Layer the editable ``lesson.json`` of a chapter over the built pack."""
        path = PHASE1_CHAPTERS_DIR / chapter["track"] / "lesson.json"
        if not path.exists():
            return
        override = json.loads(path.read_text(encoding="utf-8"))
        for key in ("title", "tagline", "basic_theory", "checklist", "concepts"):
            if key in override:
                chapter[key] = override[key]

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
        self._apply_learn_swaps(swaps.get(pack_rules.LEARN, {}), reserved)

    def _apply_learn_swaps(self, swaps: dict[str, str], reserved: set[str]) -> None:
        """Rebuild each chapter's examples with Admin replacements applied."""
        taken = reserved | set(self.learn_slots)
        for chapter in self.learn_chapters:
            effective: list[dict] = []
            for slot in self.learn_originals.get(chapter["track"], []):
                new_id = swaps.get(slot["id"])
                replacement = (
                    admin_state.get_custom(new_id) or candidates.get(new_id)
                    if new_id
                    else None
                )
                if (
                    replacement is not None
                    and replacement["id"] not in taken
                    and replacement["id"] not in self.learn_examples_by_id
                ):
                    slot = self._learn_replacement(slot, replacement)
                effective.append(slot)
                self.learn_examples_by_id[slot["id"]] = slot
            chapter["examples"] = effective

    @staticmethod
    def _learn_replacement(slot: dict, replacement: dict) -> dict:
        """A lesson example built from ``replacement``, keeping the slot's position."""
        try:
            notes = compute_tactical_annotations(
                replacement["start_fen"], replacement["moves"]
            )
        except (ValueError, IndexError):  # e.g. a hand-written line the helper cannot annotate
            notes = {"arrows": [], "markers": [], "explanation": ""}
        return {
            "id": replacement["id"],
            "track": slot["track"],
            "example_index": slot["example_index"],
            "target_rating": slot.get("target_rating"),
            "rating": replacement["rating"],
            "fen": replacement["fen"],
            "start_fen": replacement["start_fen"],
            "orientation": orientation(replacement["start_fen"]),
            "moves": list(replacement["moves"]),
            "solver_moves": list(replacement["solver_moves"]),
            "themes": sorted(replacement.get("themes") or []),
            "game_url": replacement.get("game_url") or "",
            "arrows": notes["arrows"],
            "markers": notes["markers"],
            "explanation": notes["explanation"],
            "pack": pack_rules.LEARN,
            "slot_id": slot["id"],
            "swapped_from": slot["id"],
        }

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
        if pack in pack_rules.SET_PACKS:
            entries = sorted(
                entries, key=lambda p: (p.get("set_index", 0), p.get("set_position", 0))
            )
            if set_no is not None:
                entries = [p for p in entries if p.get("set_index") == set_no]
            return entries
        if pack in (pack_rules.P2_1, pack_rules.PV_0) and track and track != "all":
            entries = [p for p in entries if p.get("track") == track]
            return sorted(entries, key=lambda p: p.get("track_index", 0))
        field_name = pack_rules.ORDER_FIELD.get(pack)
        if field_name is None:
            return entries
        return sorted(entries, key=lambda p: p.get(field_name, 0))

    def pack_sets(self, pack: str) -> list[dict]:
        """Per-set summaries for set-based packs (omitting ratings when hidden)."""
        entries = self.ordered(pack) if pack in self.packs else []
        by_set: dict[int, list[dict]] = {}
        for entry in entries:
            by_set.setdefault(entry.get("set_index", 0), []).append(entry)
        hide_ratings = not pack_rules.shows_rating(pack)
        out: list[dict] = []
        for set_index in sorted(by_set):
            items = by_set[set_index]
            ratings = [p["rating"] for p in items]
            out.append(
                {
                    "set_index": set_index,
                    "count": len(items),
                    "min_rating": None if hide_ratings else min(ratings),
                    "max_rating": None if hide_ratings else max(ratings),
                }
            )
        return out

    def pre_sets(self) -> list[dict]:
        return self.pack_sets(pack_rules.PRE)

    def pack_totals(self) -> dict[str, int]:
        return {
            key: len(self.entries(key))
            for key in pack_rules.TRAINING_PACKS
            if key in self.packs
        }

    def phase1_totals(self) -> dict[str, int]:
        return {
            key: len(self.entries(key))
            for key in pack_rules.PHASE1_PACKS
            if key in self.packs
        }

    def track_meta(self) -> dict[str, dict]:
        tracks = self.manifest.get("report", {}).get("part1", {}).get("tracks", [])
        return {t["key"]: t for t in tracks}

    def phase1_chapters(self) -> list[dict]:
        return list(self.learn_chapters)

    def phase1_chapter(self, track: str) -> dict | None:
        return self.learn_by_track.get(track)

    def phase1_example(self, example_id: str) -> dict | None:
        return self.learn_examples_by_id.get(example_id)

    def live_entries(self):
        """Every puzzle a learner can currently meet: all packs plus lesson examples."""
        for pack in self.packs:
            yield from self.entries(pack)
        yield from self.learn_examples_by_id.values()

    def all_ids(self) -> set[str]:
        return set(self.by_id) | set(self.learn_slots) | set(self.learn_examples_by_id)

    def effective_ids(self) -> set[str]:
        return set(self.effective_by_id)

    def resolve(self, puzzle_id: str) -> tuple[str, dict | None, dict] | None:
        """Return ``(pack, effective, original_slot)`` for an id.

        ``effective`` is None when the puzzle has been swapped out but is still
        reachable through its original id (for review history). Lesson examples
        resolve with the pack id ``p0_learn``.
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
        live = self.learn_examples_by_id.get(puzzle_id)
        if live is not None:
            slot = self.learn_slots.get(live["slot_id"], live)
            return (pack_rules.LEARN, live, slot)
        slot = self.learn_slots.get(puzzle_id)
        if slot is not None:
            return (pack_rules.LEARN, None, slot)
        return None

    def slot_entry(self, pack: str, slot_id: str) -> dict | None:
        for entry in self.originals.get(pack, []):
            if entry["id"] == slot_id:
                return entry
        return None

    def track_labels(self) -> list[dict]:
        counts = Counter(p.get("track") for p in self.entries(pack_rules.P2_1))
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
