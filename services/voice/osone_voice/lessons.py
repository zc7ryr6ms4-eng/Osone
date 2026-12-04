"""What One has learned about how to speak and act for this person.

A language model cannot change itself while it runs. "Learning" therefore works like her memory:
each lesson is stored on this computer and handed to the model with every turn, so it holds in
every later conversation, with the local model and with Claude online alike. The user teaches by
voice ("In Zukunft …", "Ab jetzt …", "Lerne: …"), or One notes a lesson herself after a correction.
"""

from __future__ import annotations

import re
from typing import Any

_LESSON = re.compile(
    r"^\s*(?:(?:hey|hallo)\s+one[,\s]+|one[,\s]+)?(?:bitte\s+)?"
    r"(?:(?:lern(?:e)?|merk(?:e)?\s+dir)\s*(?:daraus|das|für\s+die\s+zukunft|für\s+später)?\s*[,:]\s*(?:dass\s+)?"
    r"|(?=(?:in\s+zukunft|ab\s+jetzt|ab\s+sofort|künftig|von\s+nun\s+an)\b))(.+?)\s*$",
    re.IGNORECASE | re.DOTALL,
)
_ABOUT_HER = re.compile(r"\b(du|dich|dir|dein\w*)\b|^\W*(sprich|sag|antworte|rede|nenn|frag|lies|sei|erkläre?|fass)\b", re.IGNORECASE)


def parse_lesson(text: str) -> str | None:
    """'In Zukunft sprichst du langsamer' / 'Lerne: Nenn mich Tom' -> the lesson. None when it is no such request.
    Only sentences about how One should speak or act count; 'Merk dir, dass …' about the person stays a memory."""
    said = text or ""
    m = _LESSON.match(said)
    if not m:
        return None
    lesson = m.group(1).strip().rstrip(".!")
    starts_as_rule = re.match(r"^\W*(?:(?:hey|hallo)\s+)?(?:one[,\s]+)?(?:bitte\s+)?(?:lern|in\s+zukunft|ab\s+jetzt|ab\s+sofort|künftig|von\s+nun\s+an)", said, re.IGNORECASE)
    if not starts_as_rule or len(lesson) < 6 or not _ABOUT_HER.search(lesson):
        return None
    return lesson[0].upper() + lesson[1:]


def format_lessons(items: list[dict[str, Any]]) -> str:
    lines = [f"- {str(i.get('text') or '').strip()[:240]}" for i in items[:40] if str(i.get("text") or "").strip()]
    if not lines:
        return ""
    return (
        "# What you have learned about how to speak and act for them\n"
        "They taught you these, or you noted them after being corrected. Follow every one of them, always:\n" + "\n".join(lines)
    )
