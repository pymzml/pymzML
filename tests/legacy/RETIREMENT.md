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
