"""Synthetic mzML files with known contents, for tests.

:func:`write_mzml` writes an mzML file for one file variant and returns, next
to its path, the spectra it contains, so a test can compare what pymzML reads
with what was written.

Every container is written (issue #444): plain, gzip, indexed gzip (GSGR
index) and in-memory bytes, each optionally as a single-line document. The
mzML index is present, absent or malformed (issue #445), and the native IDs
follow one of :data:`NATIVE_ID_FORMATS` (issue #446). Every file has LF line
endings. The other axes of the variant grid in issue #441 (GSGR index states,
line endings) are added as tests need them.

A deliberately broken file (a malformed mzML index, or custom native IDs) is
labelled with ``SyntheticFile.schema_valid`` false and is exempt from schema
validation.
"""

import base64
import gzip
import hashlib
import io
import itertools
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

CONTAINERS = ("plain", "gzip", "indexed_gzip", "bytes")
"""Every container :func:`write_mzml` writes."""

MZML_INDEX_STATES = ("present", "absent", "malformed")
"""Every mzML index state :func:`write_mzml` writes.

``"absent"`` writes a plain ``mzML`` document without the ``indexedmzML``
wrapper. ``"malformed"`` writes an index in which every offset is the first
spectrum's, a silent failure some converters show (see the comment in
``StandardMzml._build_index``); the index still names every spectrum.
"""


@dataclass(frozen=True)
class NativeIdFormat:
    """How a file's native IDs look, and what its source file declares.

    ``id_format_term`` and ``file_format_term`` are the PSI-MS accession and
    name of the native ID format and of the format the file was converted from
    (``None`` if there is none to name).
    """

    native_ids: tuple[str, ...]
    id_format_term: tuple[str, str]
    file_format_term: tuple[str, str] | None


NATIVE_ID_FORMATS = {
    "thermo": NativeIdFormat(
        native_ids=tuple(
            f"controllerType=0 controllerNumber=1 scan={scan}" for scan in range(1, 6)
        ),
        id_format_term=("MS:1000768", "Thermo nativeID format"),
        file_format_term=("MS:1000563", "Thermo RAW format"),
    ),
    # Scan numbers start again at 1 for the second controller.
    "thermo_two_controllers": NativeIdFormat(
        native_ids=(
            "controllerType=0 controllerNumber=1 scan=1",
            "controllerType=0 controllerNumber=1 scan=2",
            "controllerType=0 controllerNumber=1 scan=3",
            "controllerType=4 controllerNumber=1 scan=1",
            "controllerType=4 controllerNumber=1 scan=2",
        ),
        id_format_term=("MS:1000768", "Thermo nativeID format"),
        file_format_term=("MS:1000563", "Thermo RAW format"),
    ),
    "wiff": NativeIdFormat(
        native_ids=(
            "sample=1 period=1 cycle=1 experiment=1",
            "sample=1 period=1 cycle=1 experiment=2",
            "sample=1 period=1 cycle=2 experiment=1",
            "sample=1 period=1 cycle=2 experiment=2",
            "sample=1 period=1 cycle=3 experiment=1",
        ),
        id_format_term=("MS:1000770", "WIFF nativeID format"),
        file_format_term=("MS:1000562", "ABI WIFF format"),
    ),
    # Here ``scan`` is an ion mobility step within a frame.
    "bruker_tdf": NativeIdFormat(
        native_ids=(
            "frame=1 scan=1",
            "frame=1 scan=2",
            "frame=2 scan=1",
            "frame=2 scan=2",
            "frame=3 scan=1",
        ),
        id_format_term=("MS:1002818", "Bruker TDF nativeID format"),
        file_format_term=("MS:1002817", "Bruker TDF format"),
    ),
    # Scan numbers repeat per function.
    "waters": NativeIdFormat(
        native_ids=(
            "function=1 process=0 scan=1",
            "function=2 process=0 scan=1",
            "function=1 process=0 scan=2",
            "function=2 process=0 scan=2",
            "function=1 process=0 scan=3",
        ),
        id_format_term=("MS:1000769", "Waters nativeID format"),
        file_format_term=("MS:1000526", "Waters raw format"),
    ),
    "scan_number_only": NativeIdFormat(
        native_ids=tuple(f"scan={scan}" for scan in range(1, 6)),
        id_format_term=("MS:1000776", "scan number only nativeID format"),
        file_format_term=("MS:1000566", "ISB mzXML format"),
    ),
    # ``index=`` IDs, as written for converted MGF files. PSI-MS defines them as
    # the multiple peak list format, starting at 0; its "spectrum identifier"
    # format (MS:1000777) is ``spectrum=``.
    "peak_list": NativeIdFormat(
        native_ids=tuple(f"index={index}" for index in range(5)),
        id_format_term=("MS:1000774", "multiple peak list nativeID format"),
        file_format_term=("MS:1001062", "Mascot MGF format"),
    ),
    # Follows no PSI-MS format and has no number at the end. The mzML schema
    # wants ``key=value`` pairs only, so ``suffix`` also makes the file invalid;
    # such files exist (tests/data/Manuels_custom_ids.mzML looks like this).
    "custom": NativeIdFormat(
        native_ids=tuple(f"CustomID={number} suffix" for number in range(1, 6)),
        id_format_term=("MS:1000824", "no nativeID format"),
        file_format_term=None,
    ),
}
"""Every native ID format :func:`write_mzml` writes, by name.

The structures follow the PSI-MS definitions (children of MS:1000767). In
``thermo_two_controllers``, ``wiff``, ``bruker_tdf`` and ``waters`` the number
at the end of the native ID repeats, so it doesn't identify a spectrum. No
native ID is part of another one, because string keys also match substrings.
"""

