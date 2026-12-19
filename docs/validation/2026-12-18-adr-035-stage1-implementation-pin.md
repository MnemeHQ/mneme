# ADR-035 Stage 1 implementation pin record

**Status:** Stage 1 §10 step 1 record. Authorizes nothing further.

This record fulfils charter §5 ("Pin") and §11 artifact 2 ("Pin record") of
`docs/plans/2026-12-18-adr-035-stage1-evaluation-protocol-pilot-charter.md`.
It holds metadata only.

## Pin

| Item | Value |
|------|-------|
| Pinned commit | `bfdcfadd89d7b5ca5e30338e13e0dc3bfd63152d` (charter default) |
| Commit committer timestamp (`SOURCE_DATE_EPOCH`) | `1797644853` |
| Wheel | `mneme_hq-0.12.0-py3-none-any.whl` |
| Wheel SHA-256 | `295e750f6e942f989017e008ce433d080de8fb5b624c6d69d17ffce0c38b0252` |
| Rebuild match | Yes. A second build from the same archive and epoch gave the identical SHA-256 |
| `pip freeze` SHA-256 | `ad7c81d79b8bb17866fdad460cbbd40777dd65a2f43852a805759a6be56062bb` |
| mneme version | `0.12.0` |

## Environment

| Item | Value |
|------|-------|
| CPython | 3.12.10 (tags/v3.12.10:0cc8128, Apr 8 2025, 12:21:36) [MSC v.1943 64 bit (AMD64)] |
| OS | Microsoft Windows 11, version 10.0.26300.10253 |
| pip | 25.0.1 |
| build | 1.6.1 |

## pip freeze

The hash above covers the full `pip freeze` file. In that file the
`mneme-hq` line is a direct-URL reference to the local wheel, with the wheel
SHA-256 given above. It is shown here as `mneme-hq==0.12.0`.

```text
annotated-types==0.8.0
anthropic==2.23.0
anyio==4.16.0
docstring_parser==0.18.0
h11==0.16.0
httpcore2==2.18.1
httpx2==2.18.1
idna==3.22
jiter==0.21.0
mneme-hq==0.12.0
opentelemetry-api==1.46.2
pydantic==2.14.4
pydantic_core==2.50.5
python-dotenv==1.2.4
PyYAML==6.0.5
sniffio==1.3.1
truststore==0.10.5
typing-inspection==0.4.5
typing_extensions==4.16.0
```

## Commands

Run in Git Bash on Windows, with all outputs outside the repository:

```bash
git archive bfdcfadd89d7b5ca5e30338e13e0dc3bfd63152d | tar -x -C <dir>/src
export SOURCE_DATE_EPOCH=$(git show -s --format=%ct bfdcfadd)   # 1797644853
python -m venv <dir>/buildenv
<dir>/buildenv/Scripts/python -m pip install build
<dir>/buildenv/Scripts/python -m build --wheel --outdir <dir>/wheel1 <dir>/src
<dir>/buildenv/Scripts/python -m build --wheel --outdir <dir>/wheel2 <dir>/src
python -m venv <dir>/evalenv
<dir>/evalenv/Scripts/python -m pip install <dir>/wheel1/mneme_hq-0.12.0-py3-none-any.whl
<dir>/evalenv/Scripts/python -m pip freeze > <dir>/pip-freeze.txt
<dir>/evalenv/Scripts/python -c "import mneme; print(mneme.__version__)"
<dir>/evalenv/Scripts/mneme --help
sha256sum wheel1/*.whl wheel2/*.whl pip-freeze.txt build.log > SHA256SUMS
```

## Custody

The private evidence (both wheels, `pip-freeze.txt`, the build and install
logs and `SHA256SUMS`) is held in owner custody, outside the repository.

## Not done

This record does not start any later step. The following are not done:

- pre-authoring
- cases
- labels
- harness
- scoring
