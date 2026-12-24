from __future__ import annotations

import json
from pathlib import Path

from evidence_packer.models.fhir_models import ClinicalNote
from evidence_packer.scoring import NoteMetadata


class _InvalidNote(ValueError):
    """Only fixed diagnostic strings may be exposed to the caller."""


def _read_note(path: Path) -> ClinicalNote:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise _InvalidNote("unreadable file") from None

    metadata = NoteMetadata()
    if path.suffix.lower() == ".json":
        try:
            payload = json.loads(text)
        except (ValueError, RecursionError):
            raise _InvalidNote("malformed JSON") from None
        if not isinstance(payload, dict):
            raise _InvalidNote("expected JSON object")
        text = payload.get("text")
        if text is None or (isinstance(text, str) and not text.strip()):
            text = payload.get("note")
        if text is not None and not isinstance(text, str):
            raise _InvalidNote("invalid note text")
        metadata = NoteMetadata(
            sha256=payload.get("sha256"),
            note_date=payload.get("note_date"),
            window_start=payload.get("window_start"),
            window_end=payload.get("window_end"),
            section_type=payload.get("section_type"),
        )
        # JSON escapes can introduce lone surrogates even from valid UTF-8 files.
        if text:
            try:
                text.encode("utf-8")
            except UnicodeEncodeError:
                raise _InvalidNote("invalid note text") from None

    if not text or not text.strip():
        raise _InvalidNote("empty note")
    return ClinicalNote(source=path.name, text=text, metadata=metadata)


def load_clinical_notes(
    notes_dir: Path, *, skipped_notes: list[dict[str, str]] | None = None
) -> list[ClinicalNote]:
    if not notes_dir.exists():
        raise ValueError(f"Clinical notes directory does not exist: {notes_dir}")
    if not notes_dir.is_dir():
        raise ValueError(f"Clinical notes path must be a directory: {notes_dir}")
    notes: list[ClinicalNote] = []
    skipped = []
    for path in sorted(notes_dir.iterdir()):
        if path.suffix.lower() not in {".txt", ".json"}:
            continue
        try:
            if path.is_dir():
                continue
            notes.append(_read_note(path))
        except OSError:
            skipped.append({"filename": path.name, "reason": "unreadable file"})
        except _InvalidNote as error:
            skipped.append({"filename": path.name, "reason": str(error)})
    if skipped_notes is not None:
        skipped_notes.extend(skipped)
    if not notes:
        message = "No usable clinical notes were found. Add .txt notes or JSON notes with a 'text' or 'note' field."
        if skipped:
            message += " Skipped: " + ", ".join(
                f"{item['filename']!r} ({item['reason']})" for item in skipped
            )
        raise ValueError(message)
    return notes
