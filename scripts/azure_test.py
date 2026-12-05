"""Send labeled recordings to Azure Pronunciation Assessment and save the results.

Setup:
    pip install azure-cognitiveservices-speech python-dotenv
    .env  ->  AZURE_SPEECH_KEY=...   AZURE_SPEECH_REGION=centralindia

Put your recordings in  tests/audio/  and describe them in  tests/labels.csv:
    file,text,note
    ni_hao_ok.wav,你好,correct
    ni_hao_bad.wav,你好,tone error: ni2 instead of ni3

Run from the project root:
    python scripts/azure_test.py

Output: results/results.csv (one row per file) and results/<file>.json (raw Azure response).
"""
import csv
import json
import os
import subprocess
import tempfile
from pathlib import Path

import azure.cognitiveservices.speech as speechsdk
from dotenv import load_dotenv

load_dotenv()
KEY = os.environ["AZURE_SPEECH_KEY"]
REGION = os.environ["AZURE_SPEECH_REGION"]

AUDIO_DIR = Path("tests/audio")
LABELS = Path("tests/labels.csv")
OUT_DIR = Path("results")


def to_16k_mono(path: Path) -> Path:
    """Azure works best with 16 kHz mono WAV; the browser records at 48 kHz."""
    out = Path(tempfile.mkdtemp()) / "audio16k.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(path),
         "-ar", "16000", "-ac", "1", str(out)],
        check=True,
    )
    return out


def assess(wav: Path, reference_text: str):
    cfg = speechsdk.SpeechConfig(subscription=KEY, region=REGION)
    audio = speechsdk.audio.AudioConfig(filename=str(wav))
    pa = speechsdk.PronunciationAssessmentConfig(
        reference_text=reference_text,
        grading_system=speechsdk.PronunciationAssessmentGradingSystem.HundredMark,
        granularity=speechsdk.PronunciationAssessmentGranularity.Phoneme,
        enable_miscue=True,
    )
    recognizer = speechsdk.SpeechRecognizer(
        speech_config=cfg, language="zh-CN", audio_config=audio
    )
    pa.nbest_phoneme_count = 5
    pa.phoneme_alphabet = "SAPI"
    pa.apply_to(recognizer)
    result = recognizer.recognize_once()  # fine for short phrases (< ~30 s)
    raw = result.properties.get(speechsdk.PropertyId.SpeechServiceResponse_JsonResult)
    return result, (json.loads(raw) if raw else None)


def main():
    OUT_DIR.mkdir(exist_ok=True)
    rows = []
    with open(LABELS, encoding="utf-8") as f:
        for item in csv.DictReader(f):
            wav = to_16k_mono(AUDIO_DIR / item["file"])
            result, data = assess(wav, item["text"])
            (OUT_DIR / f"{item['file']}.json").write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            overall, words = None, ""
            if data and data.get("NBest"):
                best = data["NBest"][0]
                overall = best.get("PronunciationAssessment", {}).get("AccuracyScore")
                words = " ".join(
                    f"{w['Word']}:{w.get('PronunciationAssessment', {}).get('AccuracyScore')}"
                    for w in best.get("Words", [])
                )
            rows.append({
                "file": item["file"],
                "note": item["note"],
                "reason": str(result.reason),
                "recognized": result.text,
                "accuracy": overall,
                "per_word": words,
            })
            print(item["file"], "|", item["note"], "|", overall, "|", words)

    with open(OUT_DIR / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
