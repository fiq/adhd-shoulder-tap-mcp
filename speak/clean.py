"""Turn markdown into short text that sounds right when read aloud."""
import re

EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F900-\U0001F9FF"
    "←-⇿⬀-⯿️‍]+")
PATH = re.compile(r"(~|\.{0,2})/[\w.\-/~]+")     # file paths: never read aloud
LONG_NUM = re.compile(r"\b[\w-]*\d{6,}[\w-]*\b")  # ids, hashes, versionCodes


def _line(s: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)   # links -> text
    s = re.sub(r"https?://\S+", "", s)                # bare URLs
    s = re.sub(r"`([^`]*)`", r"\1", s)                # inline code
    s = re.sub(r"\*{1,3}([^*]+)\*{1,3}", r"\1", s)    # bold / italic
    s = re.sub(r"^#{1,6}\s*", "", s)                  # headings
    s = re.sub(r"^>\s*", "", s)                       # quotes
    s = re.sub(r"^[-*+]\s+", "", s)                   # bullets
    s = re.sub(r"^\d+\.\s+", "", s)                   # numbered items
    s = PATH.sub("", s)
    s = LONG_NUM.sub("", s)
    s = s.replace("_", " ").replace("→", " to ").replace("…", "...")
    s = EMOJI.sub("", s)
    s = re.sub(r"\s+([.,:;!?])", r"\1", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def sentences(text: str) -> list[str]:
    text = re.sub(r"```.*?```", " ", text or "", flags=re.S)  # code blocks
    out = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("|") or re.fullmatch(r"[-=*_\s]{3,}", s):
            continue
        s = _line(s)
        if s:
            out.append(s if s[-1] in ".?!:" else s + ".")
    return out


def speakable(text: str, mode: str = "first", max_words: int = 25) -> str:
    out = sentences(text)
    if not out:
        return ""
    s = out[0] if mode != "full" else " ".join(out)
    words = s.split()
    if len(words) > max_words:
        s = " ".join(words[:max_words]).rstrip(".,:;") + "."
    return s
