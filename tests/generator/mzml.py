"""Synthetic mzML files with known contents, for tests.

:func:`write_mzml` writes an mzML file for one file variant and returns, next to
its path, the spectra and chromatograms it contains, so a test can compare what
pymzML reads with what was written.

Every container is written (issue #444): plain, gzip, indexed gzip (GSGR index)
and in-memory bytes, each optionally as a single-line document. The mzML index
is present, absent or malformed (issue #445), and the native IDs follow one of
:data:`NATIVE_ID_FORMATS` (issue #446). The GSGR index of an indexed gzip file is
valid or malformed (issue #449). A file holds chromatograms, including a TIC, on
request (issue #448). Binary arrays are 32-bit or 64-bit floats, uncompressed or
zlib-compressed (issue #450). Lines end in LF or CRLF (issue #447).

A deliberately broken file (a malformed mzML index, or custom native IDs) is
labelled with ``SyntheticFile.schema_valid`` false and is exempt from schema
validation. A malformed GSGR index is labelled by ``SyntheticFile.gsgr_index``
only: the mzML document in such a file is intact.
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
``StandardMzml._build_index``); the index still names every spectrum and
chromatogram.
"""

GSGR_INDEX_STATES = ("valid", "malformed")
"""Every GSGR index state :func:`write_mzml` writes (indexed gzip only).

``"malformed"`` breaks the GSGR index the way ``"malformed"`` breaks the mzML
index: it has the same entries as a valid one, but every offset is that of the first
spectrum's block. The blocks themselves are intact.
"""

LINE_ENDINGS = {"lf": "\n", "crlf": "\r\n"}
"""Every line ending :func:`write_mzml` writes, by name."""

PRECISIONS = {
    32: ("MS:1000521", "32-bit float"),
    64: ("MS:1000523", "64-bit float"),
}
"""Every float precision :func:`write_mzml` writes, with its PSI-MS term."""

COMPRESSIONS = {
    "none": ("MS:1000576", "no compression"),
    "zlib": ("MS:1000574", "zlib compression"),
}
"""Every compression :func:`write_mzml` writes, with its PSI-MS term."""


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
    # PSI-MS has no term for them; "no nativeID format" is the closest one.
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
class Encoding:
    """How a file's binary arrays are written."""

    precision: int
    compression: str


@dataclass(frozen=True)
class SyntheticSpectrum:
    """A spectrum as the generator wrote it."""

    native_id: str
    ms_level: int
    mz: tuple[float, ...]
    intensity: tuple[float, ...]


@dataclass(frozen=True)
class SyntheticChromatogram:
    """A chromatogram as the generator wrote it. Times are in minutes.

    ``type_term`` is the PSI-MS accession and name of the chromatogram type.
    """

    native_id: str
    type_term: tuple[str, str]
    time: tuple[float, ...]
    intensity: tuple[float, ...]


@dataclass(frozen=True)
class SyntheticFile:
    """A generated file and the spectra and chromatograms in it, in file order.

    ``path`` is ``None`` for the ``"bytes"`` container, which is never written
    to disk; ``content`` is the file's bytes as written, for every container.
    ``mzml_index`` is one of :data:`MZML_INDEX_STATES`, ``native_id_format``
    one of :data:`NATIVE_ID_FORMATS`. ``gsgr_index`` is one of
    :data:`GSGR_INDEX_STATES`, and means something for ``"indexed_gzip"`` only.
    ``line_ending`` is one of :data:`LINE_ENDINGS`, and means nothing for a
    single-line document.
    """

    path: Path | None
    content: bytes
    spectra: tuple[SyntheticSpectrum, ...]
    mzml_index: str = "present"
    native_id_format: str = "thermo"
    chromatograms: tuple[SyntheticChromatogram, ...] = ()
    gsgr_index: str = "valid"
    line_ending: str = "lf"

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


