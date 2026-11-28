"""Importer for four chord-annotation formats: JAMS, LAB, CSV and JSON.

Original annotations are immutable.  Harte normalization is additive: each
record keeps its verbatim original label(s), annotator id, per-segment
confidence and provenance metadata, while adding a canonical, app-compatible
symbol in ``normalized`` and in ``segments[*].chord``.  A file with several
human annotators yields several records; they are never merged into one truth.

JAMS is parsed with the standard library (no new runtime dependency).  No
network access, model output or LLM judgment is involved.
"""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from server.benchmark import normalize_label
from server.schemas import ChordSegment
from server.theory import PITCH_NAMES, ROOT_PITCH, SILENCE_LABELS

DEFAULT_ANNOTATOR_ID = "default"
DEFAULT_LICENSE = "unspecified"
LABEL_SEPARATOR = " | "

_NOTE_RE = re.compile(r"[A-Ga-g][#b]?")
_ROOT_RE = re.compile(r"^([A-Ga-g][#b]?)")
_DEGREE_RE = re.compile(r"^\*?([b#]?)(\d+)$")
_DEGREES = {1: 0, 2: 2, 3: 4, 4: 5, 5: 7, 6: 9, 7: 11, 9: 14, 11: 17, 13: 21}

_START_KEYS = ("start", "time", "onset", "begin")
_END_KEYS = ("end", "offset", "stop", "finish")
_DURATION_KEYS = ("duration", "dur", "length")
_LABEL_KEYS = ("label", "value", "chord", "chord_label", "annotation")
_CONFIDENCE_KEYS = ("confidence", "conf")

_CSV_ALIASES: dict[str, tuple[str, ...]] = {
    "start": _START_KEYS,
    "end": _END_KEYS,
    "duration": _DURATION_KEYS,
    "label": _LABEL_KEYS,
    "confidence": _CONFIDENCE_KEYS,
    "annotator": ("annotator", "annotator_id", "annotator.id", "source"),
    "track_id": ("track_id", "track", "song_id"),
    "license": ("license",),
}


class AnnotationRecord(BaseModel):
    """One human annotation stream from one source file.

    ``original_label`` and ``normalized`` join the per-segment labels with
    ``LABEL_SEPARATOR`` so no original is lost when a stream has many chords.
    ``license`` is taken from the file's own provenance metadata when present;
    otherwise it is marked unspecified rather than guessed.
    """

    model_config = ConfigDict(extra="forbid")

    track_id: str
    source_path: Path
    annotator_id: str
    source_format: str
    original_label: str
    normalized: str
    segments: list[ChordSegment]
    metadata: dict[str, str]
    license: str


def normalize_harte(label: str) -> str:
    """Return a canonical, app-compatible symbol for a Harte-style label.

    A scale-degree bass (``/1``, ``/b3``, ...) is converted to its note name so
    it can be compared with predicted slash chords; a root-position ``/1`` is
    dropped.  A note-name bass is spelled canonically.  Unsupported extensions
    fold to the nearest supported quality; the untouched label remains in
    :attr:`AnnotationRecord.original_label`.
    """
    text = _as_str(label).strip().replace("♯", "#").replace("♭", "b")
    if not text or text.upper() in SILENCE_LABELS:
        return "N"
    core, separator, bass = text.partition("/")
    base = normalize_label(core)
    if base == "N" or not separator or not bass.strip():
        return base
    bass_text = bass.strip()
    if _NOTE_RE.fullmatch(bass_text):
        spelling = bass_text[0].upper() + bass_text[1:]
        return f"{base}/{PITCH_NAMES[ROOT_PITCH[spelling]]}"
    degree = _DEGREE_RE.fullmatch(bass_text)
    if degree:
        accidental, digits = degree.groups()
        interval = _DEGREES.get(int(digits))
        if interval is not None:
            interval += -1 if accidental == "b" else (1 if accidental == "#" else 0)
            root = _ROOT_RE.match(base)
            if root:
                root_pitch = ROOT_PITCH[root.group(1)]
                if interval % 12 == 0:
                    return base  # root position: no slash bass needed
                return f"{base}/{PITCH_NAMES[(root_pitch + interval) % 12]}"
    return f"{base}/{bass_text}"


def import_annotations(path: Path) -> list[AnnotationRecord]:
    """Read an annotation file and return one record per human annotator."""
    path = Path(path)
    reader = _READERS.get(path.suffix.lower())
    if reader is None:
        raise ValueError(
            f"unsupported annotation format {path.suffix!r} for {path.name}; "
            "expected .jams, .lab, .csv or .json"
        )
    return reader(path)


# --- shared helpers -------------------------------------------------------


