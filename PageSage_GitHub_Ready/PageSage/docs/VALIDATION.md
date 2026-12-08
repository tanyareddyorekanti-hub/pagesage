# Validation record

Validation performed in the build environment on 8 December 2026.

## Completed checks

- Backend and core suite: **35 tests passed** (API, auth, ownership isolation, PDF upload/preview/extraction, FTS retrieval, source citations, honest no-match behavior, summary sampling, deletion, limits, password hashing, access-token validation, production secret validation, and model citation filtering).
- Live HTTP smoke test against a running Uvicorn process: **passed**. The test registered a user, uploaded `samples/sample-research-brief.pdf`, asked a question, validated the response and source-page references, fetched the protected PDF preview, and loaded the saved message history.
- Python compilation: checked with `compileall`.
- Frontend TypeScript/TSX parser transformation: checked for syntax errors with the installed TypeScript compiler API.
- CSS parsing: checked with PostCSS.
- `package.json`, Docker Compose YAML, GitHub Actions YAML and JSON metadata: parsed successfully.
- ZIP integrity and expected project file presence: checked after packaging.

## Not completed in this environment

- The frontend package installation did not complete because the npm registry request timed out. Therefore `npm run typecheck` and `npm run build` could not be executed here.
- Docker is not installed in the build environment. The actual Docker image build and browser-based Docker Compose flow could not be executed here.
- The optional OpenAI and Ollama network integrations were not tested against live provider credentials. The provider-unavailable fallback is covered by automated tests.

These uncompleted checks are explicitly not described as passing. Run `npm install && npm run build` in `frontend/`, then `docker compose up --build` on a Docker-enabled machine before a public deployment.
