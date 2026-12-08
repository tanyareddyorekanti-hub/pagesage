# Security Notes

PageSage includes account-based ownership checks and basic safeguards for a local or portfolio deployment. Do not expose a fresh demo deployment to untrusted public traffic without additional operational controls.

## Included protections

- Passwords are stored as PBKDF2-HMAC-SHA256 hashes with per-password random salts and 310,000 iterations.
- Access tokens are HMAC-SHA256 signed, expire after seven days, and are verified with constant-time signature comparison.
- Document metadata, original PDF, chunks, preview, chat history and delete operations are scoped to the authenticated owner.
- Uploaded filenames are metadata only; files are stored under generated UUID names rather than user-controlled paths.
- Upload size, PDF page count and extracted character count are bounded.
- PDF signature is checked; encrypted PDFs that cannot be opened with an empty password are rejected.
- SQLite uses foreign keys, WAL mode and parameterized SQL. Search terms are normalized and bounded before FTS5 queries.
- The API container runs as a non-root user. Nginx adds `nosniff`, `SAMEORIGIN` and a referrer policy.
- Optional model providers receive only retrieved text passages from the selected document, not the original PDF binary or other users' data.
- Model-generated page citations are filtered against the page numbers retrieved for that request.

## Required before public production use

1. Set a unique, high-entropy `SECRET_KEY` (at least 32 characters) through a secret manager. Never commit `.env` or a real API key.
2. Terminate TLS at a trusted reverse proxy and use HTTPS-only deployment. Protect API and dashboard routes with appropriate network controls.
3. Use secure, HttpOnly, SameSite cookies or another XSS-resistant session strategy instead of browser `localStorage` for access tokens. The current SPA stores the bearer token in localStorage for simplicity.
4. Add rate limiting and abuse controls to registration, login, upload and ask endpoints; consider email verification, password reset, MFA and account/session revocation.
5. Run PDF parsing and OCR in a separately sandboxed worker with CPU, memory, process and wall-clock limits. PDF parsers process untrusted complex files.
6. Add request-body limits and timeouts at the edge, malware scanning if appropriate, and quotas per account for storage, pages and question volume.
7. Configure database/file backups, encryption at rest, retention policies, deletion guarantees, audit logs and recovery drills.
8. Review the threat model for your deployment, including shared-host isolation, dependency scanning and supply-chain pinning.
9. If sending extracted PDF content to a hosted LLM, disclose that data flow to users and apply the provider's privacy, retention and contractual controls.
10. Configure production `CORS_ORIGINS` narrowly and disable open registration if the service is invite-only.

## Data layout

- SQLite database: `DATABASE_PATH` (default `/app/data/pagesage.db` in the container).
- Original PDFs: `DATA_DIR/uploads/<generated-uuid>.pdf`.
- Extracted text chunks, user IDs, page references and chat history are stored in SQLite.

Deleting a document removes its file, database record, chunks, search index records and messages. Backups, filesystem snapshots and external provider logs are outside the application's deletion scope.

## Known limitations

- No OCR is built in; scanned PDFs are marked `needs_ocr`.
- The default retriever uses local lexical full-text search (SQLite FTS5), not semantic embeddings.
- The built-in bearer token is stateless and cannot be revoked individually before expiry; rotate `SECRET_KEY` to invalidate all tokens.
- No per-user rate limiting, email verification, password reset or MFA is included.
- Browser localStorage is vulnerable to token theft if an XSS flaw is introduced. Use a hardened cookie session for production.
- PDF text extraction is bounded by size, pages and extracted characters, but it is not a security sandbox. Isolate it further for public hostile uploads.