def _as_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _flatten(prefix: str, value: Any, target: dict[str, str]) -> None:
    """Flatten nested provenance metadata into string-valued fields."""
    if isinstance(value, dict):
        for key, nested in value.items():
            name = f"{prefix}.{key}" if prefix else _as_str(key)
            _flatten(name, nested, target)
    elif isinstance(value, (list, tuple)):
        target[prefix] = ",".join(_as_str(item) for item in value)
    else:
        target[prefix] = _as_str(value)


def _pick(mapping: dict[str, Any], keys: tuple[str, ...]) -> Any:
    lowered = {_as_str(key).lower(): value for key, value in mapping.items()}
    for key in keys:
        value = lowered.get(key)
        if value is not None:
            return value
    return None


def _to_float(value: Any, context: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{context}: invalid number {value!r}") from exc


def _parse_segment(
    item: dict[str, Any], context: str, default_confidence: Any = None
) -> tuple[ChordSegment, str]:
    """Return a normalized segment plus its untouched original label.

    ``default_confidence`` is an annotation-level fallback; event-level
    confidence always wins.  Scalars and confidence arrays are handled by the
    callers before reaching here.
    """
    start_value = _pick(item, _START_KEYS)
    if start_value is None:
        raise ValueError(f"{context}: missing start time")
    start = _to_float(start_value, context)
    end_value = _pick(item, _END_KEYS)
    if end_value is None:
        duration_value = _pick(item, _DURATION_KEYS)
        if duration_value is None:
            raise ValueError(f"{context}: missing end time or duration")
        end = start + _to_float(duration_value, context)
    else:
        end = _to_float(end_value, context)
    if end < start:
        raise ValueError(f"{context}: end precedes start")

    # Keep the annotation's label verbatim; only the check and normalization
    # ignore surrounding whitespace.
    original = _as_str(_pick(item, _LABEL_KEYS))
    if not original.strip():
        raise ValueError(f"{context}: missing chord label")

    confidence_value = _pick(item, _CONFIDENCE_KEYS)
    if confidence_value is None and isinstance(item.get("sandbox"), dict):
        confidence_value = _pick(item["sandbox"], _CONFIDENCE_KEYS)
    if confidence_value is None and isinstance(default_confidence, (str, int, float)):
        confidence_value = default_confidence
    confidence = 1.0 if confidence_value is None else _to_float(confidence_value, context)

    return (
        ChordSegment(
            start=start,
            end=end,
            chord=normalize_harte(original),
            confidence=confidence,
        ),
        original,
    )


def _annotator_id(mapping: dict[str, Any], fallback: str) -> str:
    annotator = mapping.get("annotator")
    if isinstance(annotator, dict):
        name = _as_str(_pick(annotator, ("id", "name", "annotator_id"))).strip()
        return name or fallback
    if isinstance(annotator, str) and annotator.strip():
        return annotator.strip()
    explicit = _pick(mapping, ("annotator_id", "annotator", "annotator.id"))
    return _as_str(explicit).strip() or fallback


Stream = tuple[str, list[ChordSegment], list[str], dict[str, str]]


def _build_records(
    *,
    path: Path,
    source_format: str,
    track_id: str,
    license_name: str,
    shared_metadata: dict[str, str],
    streams: list[Stream],
) -> list[AnnotationRecord]:
    records: list[AnnotationRecord] = []
    for annotator_id, segments, originals, stream_metadata in streams:
        if not segments:
            continue  # an empty annotation stream is not a usable record
        records.append(
            AnnotationRecord(
                track_id=track_id,
                source_path=path,
                annotator_id=annotator_id,
                source_format=source_format,
                original_label=LABEL_SEPARATOR.join(originals),
                normalized=LABEL_SEPARATOR.join(normalize_harte(label) for label in originals),
                segments=sorted(segments, key=lambda segment: (segment.start, segment.end)),
                metadata={**shared_metadata, **stream_metadata},
                license=license_name,
            )
        )
    return records


def _segments_from_items(
    items: Any, context: str, default_confidence: Any = None
) -> tuple[list[ChordSegment], list[str]]:
    if not isinstance(items, list):
        return [], []
    segments: list[ChordSegment] = []
    originals: list[str] = []
    for number, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"{context}:{number}: expected an object, got {item!r}")
        fallback = default_confidence
        if isinstance(default_confidence, (list, tuple)):
            index = number - 1
            fallback = default_confidence[index] if index < len(default_confidence) else None
        segment, original = _parse_segment(item, f"{context}:{number}", fallback)
        segments.append(segment)
        originals.append(original)
    return segments, originals


# --- JAMS (standard-library JSON) ----------------------------------------


