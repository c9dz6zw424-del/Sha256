"""Fetch a small Arabic FLEURS sample for a local training benchmark (CC BY 4.0)."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import urlopen


def prepare(output):
    output.mkdir(parents=True, exist_ok=False)
    query = urlencode({"dataset": "google/fleurs", "config": "ar_eg",
                       "split": "validation", "offset": 0, "length": 24})
    with urlopen(f"https://datasets-server.huggingface.co/rows?{query}", timeout=40) as response:
        rows = json.load(response)["rows"]

    def fetch(entry):
        index = entry["row_idx"]
        row = entry["row"]
        filename = f"{index}.wav"
        with TemporaryDirectory() as temporary:
            source = Path(temporary) / "source"
            with urlopen(row["audio"][0]["src"], timeout=60) as response:
                source.write_bytes(response.read())
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(source), "-ac", "1",
                            "-ar", "16000", "-c:a", "pcm_s16le", str(output / filename)], check=True)
        return {"audio": filename, "text": row["raw_transcription"], "task": "narration",
                "split": "validation" if index % 4 == 0 else "train", "source_row": index}

    selected = [entry for entry in rows if 1 <= entry["row"]["num_samples"] / 16000 <= 12]
    with ThreadPoolExecutor(max_workers=6) as pool:
        corpus = list(pool.map(fetch, selected))
    reference = next(row for row in corpus if row["split"] == "train")
    (output / "reference-name").write_text(reference["audio"] + "\n")
    (output / "adaptation.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in corpus if row != reference),
        encoding="utf-8",
    )
    print(f"Prepared {len(corpus) - 1} adaptation samples and a separate reference")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    prepare(parser.parse_args().output)
