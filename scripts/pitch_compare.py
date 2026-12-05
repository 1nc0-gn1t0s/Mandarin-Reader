"""Compare the pitch contour of one syllable in two recordings.

Uses the syllable timings Azure returned (results/<file>.json) to cut the same
syllable out of both recordings and draws their pitch curves.

Setup:
    pip install praat-parselmouth matplotlib numpy

Run from the project root (audio in tests/audio/, JSON in results/):
    python scripts/pitch_compare.py jintian_ok.m4a jintian_bad.m4a --syllable 0

--syllable is the 0-based index of the syllable in the sentence (今=0, 天=1, ...).
Output: results/pitch_compare.png  (add --show to open a window too)
run_all.py imports compare() from here.
"""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import matplotlib
import numpy as np

AUDIO_DIR = Path("tests/audio")
RESULTS_DIR = Path("results")
TICKS_PER_SECOND = 1e7  # Azure offsets are 100-ns ticks


def load_wav(name: str) -> Path:
    src = AUDIO_DIR / name
    if src.suffix.lower() == ".wav":
        return src
    out = Path(tempfile.mkdtemp()) / "audio.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
         "-ar", "16000", "-ac", "1", str(out)],
        check=True,
    )
    return out


def get_syllables(name: str):
    """Return [(label, start_sec, end_sec), ...] and whether we had to guess boundaries."""
    data = json.loads((RESULTS_DIR / f"{name}.json").read_text(encoding="utf-8"))
    best = data["NBest"][0]
    segs, guessed = [], False
    for w in best["Words"]:
        syllables = w.get("Syllables")
        if syllables:
            chars = list(w["Word"])
            for i, s in enumerate(syllables):
                # For Chinese Azure may return an empty "Syllable" text: use the character instead
                label = s.get("Syllable") or (chars[i] if len(chars) == len(syllables) else "?")
                start = s["Offset"] / TICKS_PER_SECOND
                segs.append((label, start, start + s["Duration"] / TICKS_PER_SECOND))
        else:
            # No syllable info: split the word evenly between its characters (rough!)
            guessed = True
            chars = list(w["Word"])
            start = w["Offset"] / TICKS_PER_SECOND
            dur = w["Duration"] / TICKS_PER_SECOND
            for i, ch in enumerate(chars):
                segs.append((ch, start + dur * i / len(chars), start + dur * (i + 1) / len(chars)))
    return segs, guessed


def pitch_track(wav: Path):
    import parselmouth

    snd = parselmouth.Sound(str(wav))
    pitch = snd.to_pitch_ac(time_step=0.01, pitch_floor=100, pitch_ceiling=450,
                            octave_jump_cost=0.7)
    t = pitch.xs()
    f = pitch.selected_array["frequency"].astype(float)
    f[f <= 0] = np.nan  # unvoiced frames
    semitones = 12 * np.log2(f / np.nanmedian(f))  # relative to this recording's median
    return t, semitones, snd.duration


def syllable_features(t, st, a, b):
    """Rough numbers describing one syllable's contour (semitones vs. utterance median).
    slope  = late part minus early part (about 0 -> level, > 0 rising, < 0 falling)
    height = median level of the middle of the syllable
    """
    length = b - a

    def med(lo, hi):
        mask = (t >= a + lo * length) & (t <= a + hi * length)
        v = st[mask]
        v = v[np.isfinite(v)]
        return float(np.median(v)) if len(v) >= 2 else None

    early, late, mid = med(0.15, 0.40), med(0.60, 0.85), med(0.15, 0.85)
    slope = None if early is None or late is None else late - early
    return {"slope": slope, "height": mid, "duration": length}


def compare(good: str, other: str, syllable: int, out: Path, show: bool = False,
            verbose: bool = True):
    """Draw both recordings and the chosen syllable overlaid. Returns {file: features}."""
    if not show:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # Fonts with Chinese characters (Windows: Microsoft YaHei / SimHei)
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    fig = plt.figure(figsize=(11, 7))
    grid = fig.add_gridspec(2, 2)
    colors = ["tab:green", "tab:red"]
    overlay = fig.add_subplot(grid[1, :])
    features = {}

    for k, name in enumerate([good, other]):
        segs, guessed = get_syllables(name)
        t, st, dur = pitch_track(load_wav(name))

        if verbose:
            print(f"\n{name}  (audio {dur:.2f}s)")
            for i, (label, a, b) in enumerate(segs):
                print(f"  [{i}] {label:8s} {a:.2f}-{b:.2f}s")
        if segs and segs[-1][2] > dur + 0.5:
            print(f"  WARNING {name}: syllable times run past the end of the audio")
        if guessed:
            print(f"  NOTE {name}: no syllable timings in the JSON; boundaries are guessed.")
        if syllable >= len(segs):
            raise ValueError(f"{name} has only {len(segs)} syllables")

        ax = fig.add_subplot(grid[0, k])
        ax.plot(t, st, color=colors[k], lw=2)
        for i, (label, a, b) in enumerate(segs):
            ax.axvspan(a, b, alpha=0.15 if i != syllable else 0.35, color="gray")
            ax.text((a + b) / 2, ax.get_ylim()[1], label, ha="center", va="top")
        ax.set_title(name)
        ax.set_xlabel("time, s")
        ax.set_ylabel("semitones vs. median")

        label, a, b = segs[syllable]
        mask = (t >= a) & (t <= b)
        features[name] = syllable_features(t, st, a, b)
        overlay.plot((t[mask] - a) / (b - a), st[mask], color=colors[k], lw=2, marker="o", label=name)

    overlay.set_title(f"Syllable {syllable}, time normalised to 0-1")
    overlay.set_xlabel("relative time within the syllable")
    overlay.set_ylabel("semitones vs. median")
    overlay.legend()
    fig.tight_layout()

    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=130)
    if show:
        plt.show()
    plt.close(fig)
    return features


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("good", help="recording 1 (file name inside tests/audio)")
    ap.add_argument("other", help="recording 2")
    ap.add_argument("--syllable", type=int, default=0)
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()

    out = RESULTS_DIR / "pitch_compare.png"
    compare(args.good, args.other, args.syllable, out, show=args.show)
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