def _read_jams(path: Path) -> list[AnnotationRecord]:
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError(f"{path.name}: expected a JAMS object")

    shared: dict[str, str] = {}
    _flatten("", document.get("file_metadata", {}), shared)
    track_id = _as_str(document.get("track_id") or shared.get("id") or shared.get("track_id"))
    track_id = track_id or path.stem
    license_name = _as_str(document.get("license") or shared.get("license")) or DEFAULT_LICENSE

    streams: list[Stream] = []
    annotations = document.get("annotations", [])
    if not isinstance(annotations, list):
        raise ValueError(f"{path.name}: 'annotations' must be a list")
    for number, annotation in enumerate(annotations, start=1):
        if not isinstance(annotation, dict):
            raise ValueError(f"{path.name}:annotation {number}: expected an object")
        namespace = _as_str(annotation.get("namespace")).lower()
        if namespace and not namespace.startswith("chord"):
            continue  # keys, beats and sections are not chord annotations
        metadata_node = annotation.get("annotation_metadata", {})
        if not isinstance(metadata_node, dict):
            metadata_node = {}
        sandbox_node = annotation.get("sandbox", {})
        if not isinstance(sandbox_node, dict):
            sandbox_node = {}
        # Annotation-level confidence applies to events without their own;
        # a sandbox confidence list is aligned with the event order.
        default_confidence = _pick(metadata_node, _CONFIDENCE_KEYS)
        if default_confidence is None:
            default_confidence = _pick(sandbox_node, _CONFIDENCE_KEYS)
        segments, originals = _segments_from_items(
            annotation.get("data"),
            f"{path.name}:annotation {number}",
            default_confidence,
        )
        if not segments:
            continue
        stream_metadata: dict[str, str] = {}
        _flatten("", metadata_node, stream_metadata)
        if namespace:
            stream_metadata["namespace"] = namespace
        _flatten("sandbox", sandbox_node, stream_metadata)
        streams.append(
            (
                _annotator_id(metadata_node, f"annotator-{number}"),
                segments,
                originals,
                stream_metadata,
            )
        )
    return _build_records(
        path=path,
        source_format="jams",
        track_id=track_id,
        license_name=license_name,
        shared_metadata=shared,
        streams=streams,
    )


# --- whitespace LAB -------------------------------------------------------


def _read_lab(path: Path) -> list[AnnotationRecord]:
    metadata: dict[str, str] = {}
    segments: list[ChordSegment] = []
    originals: list[str] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            key, separator, value = stripped[1:].partition(":")
            if separator:
                metadata[key.strip().lower()] = value.strip()
            continue
        fields = stripped.split()
        if len(fields) < 3:
            raise ValueError(
                f"{path.name}:{number}: expected 'start end label', got {line!r}"
            )
        context = f"{path.name}:{number}"
        start = _to_float(fields[0], context)
        end = _to_float(fields[1], context)
        if end < start:
            raise ValueError(f"{context}: end precedes start")
        label_fields = fields[2:]
        confidence = 1.0
        if len(label_fields) > 1:
            try:
                confidence = float(label_fields[-1])
                label_fields = label_fields[:-1]
            except ValueError:
                pass  # the trailing token belongs to a multi-word label
        original = " ".join(label_fields)
        segments.append(
            ChordSegment(
                start=start,
                end=end,
                chord=normalize_harte(original),
                confidence=confidence,
            )
        )
        originals.append(original)

    if not segments:
        return []
    annotator_id = metadata.get("annotator_id") or metadata.get("annotator") or DEFAULT_ANNOTATOR_ID
    track_id = metadata.get("track_id") or path.stem
    return _build_records(
        path=path,
        source_format="lab",
        track_id=track_id,
        license_name=metadata.get("license") or DEFAULT_LICENSE,
        shared_metadata=metadata,
        streams=[(annotator_id, segments, originals, {})],
    )


# --- CSV (header optional) ------------------------------------------------


def _csv_columns(first_row: list[str]) -> dict[str, int] | None:
    lowered = [cell.strip().lower() for cell in first_row]
    if not any(name in lowered for names in _CSV_ALIASES.values() for name in names):
        return None
    columns: dict[str, int] = {}
    for canonical, aliases in _CSV_ALIASES.items():
        for alias in aliases:
            if alias in lowered:
                columns[canonical] = lowered.index(alias)
                break
    return columns