def _default_peaks(count):
    """The m/z and intensity arrays of ``count`` spectra.

    Every spectrum has its own peaks, so a test can tell from the arrays alone
    which spectrum it got.
    """
    return [
        (
            (100.0 + number, 200.5 + number, 300.25 + number),
            (10.0 * number, 20.0 * number, 5.0),
        )
        for number in range(1, count + 1)
    ]


def _spectra(native_ids, peaks):
    """One spectrum per native ID, alternating MS1 and MS2."""
    return tuple(
        SyntheticSpectrum(
            native_id=native_id,
            ms_level=1 if number % 2 else 2,
            mz=tuple(mz),
            intensity=tuple(intensity),
        )
        for number, (native_id, (mz, intensity)) in enumerate(
            zip(native_ids, peaks, strict=True), start=1
        )
    )


def _chromatograms(spectra):
    """The TIC of ``spectra``, and an SRM chromatogram named as msconvert does.

    The two differ in length and values, so a test can tell from the arrays
    alone which chromatogram it got.
    """
    return (
        SyntheticChromatogram(
            native_id="TIC",
            type_term=("MS:1000235", "total ion current chromatogram"),
            time=tuple(0.5 * number for number in range(1, len(spectra) + 1)),
            intensity=tuple(sum(spectrum.intensity) for spectrum in spectra),
        ),
        SyntheticChromatogram(
            native_id="SRM SIC 500.25,200.5",
            type_term=("MS:1001473", "selected reaction monitoring chromatogram"),
            time=(0.25, 0.75, 1.25),
            intensity=(7.0, 70.0, 14.0),
        ),
    )


