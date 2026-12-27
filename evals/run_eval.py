import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
gold=json.loads((ROOT/"data/gold_set_20.json").read_text())
print(f"Gold set loaded: {len(gold)} claims")
print("This harness compares generated predictions with gold_set_20.json once extraction and adjudication are run.")
print("Metrics planned: decision accuracy, payable amount MAE, field-level exact match/F1.")