def _read_csv(path: Path) -> list[AnnotationRecord]:
    rows = [row for row in csv.reader(io.StringIO(path.read_text(encoding="utf-8"))) if any(cell.strip() for cell in row)]
    if not rows:
        return []
    columns = _csv_columns(rows[0])
    body = rows[1:] if columns is not None else rows
    extras = (
        [
            (index, rows[0][index].strip().lower())
            for index in range(len(rows[0]))
            if index not in set(columns.values())
        ]
        if columns is not None
        else []
    )
    shared: dict[str, str] = {}
    license_name = DEFAULT_LICENSE
    track_id = path.stem
    grouped: dict[str, tuple[list[ChordSegment], list[str]]] = {}

    for number, row in enumerate(body, start=2 if columns is not None else 1):
        context = f"{path.name}:{number}"
        if columns is not None:
            item = {
                key: row[index]
                for key, index in columns.items()
                if index < len(row)
            }
            if not shared:
                for index, name in extras:
                    if index < len(row) and name:
                        shared[name] = row[index]
            license_name = _as_str(item.get("license")) or license_name
            track_id = _as_str(item.get("track_id")) or track_id
            annotator_id = _annotator_id(item, DEFAULT_ANNOTATOR_ID)
        else:
            if len(row) < 3:
                raise ValueError(
                    f"{context}: expected 'start,end,label', got {row!r}"
                )
            item = {"start": row[0], "end": row[1], "label": row[2]}
            if len(row) > 3:
                item["confidence"] = row[3]
            if len(row) > 4:
                item["annotator"] = row[4]
            annotator_id = _as_str(item.get("annotator")).strip() or DEFAULT_ANNOTATOR_ID
        segment, original = _parse_segment(item, context)
        segments, originals = grouped.setdefault(annotator_id, ([], []))
        segments.append(segment)
        originals.append(original)

    streams: list[Stream] = [
        (annotator_id, segments, originals, {})
        for annotator_id, (segments, originals) in grouped.items()
    ]
    return _build_records(
        path=path,
        source_format="csv",
        track_id=track_id,
        license_name=license_name,
        shared_metadata=shared,
        streams=streams,
    )


# --- JSON (array or object) -----------------------------------------------


def _read_json(path: Path) -> list[AnnotationRecord]:
    document = json.loads(path.read_text(encoding="utf-8"))
    shared: dict[str, str] = {}
    track_id = path.stem
    license_name = DEFAULT_LICENSE
    annotations: Any = document

    if isinstance(document, dict):
        for key in ("metadata", "file_metadata"):
            _flatten("", document.get(key, {}), shared)
        track_id = (
            _as_str(document.get("track_id") or shared.get("id") or shared.get("track_id"))
            or track_id
        )
        license_name = _as_str(document.get("license") or shared.get("license")) or license_name
        if isinstance(document.get("annotations"), list):
            annotations = document["annotations"]
        else:
            annotations = [
                {
                    "data": document.get(
                        "segments", document.get("data", [])
                    ),
                    **{
                        key: value
                        for key, value in document.items()
                        if key not in {"segments", "data", "metadata", "file_metadata"}
                    },
                }
            ]
    elif not isinstance(document, list):
        raise ValueError(f"{path.name}: expected a JSON array or object")

    if not isinstance(annotations, list):
        raise ValueError(f"{path.name}: 'annotations' must be a list")
    # Nested ``data``/``segments`` wins: an annotator object may also carry
    # annotation-level metadata such as duration, label or confidence.  Only a
    # list whose *every* item has both a start and a label key is a bare event
    # stream.
    start_keys = set(_START_KEYS)
    label_keys = set(_LABEL_KEYS)
    nested = any(
        isinstance(item, dict)
        and bool({"data", "segments"} & {str(field).lower() for field in item})
        for item in annotations
    )
    bare_events = not nested and all(
        isinstance(item, dict)
        and bool(start_keys & {str(field).lower() for field in item})
        and bool(label_keys & {str(field).lower() for field in item})
        for item in annotations
    )
    if bare_events:
        annotations = [{"data": annotations}]

    streams: list[Stream] = []
    for number, annotation in enumerate(annotations, start=1):
        if not isinstance(annotation, dict):
            raise ValueError(f"{path.name}:{number}: expected an object")
        context = f"{path.name}:{number}"
        items = annotation.get("data")
        if items is None:
            items = annotation.get("segments")
        annotation_confidence = _pick(annotation, _CONFIDENCE_KEYS)
        if annotation_confidence is None and isinstance(annotation.get("sandbox"), dict):
            annotation_confidence = _pick(annotation["sandbox"], _CONFIDENCE_KEYS)
        segments, originals = _segments_from_items(items, context, annotation_confidence)
        if not segments:
            continue
        stream_metadata: dict[str, str] = {}
        _flatten(
            "",
            {key: value for key, value in annotation.items() if key not in {"data", "segments"}},
            stream_metadata,
        )
        streams.append(
            (
                _annotator_id(annotation, f"annotator-{number}"),
                segments,
                originals,
                stream_metadata,
            )
        )
    return _build_records(
        path=path,
        source_format="json",
        track_id=track_id,
        license_name=license_name,
        shared_metadata=shared,
        streams=streams,
    )


_READERS = {
    ".jams": _read_jams,
    ".lab": _read_lab,
    ".csv": _read_csv,
    ".json": _read_json,
}
