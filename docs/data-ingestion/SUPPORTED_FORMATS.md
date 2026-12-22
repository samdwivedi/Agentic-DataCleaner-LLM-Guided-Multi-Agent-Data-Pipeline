# Supported File Formats & Parsing Specifications

**System:** AgenticData V2.0 (`backend/app/orchestration/ingestion.py`, `backend/app/orchestration/file_validation.py`)

Both the frontend upload staging interface ([`IngestionPanel.tsx`](../../frontend/src/components/pipeline/IngestionPanel.tsx)) and backend ingestion pipeline ([`datasets.py`](../../backend/app/api/routes/datasets.py)) enforce the same format policy and size limits.

---

## 1. Officially Supported Formats

| Format | Extensions | Max Size (Default Config) | Encoding / Charset Support | Primary Parser / Engine |
|---|---|---|---|---|
| **CSV** | `.csv` | `1,024 MB` (`AGENTICDATA_MAX_CSV_MB`) | UTF-8, UTF-8-SIG (BOM), UTF-16 LE/BE, Windows-1252 / Latin-1 (auto-detected via `charset_normalizer`) | Streaming Python/Pandas chunks or PyArrow C++ (`pyarrow.csv`) |
| **Excel (OpenXML)** | `.xlsx` | `150 MB` (`AGENTICDATA_MAX_XLSX_MB`) | Binary OpenXML ZIP | `zipfile` bomb pre-check + `openpyxl(..., read_only=True, data_only=True)` |
| **Excel (Legacy)** | `.xls` | `50 MB` (`AGENTICDATA_MAX_XLS_MB`) | OLE2 BIFF8 or XML/HTML table exports | `xlrd` (optional dependency if installed) or `pandas.read_html` / `read_xml` fallback |
| **JSON / NDJSON** | `.json` | `250 MB` (`AGENTICDATA_MAX_JSON_MB`) | UTF-8 / UTF-8-SIG / detected charset | `orjson` / `json` + `pandas.json_normalize` (chunked 5,000-line streaming for NDJSON) |

---

## 2. Format-Specific Behavior & Limitations

### CSV (`.csv`)
- **Delimiter auto-detection (`sniff_csv_delimiter`):** Automatically detects `,`, `;`, `\t` (tab), and `|` delimiters across sampled header/data rows and emits an ingestion warning when non-comma delimiters are normalized to canonical UTF-8 comma-separated CSV.
- **Unicode column & cell normalization:** Preserves Unicode characters throughout canonical serialization and streaming profiling.

### Excel OpenXML (`.xlsx`)
- **Multi-sheet discovery & switching:** Sheet names are extracted in `read_only=True` mode (up to `MAX_XLSX_SHEETS = 50`). Users can switch active sheets via `POST /pipeline/{session_id}/select-sheet` without modifying the immutable original `.xlsx` file.
- **Safety:** Embedded VBA macros (`xl/vbaProject.bin`) are rejected, compression ratios exceeding `100:1` above `5 MB` uncompressed size are blocked, and formulas are read with `data_only=True` without macro or external link execution.
- **Export row ceiling:** Exporting a cleaned dataset to `.xlsx` requires `<= 1,048,575` data rows (Excel worksheet row limit); larger cleaned datasets export via streaming `.csv` or `.parquet`.

### Legacy Excel (`.xls`)
- **Supported variants:**
  1. XML SpreadsheetML and HTML table exports saved with `.xls` extension (parsed safely via `lxml`/`BeautifulSoup`).
  2. Binary OLE2 Compound Document BIFF8 workbooks when optional `xlrd>=2.0.1` is installed in the runtime environment.
- **Known limitation:** In environments where `xlrd` is absent, uploading binary OLE2 `.xls` files returns an explicit `400 Bad Request` (`xls_engine_unavailable`) advising conversion to `.xlsx` or `.csv`, rather than failing mid-pipeline.

### JSON & NDJSON (`.json`)
- **Auto-detected structures:**
  - `records_array`: `[{...}, {...}]`
  - `ndjson`: Newline-delimited JSON objects (`{...}\n{...}`) — normalized in 5,000-record streaming batches for bounded RAM
  - `columnar_dict`: Equal-length arrays keyed by column name (`{"colA": [...], "colB": [...]}`)
  - `wrapped_array:<key>`: Root wrapper object containing array under `data`, `records`, `rows`, `items`, or `results`
  - `nested_object` & `primitive_array`
- **Flattening behavior:** Nested JSON objects (`depth > 2`) are flattened with dot notation (`pandas.json_normalize`) and flagged with an explicit structural warning during ingestion.