def write_mzml(
    directory,
    container="plain",
    single_line=False,
    mzml_index="present",
    native_id_format="thermo",
    spectrum_list_count=None,
    chromatograms=False,
    gsgr_index="valid",
    precision=64,
    compression="none",
    peaks=None,
    line_ending="lf",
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
        chromatograms (bool): write a TIC and an SRM chromatogram after the
            spectra.
        gsgr_index (str): one of :data:`GSGR_INDEX_STATES`. Only the
            ``"indexed_gzip"`` container has a GSGR index to malform.
        precision (int): one of :data:`PRECISIONS`, the bits per float in every
            binary array. With 32, every value (also the TIC's sums, with
            ``chromatograms``) must be one that a 32-bit float holds exactly,
            so that the file holds what ``spectra`` says.
        compression (str): one of :data:`COMPRESSIONS`, for every binary array.
        peaks (sequence or None): the m/z array and the intensity array of each
            spectrum, in file order, one pair per native ID. Defaults to three
            peaks per spectrum.
        line_ending (str): one of :data:`LINE_ENDINGS`, for every line of the
            mzML document. A ``single_line`` document has none to choose.

    Returns:
        SyntheticFile: the path written, the file's bytes, the spectra and the
            chromatograms.
    """
    if mzml_index not in MZML_INDEX_STATES:
        raise ValueError(f"unknown mzML index state: {mzml_index!r}")
    if native_id_format not in NATIVE_ID_FORMATS:
        raise ValueError(f"unknown native ID format: {native_id_format!r}")
    if gsgr_index not in GSGR_INDEX_STATES:
        raise ValueError(f"unknown GSGR index state: {gsgr_index!r}")
    if gsgr_index == "malformed" and container != "indexed_gzip":
        raise ValueError(f"container {container!r} has no GSGR index")
    if precision not in PRECISIONS:
        raise ValueError(f"unknown precision: {precision!r}")
    if compression not in COMPRESSIONS:
        raise ValueError(f"unknown compression: {compression!r}")
    if line_ending not in LINE_ENDINGS:
        raise ValueError(f"unknown line ending: {line_ending!r}")
    if single_line and line_ending != "lf":
        raise ValueError("a single-line document has no line endings")
    id_format = NATIVE_ID_FORMATS[native_id_format]
    native_ids = id_format.native_ids
    if peaks is None:
        peaks = _default_peaks(len(native_ids))
    if len(peaks) != len(native_ids):
        raise ValueError(f"peaks for {len(native_ids)} spectra needed: {len(peaks)}")
    if any(len(mz) != len(intensity) for mz, intensity in peaks):
        raise ValueError("m/z and intensity arrays must have the same length")
    spectra = _spectra(native_ids, peaks)
    if spectrum_list_count is None:
        spectrum_list_count = len(spectra)
    written_chromatograms = _chromatograms(spectra) if chromatograms else ()
    document, spectrum_starts, chromatogram_starts = _mzml_document(
        spectra,
        written_chromatograms,
        spectrum_list_count,
        source_file_params=_source_file_params(id_format),
        encoding=Encoding(precision, compression),
        single_line=single_line,
        mzml_index=mzml_index,
        line_ending=line_ending,
    )
    if container == "plain":
        name, content = "synthetic.mzML", document
    elif container == "gzip":
        name, content = "synthetic.mzML.gz", gzip.compress(document, mtime=0)
    elif container == "indexed_gzip":
        name = "synthetic.mzML.gz"
        content = _indexed_gzip(
            document,
            spectrum_starts,
            spectra,
            chromatogram_starts,
            written_chromatograms,
            gsgr_index=gsgr_index,
        )
    elif container == "bytes":
        name, content = None, document
    else:
        raise ValueError(f"unknown container: {container!r}")
    path = None
    if name is not None:
        path = Path(directory) / name
        path.write_bytes(content)
    return SyntheticFile(
        path=path,
        content=content,
        spectra=spectra,
        mzml_index=mzml_index,
        native_id_format=native_id_format,
        chromatograms=written_chromatograms,
        gsgr_index=gsgr_index,
        line_ending=line_ending,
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
    chromatograms,
    spectrum_list_count,
    source_file_params,
    encoding,
    single_line=False,
    mzml_index="present",
    line_ending="lf",
):
    """The mzML document, and the byte offsets of its spectra and chromatograms.

    With ``single_line``, every line break and all indentation are left
    out, so the whole document is one line (as some converters write it,
    issue #370); otherwise every line ends in ``line_ending``. Offsets and
    checksum are computed on the bytes as written.
    Without an mzML index (``mzml_index="absent"``) the root element is
    ``mzML``; otherwise it is ``indexedmzML``, followed by the index.
    """

    def layout(text):
        if single_line:
            return re.sub(r"^ +|\n *", "", text)
        return text.replace("\n", LINE_ENDINGS[line_ending])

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

    def append_elements(elements, element_xml):
        """Add the elements to the document; return where each one starts."""
        nonlocal document
        starts = []
        for position, element in enumerate(elements):
            document += indent.encode("utf-8")
            starts.append(len(document))
            document += layout(element_xml(position, element, encoding)).encode("utf-8")
        return starts

    spectrum_starts = append_elements(spectra, _spectrum_xml)
    document += layout(_SPECTRUM_LIST_END).encode("utf-8")
    chromatogram_starts = []
    if chromatograms:
        list_start = _CHROMATOGRAM_LIST_START.format(count=len(chromatograms))
        document += layout(list_start).encode("utf-8")
        chromatogram_starts = append_elements(chromatograms, _chromatogram_xml)
        document += layout(_CHROMATOGRAM_LIST_END).encode("utf-8")
    if not indexed:
        document += layout(_FOOTER).encode("utf-8")
        return document, spectrum_starts, chromatogram_starts
    document += layout(_FOOTER + "  ").encode("utf-8")

    def index_xml(name, elements, starts):
        if mzml_index == "malformed":
            starts = [spectrum_starts[0]] * len(starts)
        return [
            f'    <index name="{name}">\n',
            *(
                f'      <offset idRef="{element.native_id}">{start}</offset>\n'
                for element, start in zip(elements, starts, strict=True)
            ),
            "    </index>\n",
        ]

    index_list_offset = len(document)
    index = [
        f'<indexList count="{2 if chromatograms else 1}">\n',
        *index_xml("spectrum", spectra, spectrum_starts),
        *(
            index_xml("chromatogram", chromatograms, chromatogram_starts)
            if chromatograms
            else []
        ),
        "  </indexList>\n",
        f"  <indexListOffset>{index_list_offset}</indexListOffset>\n",
        "  <fileChecksum>",
    ]
    document += layout("".join(index)).encode("utf-8")
    # SHA-1 from the start of the file to the end of the fileChecksum open tag.
    checksum = hashlib.sha1(document).hexdigest()
    document += layout(f"{checksum}</fileChecksum>\n</indexedmzML>\n").encode("utf-8")
    return document, spectrum_starts, chromatogram_starts


GSGR_WIDTH = 8
"""Characters per GSGR identifier and per offset, ``index_gzip``'s default."""

GZIP_HEADER_LENGTH = 10
"""Bytes in a gzip member header without optional fields (RFC 1952)."""


def _gsgr_identifier(native_id):
    """The digits at the end of a native ID (a string), or None."""
    match = re.search(r"=([0-9]+)$", native_id)
    return match.group(1) if match else None


def _indexed_gzip(
    document,
    spectrum_starts,
    spectra,
    chromatogram_starts,
    chromatograms,
    gsgr_index="valid",
):
    """``document`` as an indexed gzip file in the GSGR format.

    Laid out as ``pymzml.utils.utils.index_gzip`` lays out a converted mzML
    file, but written here from the format description in
    ``pymzml/utils/GSGW.py`` so the generator doesn't depend on pymzML:

    - one gzip member per block: ``Head`` (everything before the first
      spectrum), one per spectrum, keyed by its scan number, and ``junk``
      (everything after the last spectrum). In a file with chromatograms,
      ``junk`` ends where the first one starts; then come one member per
      chromatogram, keyed by its ID, and ``tail`` (everything after the last);
    - when a scan number repeats, the index keeps only the last spectrum with
      it, as ``index_gzip`` does;
    - a spectrum whose native ID has no number at the end gets a block but no
      index entry. ``index_gzip`` can't convert such a file at all;
    - the first member's header carries the index in its comment field
      (FCOMMENT set): ``FU\x01``, the identifier and offset widths, then
      each identifier and the file offset of its block's deflate data,
      right-aligned and padded with ``\xac``, ended by ``\x00``. Both widths
      are those of the longest identifier if that is longer than 8.
      ``index_gzip`` doesn't widen them itself: with its default ``idx_len=8``
      a longer chromatogram ID breaks the index, so the caller has to pass the
      right ``idx_len``.

    With ``gsgr_index="malformed"`` every offset in the index is that of the
    first spectrum's block; everything else is the same.

    Standard gzip readers skip the comment, so the file also decompresses as
    an ordinary multi-member gzip file.
    """

    def element_end(start, tag):
        closing_tag = f"</{tag}>".encode()
        return document.index(closing_tag, start) + len(closing_tag)

    boundaries = [0, *spectrum_starts, element_end(spectrum_starts[-1], "spectrum")]
    identifiers = [
        "Head",
        *(_gsgr_identifier(spectrum.native_id) for spectrum in spectra),
        "junk",
    ]
    if chromatograms:
        boundaries += chromatogram_starts
        boundaries.append(element_end(chromatogram_starts[-1], "chromatogram"))
        identifiers += [chromatogram.native_id for chromatogram in chromatograms]
        identifiers.append("tail")
    boundaries.append(len(document))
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
        return str(value).rjust(width, "\xac").encode("latin-1")

    # The comment's length doesn't depend on the offset values (fixed width),
    # so the first member's header length is known before the offsets are:
    # magic bytes and version (3), the two widths (2), the entries, b"\x00".
    indexed = {identifier for identifier in identifiers if identifier is not None}
    width = max(GSGR_WIDTH, *map(len, indexed))
    comment_length = 3 + 2 + len(indexed) * 2 * width + 1
    position = GZIP_HEADER_LENGTH + comment_length
    offsets = []
    bodies = []
    for block in blocks:
        offsets.append(position)
        body = member_body(block)
        bodies.append(body)
        position += GZIP_HEADER_LENGTH + len(body)
    if gsgr_index == "malformed":
        _head, first_spectrum, *_ = offsets
        offsets = [first_spectrum] * len(offsets)
    index = {i: o for i, o in zip(identifiers, offsets) if i is not None}
    comment = (
        b"FU\x01"
        + bytes([width, width])
        + b"".join(pad(i) + pad(o) for i, o in index.items())
        + b"\x00"
    )
    assert len(comment) == comment_length
    members = [header(comment) + bodies[0]]
    members += [header() + body for body in bodies[1:]]
    return b"".join(members)


def _encode(values, encoding):
    """``values`` as the text of a ``binary`` element."""
    layout = f"<{len(values)}{'f' if encoding.precision == 32 else 'd'}"
    try:
        data = struct.pack(layout, *values)
        exact = struct.unpack(layout, data) == tuple(values)
    except OverflowError:
        exact = False
    if not exact:
        _accession, name = PRECISIONS[encoding.precision]
        raise ValueError(f"not every value fits a {name} exactly: {values}")
    if encoding.compression == "zlib":
        data = zlib.compress(data)
    return base64.b64encode(data).decode("ascii")


def _binary_data_array(values, array_param, encoding):
    encoded = _encode(values, encoding)
    encoding_params = "".join(
        f'              <cvParam cvRef="MS" accession="{accession}" name="{name}"/>\n'
        for accession, name in (
            PRECISIONS[encoding.precision],
            COMPRESSIONS[encoding.compression],
        )
    )
    return (
        f'            <binaryDataArray encodedLength="{len(encoded)}">\n'
        f"{encoding_params}"
        f"              {array_param}\n"
        f"              <binary>{encoded}</binary>\n"
        "            </binaryDataArray>\n"
    )


def _spectrum_xml(position, spectrum, encoding):
    spectrum_type = (
        '<cvParam cvRef="MS" accession="MS:1000579" name="MS1 spectrum"/>'
        if spectrum.ms_level == 1
        else '<cvParam cvRef="MS" accession="MS:1000580" name="MSn spectrum"/>'
    )
    mz_array = _binary_data_array(
        spectrum.mz,
        '<cvParam cvRef="MS" accession="MS:1000514" name="m/z array"'
        ' unitCvRef="MS" unitAccession="MS:1000040" unitName="m/z"/>',
        encoding,
    )
    intensity_array = _binary_data_array(
        spectrum.intensity,
        '<cvParam cvRef="MS" accession="MS:1000515" name="intensity array"'
        ' unitCvRef="MS" unitAccession="MS:1000131" unitName="number of counts"/>',
        encoding,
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


def _chromatogram_xml(position, chromatogram, encoding):
    accession, name = chromatogram.type_term
    time_array = _binary_data_array(
        chromatogram.time,
        '<cvParam cvRef="MS" accession="MS:1000595" name="time array"'
        ' unitCvRef="UO" unitAccession="UO:0000031" unitName="minute"/>',
        encoding,
    )
    intensity_array = _binary_data_array(
        chromatogram.intensity,
        '<cvParam cvRef="MS" accession="MS:1000515" name="intensity array"'
        ' unitCvRef="MS" unitAccession="MS:1000131" unitName="number of counts"/>',
        encoding,
    )
    return (
        f'<chromatogram index="{position}" id="{chromatogram.native_id}"'
        f' defaultArrayLength="{len(chromatogram.time)}">\n'
        f'        <cvParam cvRef="MS" accession="{accession}" name="{name}"/>\n'
        '        <binaryDataArrayList count="2">\n'
        f"{time_array}{intensity_array}"
        "        </binaryDataArrayList>\n"
        "      </chromatogram>\n"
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

_SPECTRUM_LIST_END = "      </spectrumList>\n"

_CHROMATOGRAM_LIST_START = (
    '      <chromatogramList count="{count}" defaultDataProcessingRef="generation">\n'
)

_CHROMATOGRAM_LIST_END = "      </chromatogramList>\n"

_FOOTER = """\
    </run>
  </mzML>
"""
