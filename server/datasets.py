"""Dataset license registry.

Facts are taken from ``docs/research/2026-11-26-benchmark-datasets-research.md``
(primary sources only). This registry is data, not branching logic: it gates
which corpora may be used for commercial/shipped workflows. CASD and ChoCo's
CASD/JAAH/Mozart subsets are CC BY-NC-SA 4.0 and Isophonics has no stated
license, so all four are blocked for commercial use. No Chordify service or
website is accessed here; CASD is referenced only through its official GitHub
repository.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class DatasetSpec:
    """The license facts recorded for one benchmark dataset."""

    name: str
    license: str
    commercial_ok: bool
    audio_available: bool
    citation: str
    source_url: str


DATASETS: dict[str, DatasetSpec] = {
    spec.name: spec
    for spec in (
        DatasetSpec(
            name="guitarset",
            license="CC BY 4.0",
            commercial_ok=True,
            audio_available=True,
            citation=(
                "Xi, Lyu, Tirkeş & Knapp (2018), GuitarSet: A Dataset for "
                "Guitar Transcription, ISMIR."
            ),
            source_url="https://github.com/ucdavisplmlab/guitarset",
        ),
        DatasetSpec(
            name="billboard",
            license="CC0",
            commercial_ok=True,
            audio_available=False,
            citation="Burgoyne, Wild & Fujinaga (2011), ISMIR, pp. 633–638.",
            source_url=(
                "https://ddmal.ca/research/"
                "The_McGill_Billboard_Project_%28Chord_Analysis_Dataset%29/"
            ),
        ),
        DatasetSpec(
            name="choco",
            license="CC BY 4.0",
            commercial_ok=True,
            audio_available=False,
            citation="de Berardinis et al. (2023), Scientific Data 10:641.",
            source_url="https://github.com/smashub/choco",
        ),
        DatasetSpec(
            name="casd",
            license="CC BY-NC-SA 4.0",
            commercial_ok=False,
            audio_available=False,
            citation=(
                "Koops et al. (2019), Annotator subjectivity in harmony "
                "annotations of popular music, JNMR 48(3), 232–252, "
                "DOI 10.1080/09298215.2019.1613436."
            ),
            source_url="https://github.com/chordify/CASD",
        ),
        DatasetSpec(
            name="choco_casd",
            license="CC BY-NC-SA 4.0",
            commercial_ok=False,
            audio_available=False,
            citation="de Berardinis et al. (2023), Scientific Data 10:641 (CASD subset).",
            source_url="https://github.com/smashub/choco",
        ),
        DatasetSpec(
            name="choco_jaah",
            license="CC BY-NC-SA 4.0",
            commercial_ok=False,
            audio_available=False,
            citation="de Berardinis et al. (2023), Scientific Data 10:641 (JAAH subset).",
            source_url="https://github.com/smashub/choco",
        ),
        DatasetSpec(
            name="choco_mozart",
            license="CC BY-NC-SA 4.0",
            commercial_ok=False,
            audio_available=False,
            citation=(
                "de Berardinis et al. (2023), Scientific Data 10:641 "
                "(Mozart Piano Sonata subset)."
            ),
            source_url="https://github.com/smashub/choco",
        ),
        DatasetSpec(
            name="isophonics",
            license="unresolved",
            commercial_ok=False,
            audio_available=False,
            citation=(
                "No citation requested by the first-party site; "
                "ISMIR 2009 LBD-18 paper."
            ),
            source_url="https://isophonics.net/content/reference-annotations.html",
        ),
    )
}


def commercial_use_allowed(name: str) -> bool:
    """Return whether a dataset may be used in commercial/shipped workflows.

    Unknown datasets deny by default: the registry is a safety gate, so an
    unrecorded corpus must never be assumed commercially safe.
    """
    spec = DATASETS.get(name)
    return bool(spec is not None and spec.commercial_ok)
