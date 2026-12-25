"""Shared configuration for the dataset pipeline and the app."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
WORK_DIR = DATA_DIR / "work"
PACK_DIR = DATA_DIR / "packs"
FIXTURE_DIR = DATA_DIR / "fixtures"
# CTART_PROGRESS_DB / CTART_ADMIN_STATE let a server run against throwaway
# state (used by the end-to-end tests) without touching the real files.
PROGRESS_DB = Path(os.environ.get("CTART_PROGRESS_DB") or DATA_DIR / "progress.db")
CANDIDATES_DB = DATA_DIR / "candidates.db"
CANDIDATES_META_PATH = DATA_DIR / "candidates.meta.json"
ADMIN_PATH = Path(os.environ.get("CTART_ADMIN_STATE") or DATA_DIR / "admin.json")

SOURCE_URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
SOURCE_PATH = RAW_DIR / "lichess_db_puzzle.csv.zst"
# The primary host throttles to ~30 KB/s. Lichess publishes the same CC0 data
# (updated monthly) as Parquet shards on Hugging Face, used by the build here.
HF_DATASET = "Lichess/chess-puzzles"
HF_DIR = RAW_DIR / "hf"
HF_SHARDS = (
    "train-00000-of-00003.parquet",
    "train-00001-of-00003.parquet",
    "train-00002-of-00003.parquet",
)
SAMPLE_PATH = WORK_DIR / "sample100k.csv"
SAMPLE_META_PATH = WORK_DIR / "sample100k.meta.json"
AUDIT_JSON = WORK_DIR / "audit.json"
AUDIT_MD = WORK_DIR / "audit.md"

SAMPLE_SIZE = 100_000
SAMPLE_SEED = 20261130
BUILD_SEED = 20261130

# Replacement pool for Admin Mode. Kept separate from the curated packs so a
# larger pool never changes the puzzles already in the curriculum.
CANDIDATE_TARGET = 400_000
CANDIDATE_SEED = 20261130 + 11

SCHEMA_VERSION = 1

# Global safety bounds. Nothing outside these is ever used.
MIN_RATING = 800
MAX_RATING = 2800
MIN_SOLVER_MOVES = 1
MAX_ANY_SOLVER_MOVES = 6


@dataclass(frozen=True)
class Quality:
    min_popularity: int
    min_plays: int
    max_rd: int


STRICT_QUALITY = Quality(min_popularity=70, min_plays=50, max_rd=100)
RELAXED_QUALITY = Quality(min_popularity=50, min_plays=30, max_rd=130)
FLOOR_QUALITY = Quality(min_popularity=30, min_plays=10, max_rd=200)

PART1_MAX_SOLVER_MOVES = 3
PART2_MAX_SOLVER_MOVES = 5
PART3_MAX_SOLVER_MOVES = 6


@dataclass(frozen=True)
class SubBucket:
    key: str
    label: str
    count: int
    themes: tuple[str, ...]
    match: str = "any"  # "any" | "all"
    filter: str | None = None
    prefer: tuple[str, ...] = ()


@dataclass(frozen=True)
class Track:
    key: str
    label: str
    count: int
    themes: tuple[str, ...]
    match: str = "any"
    lo: int = 1200
    hi: int = 2300
    priority: int = 0
    sub_buckets: tuple[SubBucket, ...] = ()
    prefer: tuple[str, ...] = ()
    note: str = ""


PART1_CURVE_POINTS: tuple[tuple[float, float], ...] = (
    (0.00, 0.00),
    (0.20, 400.0 / 1100.0),   # 1200-1600: ~20% (10 per 50)
    (0.40, 700.0 / 1100.0),   # 1600-1900: ~20% (10 per 50)
    (0.70, 900.0 / 1100.0),   # 1900-2100: ~30% (15 per 50)
    (1.00, 1.00),             # 2100-2300: ~30% (15 per 50)
)


# Listed in the exact curriculum order shown in the UI.
# `priority` controls allocation order during pack building so scarce themes
# are picked before abundant ones can consume their candidates.
PART1_TRACKS: tuple[Track, ...] = (
    Track(
        key="mate_in_1",
        label="Mate in 1",
        count=50,
        themes=("mateIn1",),
        match="all",
        priority=1,
    ),
    Track(
        key="mate_in_2",
        label="Mate in 2",
        count=150,
        themes=("mateIn2",),
        match="all",
        priority=11,
    ),
    Track(
        key="fork",
        label="Double attack / fork",
        count=150,
        themes=("fork",),
        match="all",
        priority=12,
    ),
    Track(
        key="pin_skewer_xray",
        label="Pin / Skewer / X-ray",
        count=100,
        themes=("pin", "skewer", "xRayAttack"),
        match="any",
        priority=5,
        sub_buckets=(
            SubBucket(
                key="pin",
                label="Pin",
                count=38,
                themes=("pin",),
                match="all",
            ),
            SubBucket(
                key="skewer",
                label="Skewer",
                count=37,
                themes=("skewer",),
                match="all",
            ),
            SubBucket(
                key="xray_attack",
                label="X-ray attack",
                count=25,
                themes=("xRayAttack",),
                match="all",
            ),
        ),
    ),
    Track(
        key="discovered",
        label="Discovered attack / check",
        count=50,
        themes=("discoveredCheck", "discoveredAttack", "doubleCheck"),
        match="any",
        priority=9,
        sub_buckets=(
            SubBucket(
                key="discovered_check",
                label="Discovered check",
                count=25,
                themes=("discoveredCheck", "doubleCheck"),
            ),
            SubBucket(
                key="discovered_attack",
                label="Discovered attack",
                count=25,
                themes=("discoveredAttack",),
            ),
        ),
    ),
    Track(
        key="deflection",
        label="Deflection / Attraction / Removal of defence",
        count=150,
        themes=("deflection", "attraction", "capturingDefender"),
        match="any",
        priority=8,
        sub_buckets=(
            SubBucket(
                key="deflection",
                label="Deflection",
                count=50,
                themes=("deflection",),
                match="all",
            ),
            SubBucket(
                key="attraction",
                label="Attraction",
                count=50,
                themes=("attraction",),
                match="all",
            ),
            SubBucket(
                key="remove_defender",
                label="Removal of defence",
                count=50,
                themes=("capturingDefender",),
                match="all",
            ),
        ),
    ),
    Track(
        key="trapped_piece",
        label="Trapped piece",
        count=25,
        themes=("trappedPiece",),
        match="all",
        priority=6,
    ),
    Track(
        key="zwischenzug",
        label="Zwischenzug",
        count=25,
        themes=("intermezzo",),
        match="all",
        priority=4,
    ),
    Track(
        key="clearance_interference",
        label="Clearance / Interference",
        count=50,
        themes=("clearance", "interference"),
        match="any",
        lo=1500,
        hi=2450,
        priority=2,
        sub_buckets=(
            SubBucket(
                key="clearance",
                label="Clearance",
                count=25,
                themes=("clearance",),
                match="all",
            ),
            SubBucket(
                key="interference",
                label="Interference",
                count=25,
                themes=("interference",),
                match="all",
            ),
        ),
    ),
    Track(
        key="sacrifice",
        label="Sacrifices (Fun)",
        count=50,
        themes=("sacrifice",),
        match="all",
        priority=10,
    ),
    Track(
        key="attacking",
        label="Attacking the king",
        count=100,
        themes=(
            "kingsideAttack",
            "queensideAttack",
            "attackingF2F7",
            "exposedKing",
        ),
        match="any",
        priority=13,
        sub_buckets=(
            SubBucket(
                key="f_sac",
                label="f7 / f2 sacrifice",
                count=20,
                themes=(
                    "attackingF2F7",
                    "kingsideAttack",
                    "exposedKing",
                    "sacrifice",
                ),
                filter="f_sac",
            ),
            SubBucket(
                key="g_h_sac",
                label="g7 / h7 sacrifice",
                count=20,
                themes=(
                    "attackingF2F7",
                    "kingsideAttack",
                    "exposedKing",
                    "sacrifice",
                ),
                filter="g_h_sac",
            ),
            SubBucket(
                key="king_cover",
                label="Kingside attack",
                count=20,
                themes=("kingsideAttack", "sacrifice"),
                match="all",
            ),
            SubBucket(
                key="queenside_attack",
                label="Queenside attack",
                count=20,
                themes=("queensideAttack",),
                match="all",
            ),
            SubBucket(
                key="exposed_king",
                label="Exposed king",
                count=20,
                themes=("exposedKing",),
                match="all",
            ),
        ),
    ),
    Track(
        key="defensive",
        label="Defensive",
        count=50,
        themes=("defensiveMove", "equality"),
        match="any",
        priority=7,
        sub_buckets=(
            SubBucket(
                key="draw_trick",
                label="Stalemate / drawing trick",
                count=25,
                themes=("defensiveMove", "equality"),
                filter="draw",
            ),
            SubBucket(
                key="defensive_move",
                label="Defensive move",
                count=25,
                themes=("defensiveMove", "equality"),
            ),
        ),
    ),
    Track(
        key="zugzwang_quiet",
        label="Zugzwang / Quiet moves",
        count=50,
        themes=("zugzwang", "quietMove"),
        match="any",
        priority=3,
        sub_buckets=(
            SubBucket(
                key="zugzwang",
                label="Zugzwang",
                count=25,
                themes=("zugzwang",),
                match="all",
            ),
            SubBucket(
                key="quiet_move",
                label="Quiet move",
                count=25,
                themes=("quietMove",),
                match="all",
            ),
        ),
    ),
)

PART1_TRACK_BY_KEY = {t.key: t for t in PART1_TRACKS}
PART1_TOTAL = sum(t.count for t in PART1_TRACKS)
assert PART1_TOTAL == 1000, PART1_TOTAL

PART2_COUNT = 1101
PART2_LO = 1500
PART2_HI = 2400

PART3_COUNT = 1101
PART3_LO = 1700
PART3_HI = 2700

# Tactical themes used for the uncategorised ladder and test.
TACTICAL_THEMES: frozenset[str] = frozenset(
    {
        "advancedPawn",
        "anastasiaMate",
        "arabianMate",
        "attackingF2F7",
        "attraction",
        "backRankMate",
        "balestraMate",
        "blindSwineMate",
        "bodenMate",
        "capturingDefender",
        "castling",
        "clearance",
        "collinearMove",
        "cornerMate",
        "defensiveMove",
        "deflection",
        "discoveredAttack",
        "discoveredCheck",
        "doubleBishopMate",
        "doubleCheck",
        "dovetailMate",
        "enPassant",
        "epauletteMate",
        "equality",
        "exposedKing",
        "fork",
        "hangingPiece",
        "hookMate",
        "interference",
        "intermezzo",
        "killBoxMate",
        "kingsideAttack",
        "mate",
        "mateIn1",
        "mateIn2",
        "mateIn3",
        "mateIn4",
        "mateIn5",
        "morphysMate",
        "oneMove",
        "operaMate",
        "pillsburysMate",
        "pin",
        "promotion",
        "queensideAttack",
        "quietMove",
        "sacrifice",
        "skewer",
        "smotheredMate",
        "swallowstailMate",
        "trappedPiece",
        "triangleMate",
        "underPromotion",
        "vukovicMate",
        "xRayAttack",
        "zugzwang",
        # evaluation-ish tags still imply a tactic
        "advantage",
        "crushing",
        "mate",
        "short",
        "long",
        "veryLong",
    }
)

# Themes that indicate a king attack; used by the custom attacking track.
ATTACKING_THEMES = frozenset(
    {
        "attackingF2F7",
        "kingsideAttack",
        "queensideAttack",
        "exposedKing",
        "sacrifice",
        "mate",
        "mateIn2",
        "mateIn3",
        "mateIn4",
        "mateIn5",
    }
)

PACK_FILES = {
    "p2_1": PACK_DIR / "phase2_1.json",
    "p3_1": PACK_DIR / "phase3_1.json",
    "p3_2": PACK_DIR / "phase3_2.json",
    "p3_3": PACK_DIR / "phase3_3.json",
}

PHASE1_LEARN_FILE = PACK_DIR / "phase1_learn.json"
PHASE1_CHAPTERS_DIR = DATA_DIR / "phase1" / "chapters"
PHASE1_PACK_FILES = {
    "p1_tagged": PACK_DIR / "phase1_tagged.json",
    "p1_mixed": PACK_DIR / "phase1_mixed.json",
}

# Pre-alignment: 10 rated, timed sets of 6 puzzles. Ratings follow a normal
# distribution across the 800–3000 band and the selection covers all 13 motifs
# plus their expanded subtags (pin, skewer, f7/h7 sacrifices, and so on).
PREALIGNMENT_PACK_FILE = PACK_DIR / "prealignment.json"
PREALIGNMENT_SETS = 10
PREALIGNMENT_SET_SIZE = 6
PREALIGNMENT_COUNT = PREALIGNMENT_SETS * PREALIGNMENT_SET_SIZE
PREALIGNMENT_SEED = 20261204
PREALIGNMENT_RATING_LO = 800
PREALIGNMENT_RATING_HI = 3000
PREALIGNMENT_MEAN = 1900
PREALIGNMENT_SD = 420
PREALIGNMENT_MAX_SOLVER_MOVES = 3
PREALIGNMENT_TIME_LIMIT = 600  # seconds per puzzle (10:00 × 6 = 1 hour per set)

# Phase V (Visualize): V.0 trial (first 10 themes × 5, 1000–1500, unrated) and
# V.1 elementary sets (9 bands × 4 sets × 9 = 324, 1200–2100, unrated).
PHASE_V_SEED = 20261225
PV_0_FILE = PACK_DIR / "phase_v_0.json"
PV_1_FILE = PACK_DIR / "phase_v_1.json"
PHASE_V_PACK_FILES = {
    "pv_0": PV_0_FILE,
    "pv_1": PV_1_FILE,
}
PV_HISTORIES_FILE = DATA_DIR / "visualize_phase_v.json"
PV_0_TRACKS = tuple(t.key for t in PART1_TRACKS[:10])
PV_0_RATING_LO = 1000
PV_0_RATING_HI = 1500
PV_0_PLIES = (1, 1, 2, 2, 3)
PV_1_BANDS = tuple((lo, lo + 100) for lo in range(1200, 2100, 100))
PV_1_SETS_PER_BAND = 4
PV_1_SET_SIZE = 9
PV_1_PLIES = (1, 1, 2, 2, 3, 4, 5, 6, 7)

MANIFEST_PATH = PACK_DIR / "manifest.json"
