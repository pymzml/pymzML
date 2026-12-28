# Legacy test retirement checklist

Maps legacy tests to the new tests that cover their behaviour. #459 deletes
legacy tests according to this list; modules not listed are not mapped yet.

## MS-Numpress (#451)

New tests: `tests/unit/numpress_vectors_test.py`. They cover `pynumpress` only,
because the pure-Python implementation (`pymzml/ms_numpress.py`) is to be removed
in #423. Until then the legacy tests are all that covers it.

### `main_ms_numpress_ext_test.py` (pynumpress): can be deleted

| Legacy test | Covered by |
| --- | --- |
| `test_encode_slof` | `test_encode_slof`, `test_optimal_slof_fixed_point` |
| `test_decode_slof` | `test_decode_slof` |
| `test_encode_decode_slof` | `test_encode_slof` + `test_decode_slof` |
| `test_encode_pic_i_data` | `test_encode_pic` |
| `test_decode_pic_i_data` | `test_decode_pic` |
| `test_encode_decode_pic` | `test_encode_pic` + `test_decode_pic` |
| `test_encode_linear` | `test_encode_linear`, `test_optimal_linear_fixed_point` |
| `test_decode_linear` | `test_decode_linear` |
| `test_encode_decode_linear` | `test_encode_linear` + `test_decode_linear` |
| `test_encode_decode_self_mz` | `test_encode_linear` + `test_decode_linear` |

### `numpress_spectrum_test.py` (through the reader)

