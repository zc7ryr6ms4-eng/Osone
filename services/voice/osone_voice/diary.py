"""Dein Tagebuch by voice (2.7.0): "One, Tagebuch".

The person tells One about the day in as many sentences as they like; One stays quiet until they say
"Fertig". Then the language model writes a short entry from what was told (and from nothing else), One reads
it out and asks whether to save it. Only a spoken yes, or the button in the window, saves it. Starting,
ending, cancelling and the yes are recognised without the model.
"""

from __future__ import annotations

import re

from .local_apps import norm

LISTEN_SECONDS = 15 * 60.0  # a telling that was never ended is given up after this
CONFIRM_SECONDS = 180.0  # the yes to "Soll ich das so speichern?" has to follow soon
MIN_WORDS = 5
MAX_TOLD = 6000  # characters of what was told that the model is given (its prompt has little room)

_START = re.compile(
    r"^(?:one[, ]+)?(?:bitte )?(?:"
    r"tagebuch"
    r"|(?:ein(?:en)? )?neuer? tagebucheintrag"
    r"|tagebuch (?:schreiben|führen|erzählen|bitte)"
    r"|ich (?:möchte|will|würde gern\w*) (?:dir )?(?:(?:etwas |was )?(?:ins|in mein|für(?:s| das)) )?tagebuch (?:schreiben|erzählen|diktieren|führen)"
    r"|(?:schreib\w*|notier\w*|mach\w*) (?:bitte )?(?:mir )?(?:(?:etwas |was )?(?:ins|in mein) tagebuch|(?:einen |nen )?tagebucheintrag)"
    r"|lass uns tagebuch (?:schreiben|führen)"
    r")\W*$"
)
_DONE = re.compile(r"^(?:one[, ]+)?(?:(?:so,? |okay,? |ok,? |gut,? )?(?:(?:ich bin |das war'?s |bin )?fertig|das war'?s|das war es|das wars|ende|schluss)(?: für heute| one| danke)?)\W*$")
_DONE_TAIL = re.compile(r"[.!?,;]\s*(?:so,? |okay,? |ok,? )?(?:ich bin fertig|fertig|das war'?s|das war es)(?: für heute)?\W*$")
_CANCEL = re.compile(r"^(?:one[, ]+)?(?:bitte )?(?:abbrechen|abbruch|brich ab|vergiss es|doch nicht|lass es|lass gut sein|nicht speichern)\W*$")

START_SAY = "Gern. Erzähl mir von deinem Tag. Wenn du fertig bist, sag: Fertig."
CANCEL_SAY = "Gut, ich habe nichts notiert."
NOTHING_SAY = "Du hast mir noch nichts erzählt. Ich habe nichts notiert."
FAILED_SAY = "Daraus konnte ich gerade keinen Eintrag schreiben. Ich habe nichts gespeichert."
KEPT_SAY = "Gespeichert. Dein Eintrag für heute steht im Tagebuch."
NOT_KEPT_SAY = "Den Eintrag konnte ich gerade nicht speichern. Der Entwurf steht noch im Tagebuch."
DROPPED_SAY = "Gut, ich habe nichts gespeichert. Der Entwurf steht im Tagebuch, dort kannst du ihn ändern oder verwerfen."
QUESTION = "Soll ich das so speichern?"


def asked(text: str) -> bool:
    """True for "One, Tagebuch", "Neuer Tagebucheintrag", "Ich möchte Tagebuch schreiben". Not for "Zeig mir das
    Tagebuch" (that opens the tab) and not for a sentence that only mentions a diary."""
    said = norm(text)
    return bool(said) and len(said) <= 80 and bool(_START.match(said))


def is_done(text: str) -> bool:
    return bool(_DONE.match(norm(text)))


def is_cancel(text: str) -> bool:
    return bool(_CANCEL.match(norm(text)))


def split_done(text: str) -> tuple[str, bool]:
    """(what belongs to the telling, whether it ended with "Fertig"). "… und dann ins Bett. Fertig." ends it."""
    if is_done(text):
        return "", True
    m = _DONE_TAIL.search(text.strip().lower())
    if m:
        return text.strip()[: m.start() + 1].strip(), True
    return text.strip(), False


def write_note(told: str) -> str:
    """The note for the model: write the entry from what was told, and from nothing else."""
    return (
        "They have just told you about their day for their diary (Dein Tagebuch). What they said, word for word:\n"
        f'"""\n{told[:MAX_TOLD]}\n"""\n'
        "Write the diary entry now, in German, as they would write it themselves: first person (ich), past tense, "
        "three to five plain sentences, in the order of the day. Use only what they said; add nothing, leave out "
        "filler words and repetitions, judge nothing. Answer with the entry alone: no greeting, no comment, no "
        "question, no heading, no list. Look nothing up and save nothing to your memory."
    )


def spoken(entry: str) -> str:
    """What One says once the entry is written: the entry, then the question."""
    return f"Ich habe notiert: {entry.strip()} {QUESTION}"