MS_CV_VERSION = "4.1.33"
"""PSI-MS version declared in the cvList; one of the OBO files pymzML bundles."""


@dataclass(frozen=True)
class SyntheticSpectrum:
    """A spectrum as the generator wrote it."""

    native_id: str
    ms_level: int
    mz: tuple[float, ...]
    intensity: tuple[float, ...]


@dataclass(frozen=True)
class SyntheticFile:
    """A generated file and the spectra in it, in file order.

    ``path`` is ``None`` for the ``"bytes"`` container, which is never written
    to disk; ``content`` is the file's bytes as written, for every container.
    ``mzml_index`` is one of :data:`MZML_INDEX_STATES`, ``native_id_format``
    one of :data:`NATIVE_ID_FORMATS`.
    """

    path: Path | None
    content: bytes
    spectra: tuple[SyntheticSpectrum, ...]
    mzml_index: str = "present"
    native_id_format: str = "thermo"

    @property
    def schema_valid(self):
        """Whether the file is meant to pass mzML schema validation.

        False for deliberately broken files (a malformed mzML index, or custom
        native IDs), which the generator's schema tests leave out.
        """
        return self.mzml_index != "malformed" and self.native_id_format != "custom"

    def source(self):
        """What to open with ``pymzml.run.Reader``.

        The path for a file on disk, a new ``io.BytesIO`` (positioned at the
        start) for in-memory bytes.
        """
        if self.path is None:
            return io.BytesIO(self.content)
        return self.path


def _spectra(native_ids):
    """One spectrum per native ID, alternating MS1 and MS2.

    Every spectrum has its own peaks, so a test can tell from the arrays alone
    which spectrum it got.
    """
    spectra = []
    for number, native_id in enumerate(native_ids, start=1):
        ms_level = 1 if number % 2 else 2
        spectra.append(
            SyntheticSpectrum(
                native_id=native_id,
                ms_level=ms_level,
                mz=(100.0 + number, 200.5 + number, 300.25 + number),
                intensity=(10.0 * number, 20.0 * number, 5.0),
            )
        )
    return tuple(spectra)


