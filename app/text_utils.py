"""Text -> list of characters with pinyin and tone."""
import re
from pypinyin import lazy_pinyin, Style

# Runs of Han characters vs. everything else (punctuation, latin, digits, spaces)
RUN_RE = re.compile(r"([\u4e00-\u9fff]+)")


def annotate(text: str) -> list[dict]:
    """Return one dict per character:
    {"ch": "你", "han": True, "pinyin": "nǐ", "tone": 3}
    Non-Han characters get han=False and no pinyin.
    """
    out: list[dict] = []
    for run in RUN_RE.split(text):
        if not run:
            continue
        if RUN_RE.fullmatch(run):
            # lazy_pinyin on the whole run keeps context for polyphones (行, 了, 得...)
            marked = lazy_pinyin(run, style=Style.TONE)
            numbered = lazy_pinyin(run, style=Style.TONE3, neutral_tone_with_five=True)
            for ch, m, n in zip(run, marked, numbered):
                tone = int(n[-1]) if n[-1].isdigit() else 5
                out.append({"ch": ch, "han": True, "pinyin": m, "tone": tone})
        else:
            out.extend({"ch": ch, "han": False, "pinyin": "", "tone": None} for ch in run)
    # TODO: tone sandhi (不, 一, 3+3 -> 2+3) so the *expected* tone matches real speech
    return out
