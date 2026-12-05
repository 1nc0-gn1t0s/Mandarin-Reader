"""Run Azure scoring AND pitch comparison for every recording in tests/labels.csv.

tests/labels.csv columns:
    file,text,note,pair,kind,error_syllable
    kind is ok or bad; each pair id needs one ok row and one bad row;
    error_syllable is the 0-based index of the syllable that is wrong in the bad recording.

Run from the project root (venv active, VPN on):
    python scripts/run_all.py
    python scripts/run_all.py --only s03        # just one pair
    python scripts/run_all.py --force           # call Azure again even if results/<file>.json exists

Output:
    results/<file>.json        raw Azure answers (reused next time, so Azure credit is not spent twice)
    results/plots/<pair>.png   pitch comparison for each pair
    results/summary.csv        one row per recording
"""
import argparse
import csv
import json
from pathlib import Path

import azure_test as az          # same folder: scripts/azure_test.py
import pitch_compare as pc       # same folder: scripts/pitch_compare.py

LABELS = Path("tests/labels.csv")
PLOTS = Path("results/plots")


def get_azure(name: str, text: str, force: bool):
    path = pc.RESULTS_DIR / f"{name}.json"
    if path.exists() and not force:
        return json.loads(path.read_text(encoding="utf-8")), False
    wav = az.to_16k_mono(az.AUDIO_DIR / name)
    _, data = az.assess(wav, text)
    if not data:
        return None, True
    pc.RESULTS_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data, True


def azure_summary(data, syllable_index: int):
    """Overall accuracy, accuracy of the chosen syllable, recognised text."""
    best = data["NBest"][0]
    overall = best.get("PronunciationAssessment", {}).get("AccuracyScore")
    scores = []
    for w in best.get("Words", []):
        syllables = w.get("Syllables")
        if syllables:
            scores += [s.get("PronunciationAssessment", {}).get("AccuracyScore") for s in syllables]
        else:  # no syllable level: use the word score for each of its characters
            scores += [w.get("PronunciationAssessment", {}).get("AccuracyScore")] * len(w["Word"])
    target = scores[syllable_index] if syllable_index < len(scores) else None
    return overall, target, data.get("DisplayText", "")


def fmt(x):
    return "-" if x is None else f"{x:.1f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="run only this pair id")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    with open(LABELS, encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if not args.only or r["pair"] == args.only]

    # 1) Azure for every recording
    azure = {}
    for r in rows:
        try:
            data, called = get_azure(r["file"], r["text"], args.force)
            azure[r["file"]] = data
            print(f"[azure] {r['file']}: {'called Azure' if called else 'cached'}"
                  f"{'' if data else ' - nothing recognised'}")
        except Exception as e:  # keep going with the other files
            print(f"[azure] {r['file']}: FAILED ({type(e).__name__}: {e})")

    # 2) pitch plots per pair
    pairs = {}
    for r in rows:
        pairs.setdefault(r["pair"], {})[r["kind"]] = r

    summary, features = [], {}
    print()
    for pid, pair in sorted(pairs.items()):
        if "ok" not in pair or "bad" not in pair:
            print(f"[{pid}] needs one ok row and one bad row - skipped")
            continue
        ok, bad = pair["ok"], pair["bad"]
        idx = int(bad["error_syllable"])
        if not azure.get(ok["file"]) or not azure.get(bad["file"]):
            print(f"[{pid}] missing Azure data - skipped")
            continue
        try:
            feats = pc.compare(ok["file"], bad["file"], idx, PLOTS / f"{pid}.png", verbose=False)
        except Exception as e:
            print(f"[{pid}] plot FAILED ({type(e).__name__}: {e})")
            continue
        features.update(feats)

        res = {}
        for r in (ok, bad):
            overall, target, recognized = azure_summary(azure[r["file"]], idx)
            res[r["kind"]] = target
            f = feats[r["file"]]
            summary.append({
                "pair": pid, "kind": r["kind"], "file": r["file"], "note": r["note"],
                "overall": overall, "target_char": r["text"][idx], "target_azure": target,
                "f0_slope": f["slope"], "f0_height": f["height"], "recognized": recognized,
            })
        fo, fb = feats[ok["file"]], feats[bad["file"]]
        delta = None if None in (res["ok"], res["bad"]) else res["ok"] - res["bad"]
        print(f"[{pid}] {ok['text']}  target {ok['text'][idx]} | "
              f"Azure ok {fmt(res['ok'])} vs bad {fmt(res['bad'])} (diff {fmt(delta)}) | "
              f"F0 slope ok {fmt(fo['slope'])} vs bad {fmt(fb['slope'])} | "
              f"{bad['note']}")

    if summary:
        out = pc.RESULTS_DIR / "summary.csv"
        with open(out, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
            w.writeheader()
            w.writerows(summary)
        print(f"\nSaved {out} and plots in {PLOTS}")


if __name__ == "__main__":
    main()
