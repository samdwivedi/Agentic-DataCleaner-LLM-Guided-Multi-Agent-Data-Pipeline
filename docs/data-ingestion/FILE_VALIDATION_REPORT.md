# File Validation Report

**Module:** [`backend/app/orchestration/file_validation.py`](../../backend/app/orchestration/file_validation.py)  
**Entrypoint:** `validate_uploaded_file(file_path, filename, declared_mime, compute_hash=True) -> ValidationResult`

---

## 1. Multi-Layer Validation Pipeline

Validation executes directly against staged bytes on disk **before** parsing into any DataFrame or saving permanent metadata:

1. **Filename & Extension Hygiene (`sanitize_filename`):**
   - Strips path separators (`/` and `\`), leading dots, and control/illegal characters.
   - Enforces allowlist: `.csv`, `.xlsx`, `.xls`, `.json` (explicitly blocking `.xlsm`, `.exe`, `.bat`, `.sh`, `.dll`, `.pdf`, `.zip`).
2. **Empty Payload Check:**
   - Rejects `0`-byte uploads immediately (`rejection_code="empty_file"`).
3. **MIME Type Cross-Check:**
   - Checks declared browser MIME against format allowlist (`_ALLOWED_MIME_HINTS`, accounting for Windows browser quirks such as `application/vnd.ms-excel` on `.csv`).
   - Hard-rejects blatantly incompatible media/executable MIME classes (`image/*`, `audio/*`, `video/*`, `application/x-msdownload`).
4. **Magic-Byte Security Gate (`_check_dangerous_signature`):**
   - Inspects leading `64` bytes to reject executable/archive/document signatures disguised with dataset extensions:
     - `MZ` (Windows PE/EXE/DLL)
     - `\x7fELF` (Linux ELF)
     - `\xca\xfe\xba\xbe`, `\xcf\xfa\xed\xfe`, `\xfe\xed\xfa\xce`, `\xfe\xed\xfa\xcf` (Mach-O)
     - `%PDF-` (PDF)
     - `#!` (Shell/script)
     - `Rar!`, `7z`, GZIP (`\x1f\x8b\x08`)
5. **Format-Specific Container & Encoding Checks:**
   - **`.xlsx`:** Verifies `PK\x03\x04` ZIP signature, presence of `[Content_Types].xml` and `xl/` entries, absence of `xl/vbaProject.bin`, total uncompressed limit (`<= 1,024 MB`), per-entry decompression ratio (`<= 100:1` above `5 MB`), and opens read-only sheet list with `openpyxl`.
   - **`.xls`:** Distinguishes OLE2 BIFF (`\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1`) from XML/HTML `.xls` exports cleanly.
   - **`.csv`:** Runs BOM + `charset_normalizer` detection on a `256 KB` sample, performs streaming `1 MiB`-chunk UTF-8 verification to reject mid-file binary corruption/NUL bytes without buffering the full file, sniffs delimiter, and enforces column limit (`<= 500`).
   - **`.json`:** Validates text encoding, inspects leading structural tokens (`{`/`[`), supports streaming NDJSON line validation above `25 MB`, classifies structure, and measures max nesting depth.
6. **Immutability Digest:**
   - Computes SHA-256 (`compute_file_sha256`) in `1 MiB` streaming reads and persists `file_sha256` on `PipelineSession`.

---

## 2. Rejection Codes Returned to Users

Every validation failure maps to a structured rejection code and safe user-facing explanation (without stack traces or filesystem paths):

- `unsupported_extension`
- `empty_file`
- `mime_mismatch`
- `executable_blocked`
- `macro_blocked`
- `decompression_bomb`
- `invalid_archive`
- `invalid_encoding`
- `malformed_structure`
- `xls_engine_unavailable`

