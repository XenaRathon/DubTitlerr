# Contributing to DubTitlerr

## Report a bug or request a feature

Open an issue and pick a form:
[bug report or feature request](https://github.com/XenaRathon/DubTitlerr/issues/new/choose).

The bug form asks for your version or image tag, install method, GPU or CPU, logs (with keys and
tokens redacted), and the show. The feature form asks for the problem and the proposal. Usage
questions go to the [docs site](https://dubtitlerr.com). For security issues, use the
[security policy](https://github.com/XenaRathon/DubTitlerr/security/policy).

## An easy first contribution: a glossary fix

The [DubTitlerr-glossaries](https://github.com/XenaRathon/DubTitlerr-glossaries) repository holds
one JSON file per show. If a name is wrong or missing for a show you watch, open a PR there: add
the correct spelling to `names` (or a `hard_fixes` pair mapping a wrong spelling to the right
one) and say where the spelling comes from, with a link. Its
[CONTRIBUTING.md](https://github.com/XenaRathon/DubTitlerr-glossaries/blob/master/CONTRIBUTING.md)
has the details.

## Find a first task

Issues labelled [`good first issue`](https://github.com/XenaRathon/DubTitlerr/labels/good%20first%20issue)
and [`documentation`](https://github.com/XenaRathon/DubTitlerr/labels/documentation) are the
smallest entry points.

## Code changes

Setup, tests, conventions and the PR checklist are in
[docs/AGENT-GUIDE.md](docs/AGENT-GUIDE.md). Read it before opening a PR that changes code.
Commit messages follow Conventional Commits (`fix:`, `feat:`, `docs:`); see
[AGENTS.md](AGENTS.md).

For a user-visible change, add a changelog fragment at `changelog.d/<short-slug>.md` (one or more
`###` section headings, each followed by its bullet line(s)); do not edit `CHANGELOG.md` directly.
If the change adds, renames or removes an env var, changes a default, a stamp or output file name
(for example `.dubtitles.done` or `OUTPUT_SUFFIX`), `TEXT_VERSION` or `TRANSCRIBE_VERSION`, a webhook
route or payload, or an image tag, add a `### Contract changes` section to the fragment as well.
See [changelog.d/README.md](changelog.d/README.md).
