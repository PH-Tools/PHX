# PHX coding standards

What a check enforces is not repeated here: formatting and imports (CI `Lint` job), and the architecture, docs,
drop-down and fixture rules (`tests/test_repo_rules/`, `tests/test_PHPP/test_dropdown_options.py`). This page holds
what needs judgment.

- **Commits and PR titles:** `fix(to_METr_JSON): ...`, `feat(PHPP): ...`. PR titles become the release notes. They do
  not set the version.
- **A new conversion behavior** gets an end-to-end case in `tests/reference_exports.py`, not only unit tests.
- **Reference and golden files:** rewrite them (`python -m tests.reference_exports`,
  `scripts/perf/record_replay_fixture.py`) only when the output is meant to change, and review the diff.
- **ID numbers:** a new class that other objects refer to by number allocates through a named entry in
  `PHX/model/identity.py`, and the exporters' identity validation covers it. Conversion tests prove their result
  without resetting counters; `reset_class_counters` is for tests of standalone constructors.
- **PascalCase in `PHX/to_WUFI_XML/xml_schemas.py` and `xml_writables.py` is deliberate:** the converter finds a
  schema function by the name of the PHX class.
- **`PHX/run.py` and `PHX/_phpp_messages.py` run in IronPython 2.7** (Rhino). A check rejects Python 3 syntax in
  them. It cannot see a library call that Python 2.7 lacks, such as `subprocess.run` or `time.perf_counter`.
- **Public API docstrings** feed the docs site; `docs/.instructions.md` has the format.