| Legacy test | Covered by |
| --- | --- |
| `test_numpress_spectra` | `test_read_linear_spectrum`, `test_read_pic_spectrum`, `test_read_slof_spectrum` (each plain and zlib), `test_read_spectrum_with_a_codec_per_array`: can be deleted |
| `test_numpress_spectra_python_fallback` | nothing: delete with the pure-Python implementation (#423) |

### `main_ms_numpress_test.py` (pure Python): delete with #423

The codec tests duplicate the pynumpress ones above. The integer and fixed-point
tests (`test_enc_int_*`, `test_dec_int_*`, `test_encodeInt_*`, `test_encode_4096`,
`test_encode_decode_int`, `test_encode_decode_fixed_point`) call private helpers
of the pure-Python implementation and need no replacement.

## Access journeys (#443)

New tests: `tests/journeys/access_test.py`, on a generated plain file with an
mzML index and Thermo native IDs.

### `iterate_after_getitem_test.py`: can be deleted

| Legacy test | Covered by |
| --- | --- |
| `test_iteration_after_getitem_yields_all_spectra` | `test_iteration_after_access_by_scan_number_yields_every_spectrum` (same integer key lookup through the mzML index), also `test_iteration_after_access_by_native_id_yields_every_spectrum` and `test_random_access_during_iteration_does_not_disturb_it` |

## Access journeys over all containers (#444)

The journeys in `tests/journeys/access_test.py` also run over gzip, indexed
gzip (GSGR index) and in-memory bytes (with line breaks, and single-line).

### `file_io_standard_gzip_test.py`: can be deleted

| Legacy test | Covered by |
| --- | --- |
| `test_getitem_5` | `test_integer_key_is_the_scan_number[gzip-…]` |
| `test_getitem_tic` | `test_access_by_id_returns_that_chromatogram[gzip-TIC]` (#448) |

### `file_io_indexed_gzip_test.py`: can be deleted

| Legacy test | Covered by |
| --- | --- |
| `test_build_index` | `test_integer_key_is_the_scan_number[indexed_gzip-…]`, which reads through the GSGR index (the legacy test only checks that `offset_dict` is not `None`) |
| `test_getitem_5` | `test_integer_key_is_the_scan_number[indexed_gzip-…]` |
| `test_getitem_tic` | `test_access_by_id_returns_that_chromatogram[indexed_gzip-TIC]` (#448) |

## OpenMS expected values (#452)

New tests: `tests/unit/openms_expected_test.py`, which compare arrays and
metadata of `example.mzML`, `mini.chrom.mzML` and `mini_numpress.chrom.mzML`
(each plain, gzip and indexed gzip) with OpenMS.

### `chromatogram_properties_test.py`: partly covered

| Legacy test | Covered by |
| --- | --- |
| `test_chromatogram_type` | `test_chromatogram_type` |
| `test_precursor_mz` | `test_chromatogram_precursor_and_product` |
| `test_product_mz` | `test_chromatogram_precursor_and_product` |
| `test_all_chromatograms` | `test_chromatogram_type`, `test_chromatogram_precursor_and_product`, `test_chromatogram_time_array`, `test_chromatogram_intensity_array` |
| `test_polarity` | nothing yet: OpenMS reports no chromatogram polarity, and none of the files has one |
| `test_get_chromatogram_properties` | nothing yet |

## Access journeys over mzML index states (#445)

The journeys in `tests/journeys/access_test.py` also run on files without an
mzML index (opened with `build_index_from_scratch=True`) and with a malformed
one, in every container. `tests/journeys/spectrum_count_test.py` records that
`get_spectrum_count()` returns the header count.

`tests/data/example.mzML` and its copies (`.gz`, `.idx.gz` and `bla.idx.gz`)
now declare 11 spectra (was 2918), the number they hold; `test_get_spec_count`
was updated to match, and the OpenMS expected values were regenerated (only
their checksum changed).

### `main_reader_test.py`: keep (other tests not mapped yet)

| Legacy test | Covered by |
| --- | --- |
| `test_get_spec_count` | `test_spectrum_count_is_the_count_declared_in_the_header`, which tells the header count from the spectra in the file |

## Access journeys over native ID formats (#446)

The journeys in `tests/journeys/access_test.py` also run over every native ID
format the generator writes. Access by scan number runs only on the formats where
it is unique.

No legacy test is replaced. `test_read_custom_regex` in `main_reader_test.py`
also reads custom native IDs, but it tests `Reader(index_regex=...)`, which the
journeys don't use.

## Chromatogram access and context manager (#448)

New tests: `tests/journeys/chromatogram_test.py` and
`tests/journeys/context_manager_test.py`, on a generated file with five spectra,
a TIC and an SRM chromatogram, in every container and mzML index state, with LF
and CRLF line endings (#447). The
`test_getitem_tic` tests of the two gzip modules are mapped above (#444).

### `access_spectra_and_chromatograms_test.py`: partly covered

Its file has chromatograms but no spectra, so `test_get_spectrum_method` and
`test_skip_chromatogram_parameter` always skip themselves.

| Legacy test | Covered by |
| --- | --- |
| `test_skip_chromatogram_parameter` | `test_iteration_yields_chromatograms_after_the_spectra_when_asked`, `test_iteration_skips_chromatograms_by_default` |
| `test_get_chromatogram_method` | access by ID: `test_access_by_id_returns_that_chromatogram`. By position: only as strict xfails (#502), because the generated file has spectra; keep until #502 is fixed |
| `test_get_spectrum_method` | nothing yet |
| `test_chromatogram_index_out_of_range`, `test_chromatogram_invalid_identifier` | nothing yet |

### `main_reader_test.py`: keep (other tests not mapped yet)

`test_chrom_count_spec_file` asserts that the chromatogram count of a file with
spectra is `None`. That is bug #502, so fixing it means updating that test.
`test_chrom_count_chrom_file` reads the count of a file without spectra, which
the generator does not write: not covered.

## GSGR format (#449)

New tests: `tests/journeys/gsgr_round_trip_test.py`, which converts generated
files with `index_gzip` (which writes them with `GSGW`) and reads them back
through `Reader`. The access, chromatogram and context manager journeys also run
with a malformed GSGR index.

### `file_io_indexed_gzip_writer_test.py`: can be deleted

These tests check header bytes, private methods and attributes of `GSGW`. The
new tests check that what it writes can be read.

| Legacy test | Covered by |
| --- | --- |
| `test_write_gen_header_index` | `test_random_access_does_not_read_the_spectra_before`, which needs the header that marks the file as indexed. The XFL and OS bytes are not covered; pymzML ignores them |
| `test_allocate_index_bytes`, `test_write_index` | `test_every_spectrum_is_read_back_by_scan_number`, which needs the reserved space and the index to be right |
| `test_write_gen_header_no_index`, `test_write_data`, `test_add_data` | `test_iteration_yields_every_spectrum_once_in_file_order[thermo]`, which decompresses every block with the standard library, checksums included. The XFL and OS bytes are not covered |
| `test_init` | nothing: it only checks attributes set in the constructor |

## Decoding through the reader (#450)

New tests: `tests/journeys/decoding_test.py`, which reads generated spectra with
known arrays back through `Spectrum`, as 32-bit and 64-bit floats, uncompressed
and zlib-compressed.

### `main_spec_test.py`: keep (other tests not mapped yet)

| Legacy test | Covered by |
| --- | --- |
| `test_decode_to_numpy` | `test_mz_and_intensity_arrays_are_the_arrays_written[32bit-none]`, through the public API |
| `test_peaks` | `test_raw_peaks_pair_the_arrays_written` |
| `test_mz`, `test_i` | reading: `test_mz_and_intensity_arrays_are_the_arrays_written`. Setting `mz` and `i`, the only thing they assert, is not covered yet |

### `utils_decoder_test.py`: can be deleted

Every test in it is commented out.
