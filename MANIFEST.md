# Do Lakir corpus

A snapshot of everything built here: three books ingested, the knowledge records extracted from them, the engines that read them, and the translation of the 1897 Tamil manual.

- **Built from**: `ab257ecde14695e6b1a08439ca19ce58d779904a` — the archive is committed in the next commit, because a commit cannot contain its own hash and the files it adds
- **Built**: 2026-12-07
- **Files**: 188 plus this manifest, 6.69 MB unpacked, 1.4 MB zipped

## The three books

| Book | Language | Pages read | What was extracted |
| --- | --- | --- | --- |
| *300 Important Combinations*, B. V. Raman, 1947 | English | 350 | 300 yoga rules, 299 with a definition, 191 with structured conditions |
| *Jyotisha-ganita-sastra*, Part One, 1897 | Tamil | 190 | an image-only scan with no text layer, translated into English in 19 files |
| *Palm and Face Reading*, Mari Silva, 2021 | English | 230 | 236 claims, 236 verified against a quote |

Total passages routed to a destination: **714**.

## Where to start

```
do-lakir/README.md                                  the whole build, in order
do-lakir/knowledge/three-hundred-important-combinations/rules.json
do-lakir/knowledge/face-and-palm-2021/rules.json
do-lakir/knowledge/jyotisha-ganita-1897/en/         the translation, 19 files
do-lakir/knowledge/routed_content.json              every passage and where it belongs
three-hundred-important-combinations_ocr.txt        the raw OCR, 7,599 lines
```

Every rule carries `book_id`, `page` and a verbatim `quote`, so any line can be checked against the page it came from. The gaps are listed in `do-lakir/README.md` and in the pull request, not left to be discovered.

## Running the code

```
cd do-lakir
python3 -m unittest discover -s tests        # 286 tests
bash run_all.sh                              # extract, validate, report
```

The council is a separate Mistral Workflow with its own toolchain:

```
cd do-lakir/council
bash tools/uv.sh run --all-packages pytest apps/worker/tests -q    # 41 tests
```

## What is deliberately not in this zip

- **`face-and-palm-2021/chunks.jsonl`** — the whole text of a 2021 in-copyright book. The derived claim records, with page numbers and short quotes, are included; the full text is not. It is one file, and it can be added if you want it.
- **The three original PDFs** — you uploaded them; a downloadable archive is not a reason to redistribute someone else's scan.
- **`node_modules/`, `.venv/`, caches** — rebuildable, not data.

## Every file

