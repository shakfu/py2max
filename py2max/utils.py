"""Utility functions for py2max.

This module provides helper functions for common Max/MSP operations
such as pitch-to-frequency conversion and other musical calculations.
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

from .exceptions import PatcherIOError


def kwds_filter(kwds: Dict[str, Any], **elems: Any) -> Dict[str, Any]:
    """Return ``kwds`` merged with the ``elems`` whose value is not ``None``.

    Lets a method keep an optional parameter in its signature but omit it from
    the forwarded ``**kwds`` when the caller left it at its ``None`` default,
    so unset options never reach the serialized patch::

        def add(self, text, varname=None, **kwds):
            return Box(text, **kwds_filter(kwds, varname=varname))

    Only ``None`` is treated as "unset"; legitimate falsy values such as ``0``
    or ``""`` are kept. The input ``kwds`` is not mutated.
    """
    return {**kwds, **{k: v for k, v in elems.items() if v is not None}}


def _atom(token: str) -> Any:
    """A Max atom from a text token: int, float, or symbol."""
    if re.fullmatch(r"[-+]?\d+", token):
        return int(token)
    try:
        return float(token)
    except ValueError:
        return token


def parse_attr_args(tokens: List[str]) -> Tuple[List[str], Dict[str, Any]]:
    """Split box-text arguments into leading positionals and ``@attr`` values.

    ``["a", "@size", "3", "@color", "1", "0", "0", "1"]`` gives
    ``(["a"], {"size": 3, "color": [1, 0, 0, 1]})``. An attribute with one
    value maps to a scalar, with several to a list, with none to ``[]``.
    """
    first = next((i for i, t in enumerate(tokens) if t.startswith("@")), len(tokens))
    attrs: Dict[str, Any] = {}
    name = None
    values: List[Any] = []
    for token in tokens[first:] + ["@"]:
        if token.startswith("@"):
            if name:
                attrs[name] = values[0] if len(values) == 1 else values
            name, values = token[1:], []
        else:
            values.append(_atom(token))
    return tokens[:first], attrs


def object_name(box: Any) -> str:
    """Resolve the effective Max object name for a box.

    Native-maxclass objects (e.g. ``live.dial``, ``toggle``) carry the name in
    ``maxclass``. ``newobj`` boxes carry it as the first token of their text.

    Reading the ``text`` property (rather than ``_kwds`` directly) means this
    works for both programmatically-created boxes and boxes loaded from a file,
    where the text lives in ``__dict__`` instead of ``_kwds``.
    """
    maxclass = getattr(box, "maxclass", "newobj")
    if maxclass and maxclass != "newobj":
        return maxclass
    text = getattr(box, "text", "") or ""
    tokens = text.split()
    return tokens[0] if tokens else (maxclass or "")


# Semitones from the C of the written octave. Cb and B# cross the octave
# boundary: Cb4 is B3 (-1), B#3 is C4 (12).
NOTE_TO_SEMITONE = {
    "C": 0,
    "C#": 1,
    "Db": 1,
    "D": 2,
    "D#": 3,
    "Eb": 3,
    "E": 4,
    "Fb": 4,
    "E#": 5,
    "F": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "G#": 8,
    "Ab": 8,
    "A": 9,
    "A#": 10,
    "Bb": 10,
    "B": 11,
    "Cb": -1,
    "B#": 12,
}


def pitch2freq(pitch: str, A4: int = 440) -> float:
    """Convert a pitch name to a frequency in Hz.

    Converts standard pitch notation (e.g., "C4", "A#3") to frequency
    values using equal temperament tuning.

    Args:
        pitch: Pitch name in format like "C4", "A#3", "Bb2".
        A4: Reference frequency for A4 (default: 440 Hz).

    Returns:
        Frequency in Hz as a float.

    Example:
        >>> pitch2freq("C3")
        130.8127826502993
        >>> pitch2freq("A4")
        440.0

    Note:
        Based on: https://gist.github.com/CGrassin/26a1fdf4fc5de788da9b376ff717516e
    """

    token = pitch.strip()
    if len(token) < 2:
        raise ValueError(f"Invalid pitch name: '{pitch}'")

    note = token[0].upper()
    idx = 1

    if idx < len(token) and token[idx] in ("#", "b", "♯", "♭"):
        accidental = token[idx]
        if accidental == "♯":
            accidental = "#"
        elif accidental == "♭":
            accidental = "b"
        note += accidental
        idx += 1

    octave_part = token[idx:]
    try:
        octave = int(octave_part)
    except ValueError as exc:
        raise ValueError(f"Invalid octave in pitch name: '{pitch}'") from exc

    if note not in NOTE_TO_SEMITONE:
        raise ValueError(f"Unsupported note name: '{pitch}'")

    semitone = NOTE_TO_SEMITONE[note]
    midi_number = semitone + (octave + 1) * 12
    distance_from_A4 = midi_number - 69
    return float(A4) * 2 ** (distance_from_A4 / 12)


def load_patch_json(payload: bytes, path: Union[str, Path]) -> Dict[str, Any]:
    """Parse patcher JSON bytes, raising PatcherIOError if they are not a patch.

    Non-strict: Max writes raw control characters inside strings.
    """
    try:
        data = json.loads(payload.decode("utf-8"), strict=False)
    except ValueError as e:  # JSONDecodeError and UnicodeDecodeError
        raise PatcherIOError(
            f"invalid patcher JSON: {e}", file_path=str(path), operation="read"
        ) from e
    if not isinstance(data, dict) or not isinstance(data.get("patcher"), dict):
        raise PatcherIOError(
            "no top-level 'patcher' object", file_path=str(path), operation="read"
        )
    return data
