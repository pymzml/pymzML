# mzML 1.1 schema

Copied unchanged from the HUPO-PSI mzML repository, used by
`tests/generator/schema_test.py` to validate generated files.

| File | Source | Commit | SHA-256 |
| --- | --- | --- | --- |
| `mzML1.1.0.xsd` | https://github.com/HUPO-PSI/mzML/blob/master/schema/schema_1.1/mzML1.1.0.xsd | `33340a8cdb7ef441e290272d5895d17cc258c5e7` | `141877fd774653617ad1c067533bc74d51e63fb9f19f78558faff50a3e14a206` |
| `mzML1.1.2_idx.xsd` | https://github.com/HUPO-PSI/mzML/blob/master/schema/schema_1.1/mzML1.1.2_idx.xsd | `0ee3af16ff75928a8ad84cba112c03ee13e7684d` | `2496da7d0f66d465a82a903ca71be28013e63a109cbf278a5db20820a194a8b0` |

`mzML1.1.2_idx.xsd` (indexed mzML) includes `mzML1.1.0.xsd` by relative path,
so both files must stay in the same folder.