| File | Size |
| --- | --- |
| `README_ocr_notes.md` | 2 KB |
| `do-lakir/.gitignore` | 463 B |
| `do-lakir/README.md` | 46 KB |
| `do-lakir/calc/astro.py` | 17 KB |
| `do-lakir/calc/chart.py` | 30 KB |
| `do-lakir/calc/selfcheck.py` | 12 KB |
| `do-lakir/calc/units.py` | 3 KB |
| `do-lakir/council/.agents/skills/capability-workflows/SKILL.md` | 21 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/deploy.md` | 2 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/execution_ids.md` | 6 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/getting-started/core-concepts.mdx` | 7 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/getting-started/installation.mdx` | 4 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/getting-started/introduction.mdx` | 2 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/getting-started/python-sdk.mdx` | 7 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/getting-started/value-proposition.mdx` | 14 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/getting-started/your-first-workflow.mdx` | 3 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/_deployment-patterns.mdx` | 3 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/activities.mdx` | 13 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/assist-workflows-output.mdx` | 15 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/assist-workflows-platform.mdx` | 8 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/assist-workflows.mdx` | 15 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/concurrency.mdx` | 19 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/connectors.mdx` | 12 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/dependency-injection.mdx` | 6 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/diagnostics.md` | 2 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/durable-agents.mdx` | 16 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/error-codes.mdx` | 10 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/external-api-integration.mdx` | 15 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/handling-large-data.mdx` | 5 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/limitations.mdx` | 9 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/local-execution.mdx` | 3 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/managed-deployments.mdx` | 14 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/migration-v2-to-v3.mdx` | 8 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/observability.mdx` | 4 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/payload-encoding.mdx` | 8 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/rate-limiting.mdx` | 3 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/scheduling.mdx` | 6 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/search-keys.mdx` | 6 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/secure-workflows.mdx` | 25 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/signals-queries-updates.mdx` | 6 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/streaming-consumption.mdx` | 14 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/streaming.mdx` | 4 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/testing.md` | 6 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/workflows-exception.mdx` | 6 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/workflows-plugins.mdx` | 9 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/guides/workflows.mdx` | 22 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/identity.md` | 2 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/mistral_mcp.md` | 2 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/pipeline_pattern.md` | 7 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/triage.md` | 4 KB |
| `do-lakir/council/.agents/skills/capability-workflows/references/triggers.md` | 974 B |
| `do-lakir/council/.agents/skills/capability-workflows/references/workflow_testing.md` | 4 KB |
| `do-lakir/council/.agents/skills/capability-workflows/scripts/linting/rules/determinism.yaml` | 9 KB |
| `do-lakir/council/.agents/skills/capability-workflows/scripts/linting/rules/imports.yaml` | 5 KB |
| `do-lakir/council/.agents/skills/capability-workflows/scripts/linting/rules/io.yaml` | 4 KB |
| `do-lakir/council/.agents/skills/capability-workflows/scripts/linting/rules/structure.yaml` | 4 KB |
| `do-lakir/council/.agents/skills/capability-workflows/scripts/test_workflow.py` | 18 KB |
| `do-lakir/council/.dockerignore` | 984 B |
| `do-lakir/council/.env.example` | 1 KB |
| `do-lakir/council/.gitattributes` | 292 B |
| `do-lakir/council/.gitignore` | 1 KB |
| `do-lakir/council/.mistral/capabilities.json` | 460 B |
| `do-lakir/council/.mistral/generated.json` | 44 B |
| `do-lakir/council/.mistral/registries.json` | 284 B |
| `do-lakir/council/.nxignore` | 204 B |
| `do-lakir/council/.python-version` | 5 B |
| `do-lakir/council/apps/worker/project.json` | 439 B |
| `do-lakir/council/apps/worker/pyproject.toml` | 887 B |
| `do-lakir/council/apps/worker/src/worker/__init__.py` | 83 B |
| `do-lakir/council/apps/worker/src/worker/entrypoints/__init__.py` | 0 B |
| `do-lakir/council/apps/worker/src/worker/entrypoints/dev.py` | 754 B |
| `do-lakir/council/apps/worker/src/worker/entrypoints/worker.py` | 2 KB |
| `do-lakir/council/apps/worker/src/worker/workflows/__init__.py` | 101 B |
| `do-lakir/council/apps/worker/src/worker/workflows/council.py` | 19 KB |
| `do-lakir/council/apps/worker/tests/support/http_clients.py` | 706 B |
| `do-lakir/council/apps/worker/tests/test_council.py` | 15 KB |
| `do-lakir/council/apps/worker/tests/test_graceful_shutdown.py` | 2 KB |
| `do-lakir/council/apps/worker/tests/test_repeated_stop_signals.py` | 2 KB |
| `do-lakir/council/bun.lock` | 24 KB |
| `do-lakir/council/bunfig.toml` | 2 KB |
| `do-lakir/council/deploy/docker/Dockerfile.worker` | 4 KB |
| `do-lakir/council/deploy/docker/worker-packages/install.sh` | 910 B |
| `do-lakir/council/mistral.json` | 528 B |
| `do-lakir/council/nx.json` | 606 B |
| `do-lakir/council/package.json` | 3 KB |
| `do-lakir/council/packages/py/cli/pyproject.toml` | 971 B |
| `do-lakir/council/packages/py/cli/src/cli/__init__.py` | 87 B |
| `do-lakir/council/packages/py/cli/src/cli/__main__.py` | 32 B |
| `do-lakir/council/packages/py/cli/src/cli/commands/__init__.py` | 128 B |
| `do-lakir/council/packages/py/cli/src/cli/main.py` | 1 KB |
| `do-lakir/council/packages/py/cli/tests/test_commands.py` | 839 B |
| `do-lakir/council/packages/py/env/pyproject.toml` | 230 B |
| `do-lakir/council/packages/py/env/src/env/__init__.py` | 588 B |
| `do-lakir/council/packages/py/env/src/env/_base.py` | 3 KB |
| `do-lakir/council/packages/py/env/src/env/_mistral_secrets.py` | 10 KB |
| `do-lakir/council/packages/py/env/src/env/app.py` | 1 KB |
| `do-lakir/council/packages/py/env/src/env/gateway.py` | 655 B |
| `do-lakir/council/packages/py/env/src/env/logging.py` | 177 B |
| `do-lakir/council/packages/py/env/src/env/mistral.py` | 214 B |
| `do-lakir/council/packages/py/env/src/env/py.typed` | 0 B |
| `do-lakir/council/packages/py/env/src/env/telemetry.py` | 973 B |
| `do-lakir/council/packages/py/env/src/env/workflows.py` | 2 KB |
| `do-lakir/council/packages/py/env/tests/test_deployed_app_name.py` | 613 B |
| `do-lakir/council/packages/py/utils/pyproject.toml` | 404 B |
| `do-lakir/council/packages/py/utils/src/utils/__init__.py` | 0 B |
| `do-lakir/council/packages/py/utils/src/utils/logging.py` | 3 KB |
| `do-lakir/council/packages/py/utils/src/utils/mistral.py` | 9 KB |
| `do-lakir/council/packages/py/utils/src/utils/py.typed` | 0 B |
| `do-lakir/council/packages/py/utils/src/utils/telemetry.py` | 3 KB |
| `do-lakir/council/packages/py/utils/tests/test_mistral.py` | 12 KB |
| `do-lakir/council/pyproject.toml` | 3 KB |
| `do-lakir/council/tools/install.sh` | 2 KB |
| `do-lakir/council/tools/lib.sh` | 1 KB |
| `do-lakir/council/tools/normalise-lockfiles.sh` | 10 KB |
| `do-lakir/council/tools/shape_audit.py` | 1 KB |
| `do-lakir/council/tools/uv.sh` | 6 KB |
| `do-lakir/council/uv.lock` | 243 KB |
| `do-lakir/knowledge/face-and-palm-2021/book.json` | 1 KB |
| `do-lakir/knowledge/face-and-palm-2021/chapters.json` | 32 KB |
| `do-lakir/knowledge/face-and-palm-2021/rules.json` | 358 KB |
| `do-lakir/knowledge/face-and-palm-2021/stats.json` | 391 B |
| `do-lakir/knowledge/face-and-palm-2021/validation_report.md` | 3 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/book.json` | 2 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/01-front-matter.md` | 3 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/02-introduction-panchanga-elements.md` | 11 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/03-introduction-end-and-contents.md` | 10 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/04-contents-end-and-chapter-1.md` | 10 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/05-abda-ganita-creation-epoch.md` | 8 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/06-yuga-and-era-conversions.md` | 7 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/07-parsi-hijri-and-jupiter-cycle.md` | 6 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/08-vimsati-and-chapter-3-samvatsara.md` | 21 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/09-kali-suddha-dina-six-methods.md` | 22 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/10-parivritti-end-and-chapter-3-months.md` | 24 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/11-chapter-3-months-end-and-chapter-4-weekday-vakkiyas.md` | 18 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/12-candra-turuvam-worked-examples-and-tables.md` | 22 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/13-japita-table-end-notes-and-keta-vakkiyas.md` | 29 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/14-candra-turuvam-second-and-easy-methods-and-japita.md` | 27 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/15-nakshatra-vikaladi-vakkiya-table.md` | 23 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/16-turuvam-third-fourth-fifth-ways-and-japita.md` | 16 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/17-vakkiya-generation-and-solar-sphuta.md` | 16 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/18-nakshatra-computation-and-bala-dvaya.md` | 31 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/en/19-closing-tables-and-truncation.md` | 19 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/glossary.json` | 5 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/ta/ocr_transcript.md` | 338 KB |
| `do-lakir/knowledge/jyotisha-ganita-1897/translation_report.md` | 34 KB |
| `do-lakir/knowledge/routed_content.json` | 875 KB |
| `do-lakir/knowledge/three-hundred-important-combinations/book.json` | 524 B |
| `do-lakir/knowledge/three-hundred-important-combinations/chapters.json` | 5 KB |
| `do-lakir/knowledge/three-hundred-important-combinations/chunks.jsonl` | 579 KB |
| `do-lakir/knowledge/three-hundred-important-combinations/extraction_stats.json` | 555 B |
| `do-lakir/knowledge/three-hundred-important-combinations/rules.json` | 2.39 MB |
| `do-lakir/knowledge/three-hundred-important-combinations/stats.json` | 1 KB |
| `do-lakir/knowledge/three-hundred-important-combinations/validation_records.jsonl` | 79 KB |
| `do-lakir/knowledge/three-hundred-important-combinations/validation_report.md` | 5 KB |
| `do-lakir/personal/api.py` | 9 KB |
| `do-lakir/personal/bind.py` | 53 KB |
| `do-lakir/personal/cli.py` | 10 KB |
| `do-lakir/personal/context.py` | 16 KB |
| `do-lakir/personal/distribution.py` | 14 KB |
| `do-lakir/personal/load_postgres.py` | 7 KB |
| `do-lakir/personal/store.py` | 9 KB |
| `do-lakir/pipeline/audit_all.py` | 5 KB |
| `do-lakir/pipeline/claim_extract.py` | 25 KB |
| `do-lakir/pipeline/common.py` | 15 KB |
| `do-lakir/pipeline/council_feed.py` | 6 KB |
| `do-lakir/pipeline/extract_rules.py` | 26 KB |
| `do-lakir/pipeline/ingest.py` | 6 KB |
| `do-lakir/pipeline/intake.py` | 11 KB |
| `do-lakir/pipeline/llm.py` | 6 KB |
| `do-lakir/pipeline/load_postgres.py` | 9 KB |
| `do-lakir/pipeline/route_content.py` | 14 KB |
| `do-lakir/pipeline/translate.py` | 9 KB |
| `do-lakir/pipeline/translation_audit.py` | 8 KB |
| `do-lakir/pipeline/validate.py` | 12 KB |
| `do-lakir/profiles/face-and-palm-2021.json` | 979 B |
| `do-lakir/run_all.sh` | 400 B |
| `do-lakir/run_claims.sh` | 456 B |
| `do-lakir/schema/personal_sqlite.sql` | 2 KB |
| `do-lakir/schema/schema.sql` | 9 KB |
| `do-lakir/search/query.py` | 8 KB |
| `do-lakir/tests/test_calc.py` | 15 KB |
| `do-lakir/tests/test_claims.py` | 9 KB |
| `do-lakir/tests/test_council_feed.py` | 7 KB |
| `do-lakir/tests/test_intake.py` | 8 KB |
| `do-lakir/tests/test_personal.py` | 53 KB |
| `do-lakir/tests/test_route_content.py` | 9 KB |
| `do-lakir/tests/test_translation_audit.py` | 6 KB |
| `three-hundred-important-combinations_ocr.txt` | 446 KB |
