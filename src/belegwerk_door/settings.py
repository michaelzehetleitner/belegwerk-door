"""The person's profile as the door reads it (Contract F §F.3, §F.4).

The data folder is ``$BELEGWERK_DATA``, else ``DATA_DIR_DEFAULT``; the profile is
``<data>/profile.toml`` and may be absent. The door reads only its sections: ``paths``,
``services.door_port``, ``services.label_prefix``, ``services.viewer_port`` (for the legal
brief's Beleg-Viewer links), ``library``, ``features.embeddings``, ``features.door_log*`` and
``domain``. Relative paths resolve against the data folder, ``~`` is expanded, unknown keys
are ignored, and a known key with a value the door cannot use stops the
door with the key named (§F.3.1). Precedence is flag > environment > profile > the generic
defaults below, which are never a person's value. The profile is read once at start.
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DATA_DIR_ENV = "BELEGWERK_DATA"
DATA_DIR_DEFAULT = "~/Belegwerk-Daten"
PROFILE_FILE_NAME = "profile.toml"


class ProfileError(ValueError):
    """A profile key holds a value the door cannot use; the message names the key."""


@dataclass(frozen=True)
class DoorSettings:
    data_dir: Path
    profile_file: Path | None  # None when the data folder holds no profile.toml
    index_dir: Path  # <paths.indexes>/<library.store>/<library.index_profile>
    logs_dir: Path  # <paths.logs>/door — the call log and resident.log
    witnesses_dir: Path  # <paths.cache>/door/witnesses — rendered page images
    aussagewerk_store: Path  # paths.aussagewerk_store; the legal brief points there if it exists
    door_log: bool
    door_log_retention_days: int
    embeddings: str  # "off" (lexical only) | "openai"
    door_port: int
    label_prefix: str
    viewer_port: int  # the Beleg-Viewer's port, for the links the legal brief teaches
    variant: str  # "research" | "legal" (§F.5: brief, server line, citation, papers filters)


def find_data_dir(environ: Mapping[str, str] = os.environ) -> Path:
    return Path(environ.get(DATA_DIR_ENV) or DATA_DIR_DEFAULT).expanduser().absolute()


def _setting(profile: dict[str, Any], key: str, default: Any) -> Any:
    section, _, name = key.partition(".")
    table = profile.get(section, {})
    if not isinstance(table, dict):
        raise ProfileError(f"profile key [{section}] must be a table")
    return table.get(name, default)


def _choice(profile: dict[str, Any], key: str, default: str, choices: tuple[str, ...]) -> str:
    value = _setting(profile, key, default)
    if value not in choices:
        raise ProfileError(f"profile key {key} must be one of {', '.join(choices)}, not {value!r}")
    return value


def _number(profile: dict[str, Any], key: str, default: int, low: int, high: int) -> int:
    value = _setting(profile, key, default)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ProfileError(f"profile key {key} must be a whole number {low}–{high}, not {value!r}")
    return value


def _text(profile: dict[str, Any], key: str, default: str) -> str:
    value = _setting(profile, key, default)
    if not isinstance(value, str) or not value.strip() or "/" in value:
        raise ProfileError(f"profile key {key} must be a non-empty name, not {value!r}")
    return value


def _path(profile: dict[str, Any], key: str, default: str, data_dir: Path) -> Path:
    value = _setting(profile, key, default)
    if not isinstance(value, str) or not value.strip():
        raise ProfileError(f"profile key {key} must be a path, not {value!r}")
    path = Path(value).expanduser()
    return path if path.is_absolute() else data_dir / path


def read_settings(data_dir: Path | None = None) -> DoorSettings:
    """Read ``<data>/profile.toml`` (if present) into the door's settings."""
    data_dir = data_dir if data_dir is not None else find_data_dir()
    profile_file: Path | None = data_dir / PROFILE_FILE_NAME
    profile: dict[str, Any] = {}
    if profile_file.is_file():
        try:
            with profile_file.open("rb") as handle:
                profile = tomllib.load(handle)
        except tomllib.TOMLDecodeError as exc:
            raise ProfileError(f"{profile_file} is not valid TOML: {exc}") from exc
    else:
        profile_file = None
    indexes = _path(profile, "paths.indexes", "library/indexes", data_dir)
    return DoorSettings(
        data_dir=data_dir,
        profile_file=profile_file,
        index_dir=indexes
        / _text(profile, "library.store", "library")
        / _text(profile, "library.index_profile", "current"),
        logs_dir=_path(profile, "paths.logs", "logs", data_dir) / "door",
        witnesses_dir=_path(profile, "paths.cache", "cache", data_dir) / "door" / "witnesses",
        aussagewerk_store=_path(profile, "paths.aussagewerk_store", "aussagewerk", data_dir),
        door_log=_choice(profile, "features.door_log", "off", ("on", "off")) == "on",
        door_log_retention_days=_number(
            profile, "features.door_log_retention_days", 30, 1, 1_000_000
        ),
        embeddings=_choice(profile, "features.embeddings", "off", ("off", "openai", "ollama")),
        door_port=_number(profile, "services.door_port", 8765, 1, 65535),
        label_prefix=_text(profile, "services.label_prefix", "org.belegwerk"),
        viewer_port=_number(profile, "services.viewer_port", 8791, 1, 65535),
        variant=_choice(profile, "domain.variant", "research", ("research", "legal")),
    )


_active: DoorSettings | None = None


def configure(door_settings: DoorSettings | None) -> None:
    """Install the settings read at start; ``None`` makes the next use read them again."""
    global _active
    _active = door_settings


def current() -> DoorSettings:
    global _active
    if _active is None:
        _active = read_settings()
    return _active
