"""Extract the six plies ending at each Learning example's solving position."""
import argparse
import json
from pathlib import Path

from tactics.config import DATA_DIR, PHASE1_LEARN_FILE
from tactics.visualize import extract_history, fetch_games_ndjson, reference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=Path, help="Reuse a Lichess NDJSON export")
    args = parser.parse_args()
    chapters = json.loads(PHASE1_LEARN_FILE.read_text(encoding="utf-8"))["chapters"]
    examples = [e for chapter in chapters for e in chapter["examples"]]
    if args.games:
        raw = args.games.read_bytes()
        games = {g["id"]: g for g in map(json.loads, filter(bytes.strip, raw.splitlines()))}
    else:
        games = fetch_games_ndjson([reference(e)[0] for e in examples])
    pack = {e["id"]: extract_history(e, games[reference(e)[0]]) for e in examples}
    (DATA_DIR / "visualize.json").write_text(json.dumps(pack, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(pack)} histories")


if __name__ == "__main__":
    main()
