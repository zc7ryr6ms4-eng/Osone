"""Text for the ear: what One wrote is made readable for a voice before it is spoken.

A local voice reads every character. So symbols, emoji, markdown and web addresses are taken out,
and numbers, times, units and common abbreviations are written the way one says them in German.
"""

from __future__ import annotations

import re

_ONES = ["null", "ein", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf", "zwölf",
         "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn"]  # fmt: skip
_TENS = ["", "", "zwanzig", "dreißig", "vierzig", "fünfzig", "sechzig", "siebzig", "achtzig", "neunzig"]

_ABBREVIATIONS = [
    (r"\bz\.\s?B\.", "zum Beispiel"), (r"\bd\.\s?h\.", "das heißt"), (r"\bu\.\s?a\.", "unter anderem"),
    (r"\bo\.\s?ä\.", "oder ähnliches"), (r"\busw\.", "und so weiter"), (r"\betc\.", "und so weiter"),
    (r"\bbzw\.", "beziehungsweise"), (r"\bca\.", "circa"), (r"\bggf\.", "gegebenenfalls"), (r"\bevtl\.", "eventuell"),
    (r"\bDr\.", "Doktor"), (r"\bProf\.", "Professor"), (r"\bNr\.", "Nummer"), (r"\bStr\.", "Straße"),
    (r"\bMio\.", "Millionen"), (r"\bMrd\.", "Milliarden"), (r"\bvs\.", "gegen"), (r"\binkl\.", "inklusive"),
    (r"\bmax\.", "maximal"), (r"\bmin\.", "minimal"), (r"\bTel\.", "Telefon"),
]  # fmt: skip
_UNITS = [
    (r"km/h", "Kilometer pro Stunde"), (r"m/s", "Meter pro Sekunde"), (r"°\s?C\b", "Grad"), (r"°", "Grad"), (r"%", "Prozent"),
    (r"€", "Euro"), (r"\$", "Dollar"), (r"(?<=\d)\s?km\b", " Kilometer"), (r"(?<=\d)\s?cm\b", " Zentimeter"),
    (r"(?<=\d)\s?mm\b", " Millimeter"), (r"(?<=\d)\s?m\b", " Meter"), (r"(?<=\d)\s?kg\b", " Kilogramm"), (r"(?<=\d)\s?g\b", " Gramm"),
    (r"(?<=\d)\s?l\b", " Liter"), (r"(?<=\d)\s?hPa\b", " Hektopascal"), (r"(?<=\d)\s?GB\b", " Gigabyte"), (r"(?<=\d)\s?MB\b", " Megabyte"),
    (r"(?<=\d)\s?kHz\b", " Kilohertz"), (r"(?<=\d)\s?Hz\b", " Hertz"), (r"(?<=\d)\s?h\b", " Stunden"),
    (r"&", " und "), (r"\+", " plus "), (r"=", " gleich "), (r"(?<=\w)/(?=\w)", " oder "), (r"@", " ät "),
]  # fmt: skip
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\U00002190-\U000021FF\U00002B00-\U00002BFF️‍]")