def write_mzml(
    directory,
    container="plain",
    single_line=False,
    mzml_index="present",
    native_id_format="thermo",
    spectrum_list_count=None,
):
    """Write an mzML file into ``directory``.

    Arguments:
        directory (Path): folder to write into, normally pytest's ``tmp_path``.
        container (str): one of :data:`CONTAINERS`. ``"plain"`` writes
            ``synthetic.mzML``, ``"gzip"`` writes it gzip-compressed as
            ``synthetic.mzML.gz``, ``"indexed_gzip"`` writes it as
            ``synthetic.mzML.gz`` with a GSGR index (see :func:`_indexed_gzip`)
            and ``"bytes"`` writes nothing: use :meth:`SyntheticFile.source`.
        single_line (bool): write the mzML document without line breaks.
        mzml_index (str): one of :data:`MZML_INDEX_STATES`.
        native_id_format (str): one of :data:`NATIVE_ID_FORMATS`.
        spectrum_list_count (int or None): the spectrum count declared in the header
            (``<spectrumList count>``). Defaults to the number of spectra
            written; pass another number for a deliberately inconsistent file.

    Returns:
        SyntheticFile: the path written, the file's bytes and the spectra.
    """
    if mzml_index not in MZML_INDEX_STATES:
        raise ValueError(f"unknown mzML index state: {mzml_index!r}")
    if native_id_format not in NATIVE_ID_FORMATS:
        raise ValueError(f"unknown native ID format: {native_id_format!r}")
    id_format = NATIVE_ID_FORMATS[native_id_format]
    spectra = _spectra(id_format.native_ids)
    if spectrum_list_count is None:
        spectrum_list_count = len(spectra)
    document, spectrum_starts = _mzml_document(
        spectra,
        spectrum_list_count,
        source_file_params=_source_file_params(id_format),
        single_line=single_line,
        mzml_index=mzml_index,
    )
    if container == "plain":
        name, content = "synthetic.mzML", document
    elif container == "gzip":
        name, content = "synthetic.mzML.gz", gzip.compress(document, mtime=0)
    elif container == "indexed_gzip":
        name = "synthetic.mzML.gz"
        content = _indexed_gzip(document, spectrum_starts, spectra)
    elif container == "bytes":
        return SyntheticFile(
            path=None,
            content=document,
            spectra=spectra,
            mzml_index=mzml_index,
            native_id_format=native_id_format,
        )
    else:
        raise ValueError(f"unknown container: {container!r}")
    path = Path(directory) / name
    path.write_bytes(content)
    return SyntheticFile(
        path=path,
        content=content,
        spectra=spectra,
        mzml_index=mzml_index,
        native_id_format=native_id_format,
    )


def _source_file_params(id_format):
    """The cvParams of the source file: native ID format and file format."""
    terms = [id_format.id_format_term, id_format.file_format_term]
    return "\n".join(
        f'          <cvParam cvRef="MS" accession="{accession}" name="{name}"/>'
        for accession, name in filter(None, terms)
    )


def _mzml_document(
    spectra,
    spectrum_list_count,
    source_file_params,
    single_line=False,
    mzml_index="present",
):
    """The mzML document, and the byte offset of each spectrum in it.

    With ``single_line``, every line break and the indentation after it are
    left out, so the whole document is one line (as some converters write it,
    issue #370). Offsets and checksum are computed on the bytes as written.
    Without an mzML index (``mzml_index="absent"``) the root element is
    ``mzML``; otherwise it is ``indexedmzML``, followed by the index.
    """

    def layout(text):
        return re.sub(r"\n *", "", text) if single_line else text

    indexed = mzml_index != "absent"
    header = _HEADER if indexed else _UNINDEXED_HEADER
    indent = "" if single_line else "      "

    document = layout(
        header.format(
            count=spectrum_list_count,
            ms_cv_version=MS_CV_VERSION,
            source_file_params=source_file_params,
        )
    ).encode("utf-8")
    offsets = []
    for position, spectrum in enumerate(spectra):
        document += indent.encode("utf-8")
        offsets.append((spectrum.native_id, len(document)))
        document += layout(_spectrum_xml(position, spectrum)).encode("utf-8")
    spectrum_starts = [offset for _, offset in offsets]
    if not indexed:
        document += layout(_FOOTER).encode("utf-8")
        return document, spectrum_starts
    document += layout(_FOOTER + "  ").encode("utf-8")

    if mzml_index == "malformed":
        offsets = [(native_id, spectrum_starts[0]) for native_id, _ in offsets]
    index_list_offset = len(document)
    index = [
        '<indexList count="1">\n',
        '    <index name="spectrum">\n',
        *(
            f'      <offset idRef="{native_id}">{offset}</offset>\n'
            for native_id, offset in offsets
        ),
        "    </index>\n",
        "  </indexList>\n",
        f"  <indexListOffset>{index_list_offset}</indexListOffset>\n",
        "  <fileChecksum>",
    ]
    document += layout("".join(index)).encode("utf-8")
    # SHA-1 from the start of the file to the end of the fileChecksum open tag.
    checksum = hashlib.sha1(document).hexdigest()
    document += layout(f"{checksum}</fileChecksum>\n</indexedmzML>\n").encode("utf-8")
    return document, spectrum_starts


