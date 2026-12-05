# ADR 0001: Example storage boundary (synthetic fixture)

Status: Accepted

This file is a synthetic fixture for the Mneme OA-MVP publication contract tests.
It does not describe any real project.

## Decision

The example service stores records only through the storage adapter module,
so that the storage engine can be replaced in one place.
The web layer calls the service layer and never reads the database directly.

## Consequences

A lint rule named example-no-db-in-web flags direct database imports in the web layer.
