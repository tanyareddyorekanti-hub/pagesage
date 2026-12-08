# PageSage API notes

Base path: `/api`. All routes except `/health`, `/auth/register`, `/auth/login` and `/config` require a bearer token.

## Upload

`POST /documents` accepts `multipart/form-data` with a PDF in the `file` field and an optional `title` field. A successful response contains a `document` object with an opaque UUID, page count, selectable-text character count, extraction status and chunk count.

Statuses:
- `ready`: selectable text was extracted and indexed.
- `needs_ocr`: no selectable text was extracted. Upload is stored, but asking questions returns HTTP 422 until OCR support is available.

## Ask

`POST /documents/{id}/ask`

```json
{"question":"What are the main findings?"}
```

Response fields:
- `answer`: answer text with `[p. N]` inline citations where available.
- `answer_mode`: `extractive`, `openai`, `ollama`, or `extractive_fallback`.
- `note`: describes the active answer path or a provider fallback.
- `sources`: retrieved excerpts with one-based page numbers and internal chunk IDs.

## Errors

The API uses standard HTTP status codes and a JSON `detail` field. Common cases include `401` unauthenticated/expired token, `404` document not owned or not found, `409` duplicate PDF, `413` configured upload/page/text limit exceeded, `415` non-PDF content, and `422` unreadable/encrypted/no-text PDF or invalid question.