GSGR_WIDTH = 8
"""Characters per GSGR identifier and per offset, as ``index_gzip`` writes."""

GZIP_HEADER_LENGTH = 10
"""Bytes in a gzip member header without optional fields (RFC 1952)."""


def _scan_number(native_id):
    """The digits at the end of a native ID (a string), or None."""
    match = re.search(r"=([0-9]+)$", native_id)
    return match.group(1) if match else None


def _indexed_gzip(document, spectrum_starts, spectra):
    """``document`` as an indexed gzip file in the GSGR format.

    Laid out as ``pymzml.utils.utils.index_gzip`` lays out a converted mzML
    file, but written here from the format description in
    ``pymzml/utils/GSGW.py`` so the generator doesn't depend on pymzML:

    - one gzip member per block: ``Head`` (everything before the first
      spectrum), one per spectrum, keyed by its scan number, and ``junk``
      (everything after the last spectrum);
    - when a scan number repeats, the index keeps only the last spectrum with
      it, as ``index_gzip`` does;
    - a spectrum whose native ID has no number at the end gets a block but no
      index entry. ``index_gzip`` can't convert such a file at all;
    - the first member's header carries the index in its comment field
      (FCOMMENT set): ``FU\x01``, the identifier and offset widths, then
      each identifier and the file offset of its block's deflate data,
      right-aligned and padded with ``\xac``, ended by ``\x00``.

    Standard gzip readers skip the comment, so the file also decompresses as
    an ordinary multi-member gzip file.
    """
    closing_tag = b"</spectrum>"
    spectrum_end = document.index(closing_tag, spectrum_starts[-1]) + len(closing_tag)
    boundaries = [0, *spectrum_starts, spectrum_end, len(document)]
    identifiers = [
        "Head",
        *(_scan_number(spectrum.native_id) for spectrum in spectra),
        "junk",
    ]
    blocks = [document[start:end] for start, end in itertools.pairwise(boundaries)]

    def header(comment=b""):
        flags = 0x10 if comment else 0x00
        # ID1 ID2 CM FLG MTIME(0) XFL OS(unknown)
        return b"\x1f\x8b\x08" + bytes([flags]) + b"\x00" * 4 + b"\x00\xff" + comment

    def member_body(block):
        compressor = zlib.compressobj(wbits=-zlib.MAX_WBITS)
        deflated = compressor.compress(block) + compressor.flush()
        return deflated + struct.pack("<LL", zlib.crc32(block), len(block))

    def pad(value):
        return str(value).rjust(GSGR_WIDTH, "\xac").encode("latin-1")

    # The comment's length doesn't depend on the offset values (fixed width),
    # so the first member's header length is known before the offsets are:
    # magic bytes and version (3), the two widths (2), the entries, b"\x00".
    indexed = {identifier for identifier in identifiers if identifier is not None}
    comment_length = 3 + 2 + len(indexed) * 2 * GSGR_WIDTH + 1
    position = GZIP_HEADER_LENGTH + comment_length
    offsets = []
    bodies = []
    for block in blocks:
        offsets.append(position)
        body = member_body(block)
        bodies.append(body)
        position += GZIP_HEADER_LENGTH + len(body)
    index = {i: o for i, o in zip(identifiers, offsets) if i is not None}
    comment = (
        b"FU\x01"
        + bytes([GSGR_WIDTH, GSGR_WIDTH])
        + b"".join(pad(i) + pad(o) for i, o in index.items())
        + b"\x00"
    )
    assert len(comment) == comment_length
    members = [header(comment) + bodies[0]]
    members += [header() + body for body in bodies[1:]]
    return b"".join(members)


def _encode_64bit_floats(values):
    return base64.b64encode(struct.pack(f"<{len(values)}d", *values)).decode("ascii")