def number_words(n: int) -> str:
    """A whole number below a million in German words."""
    if n < 0:
        return "minus " + number_words(-n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        return (_ONES[ones] + "und" if ones else "") + _TENS[tens]
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        return _ONES[hundreds] + "hundert" + (number_words(rest) if rest else "")
    if n < 1_000_000:
        thousands, rest = divmod(n, 1000)
        return number_words(thousands) + "tausend" + (number_words(rest) if rest else "")
    return " ".join(_spoken(int(d)) for d in str(n))


def _spoken(n: int) -> str:
    word = number_words(n)
    return word + "s" if word.endswith("ein") and abs(n) % 100 == 1 else word


def _ordinal(n: int) -> str:
    """'dritten', 'zwölften', 'einunddreißigsten' (the form after "am")."""
    special = {1: "ersten", 3: "dritten", 7: "siebten", 8: "achten"}
    return special.get(n) or number_words(n) + ("ten" if n < 20 else "sten")


def _year_or_number(m: re.Match[str]) -> str:
    digits = m.group(0)
    n = int(digits)
    if len(digits) == 4 and 1100 <= n <= 1999:  # years are said in hundreds: neunzehnhundertneunundachtzig
        return f" {number_words(n // 100)}hundert{number_words(n % 100) if n % 100 else ''} "
    if len(digits) >= 7 or (len(digits) > 1 and digits[0] == "0"):  # phone numbers and the like, digit by digit
        return " " + " ".join(_spoken(int(d)) for d in digits) + " "
    return f" {_spoken(n)} "


_SENTENCE_END = r"[.!?…][\"”“»)\]]*"


def whole_sentences(text: str) -> str:
    """An answer that was cut off in the middle of a sentence, brought to an end (rule 1 of 1.3.0: One speaks
    whole sentences). The unfinished rest goes; if there is no finished sentence at all, what is there gets
    its full stop. A sentence end counts when a capital letter follows and no day or ordinal stands before
    it ("am 3. Mai" is not one)."""
    text = text.rstrip()
    if not text or re.search(_SENTENCE_END + r"$", text):
        return text
    # Not after a number of one or two digits: "am 3. Mai" goes on, "ab 1248. Danach" does not.
    ends = [m.end() for m in re.finditer(r"(?<!(?<!\d)\d)(?<!(?<!\d)\d\d)" + _SENTENCE_END + r"(?=\s+[A-ZÄÖÜ„\"“])", text)]
    if ends:
        return text[: ends[-1]].rstrip()
    return text.rstrip(" ,;:–—-") + "."


def for_speech(text: str) -> str:
    """The same sentences, written the way a careful reader would say them."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\((?:https?://)[^)]+\)", r"\1", text)  # [words](address) -> words
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    text = _EMOJI.sub("", text)
    text = re.sub(r"^\s*(?:[-*•–]|\d+[.)])\s+", "", text, flags=re.M)  # list markers
    text = re.sub(r"[*_`#~|<>\\^]+", "", text)
    text = re.sub(r"(?<![.!?:;,])\s*\n+\s*", ". ", text.strip())  # a line break is a pause
    text = re.sub(r"\s*\n+\s*", " ", text)
    for pattern, spoken in _ABBREVIATIONS:
        text = re.sub(pattern, spoken, text, flags=re.I)
    text = re.sub(r"\b(\d{1,2})\.(\d{2})\s?Uhr\b", r"\1:\2 Uhr", text)  # 14.30 Uhr is a time, not a number
    text = re.sub(r"\b(\d{1,2}):(\d{2})(?:\s?Uhr)?\b", lambda m: f"{_spoken(int(m.group(1)))} Uhr" + (f" {_spoken(int(m.group(2)))}" if int(m.group(2)) else ""), text)
    text = re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", text)  # 12.500 -> 12500
    text = re.sub(  # dates: 3.12.2026 -> dritten zwölften 2026
        r"\b([0-3]?\d)\.([01]?\d)\.(\d{4})?",
        lambda m: f"{_ordinal(int(m.group(1)))} {_ordinal(int(m.group(2)))} {m.group(3) or ''}" if 0 < int(m.group(1)) < 32 and 0 < int(m.group(2)) < 13 else m.group(0),
        text,
    )
    text = re.sub(r"(\d+)[.,](\d{2})\s?(?:Euro\b|€)", r"\1 Euro \2", text)  # 14,30 € -> vierzehn Euro dreißig
    text = re.sub(r"(\d+)\.(\d+)", lambda m: f"{m.group(1)} Punkt {' '.join(m.group(2))}", text)  # 26.04 -> … Punkt null vier
    for pattern, spoken in _UNITS:
        text = re.sub(pattern, f" {spoken} " if not spoken.startswith(" ") else spoken, text)
    text = re.sub(r"(\d+),(\d+)", lambda m: f"{_spoken(int(m.group(1)))} Komma {' '.join(_spoken(int(d)) for d in m.group(2))}", text)
    text = re.sub(r"(?<![\d,.])\b1 (?=(?:Stunde|Minute|Sekunde|Woche|Million|Milliarde|Seite|Mail|Nachricht)\b)", "eine ", text)
    text = re.sub(r"(?<![\d,.])\b1 (?=[A-ZÄÖÜ])", "ein ", text)
    text = re.sub(r"(?<![\w])-(?=\d)", "minus ", text)
    text = re.sub(r"(\d+)\s?[-–]\s?(\d+)", r"\1 bis \2", text)
    text = re.sub(r"\d+", _year_or_number, text)
    text = re.sub(r"\s*[–—]\s*", ", ", text)
    text = re.sub(r"\(([^)]*)\)", r", \1,", text)
    text = re.sub(r"[\"„“”«»]", "", text)
    text = re.sub(r"\s+([,.!?;:])", r"\1", re.sub(r"\s+", " ", text))
    return re.sub(r",\s*([.!?])", r"\1", re.sub(r"(,\s*){2,}", ", ", text)).strip(" ,")
