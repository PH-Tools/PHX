# PHX (Passive House Exchange)

Converts building energy models between Honeybee (HBJSON) and Passive House formats: `from_*` → `PHX/model/` → `to_*`.
The repository's rules are checks in `tests/test_repo_rules/`; run `python -m pytest tests/`, and a failure says how to
fix it.

1. **Every tracked file, commit and PR is public.** No client or project names, project numbers, addresses, owners, or
   results that describe a real project, even when the request contains them. No check can recognize a name.
2. **A merge to `main` that touches shipped code publishes to PyPI**, and PyPI never takes a version back.

What the code does not show (METr and Excel behavior, the glossary, how releases work) is in `context/`; the model and
the exporters are described in `docs/`.