def _binary_data_array(values, array_param):
    encoded = _encode_64bit_floats(values)
    return (
        f'            <binaryDataArray encodedLength="{len(encoded)}">\n'
        '              <cvParam cvRef="MS" accession="MS:1000523" name="64-bit float"/>\n'
        '              <cvParam cvRef="MS" accession="MS:1000576" name="no compression"/>\n'
        f"              {array_param}\n"
        f"              <binary>{encoded}</binary>\n"
        "            </binaryDataArray>\n"
    )


def _spectrum_xml(position, spectrum):
    spectrum_type = (
        '<cvParam cvRef="MS" accession="MS:1000579" name="MS1 spectrum"/>'
        if spectrum.ms_level == 1
        else '<cvParam cvRef="MS" accession="MS:1000580" name="MSn spectrum"/>'
    )
    mz_array = _binary_data_array(
        spectrum.mz,
        '<cvParam cvRef="MS" accession="MS:1000514" name="m/z array"'
        ' unitCvRef="MS" unitAccession="MS:1000040" unitName="m/z"/>',
    )
    intensity_array = _binary_data_array(
        spectrum.intensity,
        '<cvParam cvRef="MS" accession="MS:1000515" name="intensity array"'
        ' unitCvRef="MS" unitAccession="MS:1000131" unitName="number of counts"/>',
    )
    return (
        f'<spectrum index="{position}" id="{spectrum.native_id}"'
        f' defaultArrayLength="{len(spectrum.mz)}">\n'
        f"        {spectrum_type}\n"
        '        <cvParam cvRef="MS" accession="MS:1000511" name="ms level"'
        f' value="{spectrum.ms_level}"/>\n'
        '        <binaryDataArrayList count="2">\n'
        f"{mz_array}{intensity_array}"
        "        </binaryDataArrayList>\n"
        "      </spectrum>\n"
    )


_HEADER = """\
<?xml version="1.0" encoding="utf-8"?>
<indexedmzML xmlns="http://psi.hupo.org/ms/mzml">
  <mzML version="1.1.0" id="synthetic">
    <cvList count="2">
      <cv id="MS" fullName="Proteomics Standards Initiative Mass Spectrometry Ontology" version="{ms_cv_version}" URI="https://raw.githubusercontent.com/HUPO-PSI/psi-ms-CV/master/psi-ms.obo"/>
      <cv id="UO" fullName="Unit Ontology" URI="http://ontologies.berkeleybop.org/uo.obo"/>
    </cvList>
    <fileDescription>
      <fileContent>
        <cvParam cvRef="MS" accession="MS:1000579" name="MS1 spectrum"/>
        <cvParam cvRef="MS" accession="MS:1000580" name="MSn spectrum"/>
      </fileContent>
      <sourceFileList count="1">
        <sourceFile id="RAW1" name="synthetic.raw" location="file:///synthetic">
{source_file_params}
        </sourceFile>
      </sourceFileList>
    </fileDescription>
    <softwareList count="1">
      <software id="generator" version="1">
        <cvParam cvRef="MS" accession="MS:1000799" name="custom unreleased software tool" value="pymzML test file generator"/>
      </software>
    </softwareList>
    <instrumentConfigurationList count="1">
      <instrumentConfiguration id="IC1">
        <cvParam cvRef="MS" accession="MS:1001911" name="Q Exactive"/>
      </instrumentConfiguration>
    </instrumentConfigurationList>
    <dataProcessingList count="1">
      <dataProcessing id="generation">
        <processingMethod order="0" softwareRef="generator">
          <cvParam cvRef="MS" accession="MS:1000544" name="Conversion to mzML"/>
        </processingMethod>
      </dataProcessing>
    </dataProcessingList>
    <run id="synthetic" defaultInstrumentConfigurationRef="IC1" defaultSourceFileRef="RAW1">
      <spectrumList count="{count}" defaultDataProcessingRef="generation">
"""

# The unindexed document's start: mzML is the root element.
_UNINDEXED_HEADER = _HEADER.replace(
    '<indexedmzML xmlns="http://psi.hupo.org/ms/mzml">\n  <mzML version="1.1.0"',
    '<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0"',
)
assert _UNINDEXED_HEADER != _HEADER

_FOOTER = """\
      </spectrumList>
    </run>
  </mzML>
"""
