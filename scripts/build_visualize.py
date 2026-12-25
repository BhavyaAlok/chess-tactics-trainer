"""Extract the six plies ending at each Learning example's solving position."""
import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen

from tactics.config import ROOT
from tactics.visualize import extract_history, reference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=Path, help="Reuse a Lichess NDJSON export")
    args = parser.parse_args()
    data = ROOT / "data"
    chapters = json.loads((data / "packs/phase1_learn.json").read_text(encoding="utf-8"))["chapters"]
    examples = [e for chapter in chapters for e in chapter["examples"]]
    if args.games:
        raw = args.games.read_bytes()
    else:
        ids = dict.fromkeys(reference(e)[0] for e in examples)
        request = Request("https://lichess.org/api/games/export/_ids",
                          data=",".join(ids).encode("ascii"),
                          headers={"Accept": "application/x-ndjson", "Content-Type": "text/plain"})
        with urlopen(request, timeout=90) as response:
            raw = response.read()
    games = {g["id"]: g for g in map(json.loads, filter(bytes.strip, raw.splitlines()))}
    pack = {e["id"]: extract_history(e, games[reference(e)[0]]) for e in examples}
    (data / "visualize.json").write_text(json.dumps(pack, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(pack)} histories")


if __name__ == "__main__":
    main()
