"""Runtime configuration for the OSone voice worker. Everything comes from the repo-root .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(REPO_ROOT / ".env")


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Voice:
    """A speaker of the worker: the operator of the first-run interview, or One."""

    key: str
    label: str
    speed: float = 1.0


# The voice key stored in the profile. Which voice is heard (Ramona or Jürgen) is chosen in the settings.
DEFAULT_VOICE = "voice_1_warm"


def voices() -> dict[str, Voice]:
    """Each LiveKit Agent gets its own TTS, so the change from the operator to One is an agent handoff
    in the same room."""
    return {
        # The onboarding operator: neutral, measured, clearly not One.
        "operator": Voice(key="operator", label="Operator", speed=0.98),
        DEFAULT_VOICE: Voice(key=DEFAULT_VOICE, label="One", speed=0.96),
    }
