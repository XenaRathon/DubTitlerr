#!/usr/bin/env python3
"""check_docs_drift.py - catch DubTitlerr documentation drift between surfaces.

Dependency-free (stdlib only), read-only, Python 3.10+. Compares the facts every
surface must agree on:

  --app PATH       app repo root (XenaRathon/DubTitlerr checkout)
  --site PATH      site repo root (XenaRathon/dubtitlerr.com checkout)
  --version VER    the release tag to check, "0.4.3" or "v0.4.3"
  --subtitles PATH optional: DubTitlerr-subtitles checkout (enables 2 more rules)
  --wiki PATH      optional: clone of the GitHub wiki (XenaRathon/DubTitlerr.wiki)
                   repo; if given, the wiki Home page is read from it instead of
                   docs/wiki/Home.md
  --strict         exit 1 on warnings too (warnings are release-blocking by policy)
  --json           machine-readable output

Exit codes: 0 = clean (or warnings only, without --strict); 1 = failures;
2 = usage error.

Hard rules fail on the released state too if the surfaces disagree; warn rules
flag known-soft spots. Treat warnings as blockers before cutting a tag, except
where a rule says its notice is sunset-dated.
"""

import argparse
import json
import re
import sys
from pathlib import Path


class Finding:
    def __init__(self, rule, severity, path, message):
        self.rule, self.severity, self.path, self.message = rule, severity, path, message

    def line(self):
        loc = self.path if self.path else "(no file)"
        return f"[{self.severity.upper():4}] {self.rule}: {loc}: {self.message}"


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def norm_block(text):
    """Normalize a shell block for comparison: strip $ prompts, collapse spaces."""
    lines = []
    for raw in text.splitlines():
        s = raw.strip()
        if s.startswith("$ "):
            s = s[2:]
        lines.append(" ".join(s.split()))
    return [line for line in lines if line]


FENCE_RE = re.compile(r"^```([A-Za-z0-9_+-]*)[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)


def fenced_blocks(text, langs=("sh", "shell", "bash", "")):
    return [m.group(2) for m in FENCE_RE.finditer(text) if m.group(1) in langs]


def fenced_sh_block(text, marker):
    """First fenced shell block containing marker."""
    for b in fenced_blocks(text):
        if marker in b:
            return b
    return None


def flat(text):
    """Whitespace-normalized copy for substring checks that may wrap lines."""
    return re.sub(r"\s+", " ", text)


# Per-editor rule copies generated from AGENTS.md by `procoder agents`.
EDITOR_COPY_GLOBS = [
    ".agents/**/*.md",
    ".clinerules/**/*.md",
    ".cursor/rules/*.mdc",
    ".github/copilot-instructions.md",
    ".kilo/**/*.md",
    ".kilocode/**/*.md",
    ".kiro/**/*.md",
    ".qoder/**/*.md",
    ".roo/**/*.md",
    ".windsurf/**/*.md",
]
APP_GLOBS = [
    "README.md",
    "AGENTS.md",
    "CHANGELOG.md",
    "docs/**/*.md",
    "skills/**/SKILL.md",
    ".env.example",
    *EDITOR_COPY_GLOBS,
]
SITE_GLOBS = ["AGENTS.md", "README.md", "src/content/docs/docs/*.md", "src/pages/*.astro"]

STALE_MUX_PATTERNS = [
    re.compile(r"writes the result back into the file", re.I),
    re.compile(r"muxes the result into", re.I),
    re.compile(r"muxed into (?:the|your|a) (?:file|library|episode)", re.I),
    re.compile(r"embeds? the (?:result|track) (?:in|into) the (?:file|video)", re.I),
]
# An unqualified mux/embed claim is allowed when a nearby line gives the opt-in
# qualifier. "opt-in"/"opt in" as whole words only: "option" must not silence a claim.
MUX_QUALIFIER_RE = re.compile(r"OUTPUT_MODE\s*[=:]\s*mux\b|\bopt[- ]in\b", re.I)

# A version ends at a sentence period too, but not at a fourth numeric component.
VERSION_START = r"(?<![0-9A-Za-z.])"
VERSION_END = r"(?![0-9A-Za-z])(?!\.\d)"
CONCRETE_VERSION_RE = re.compile(VERSION_START + r"v?(\d+)\.(\d+)\.(\d+)" + VERSION_END)


def collect(root, globs):
    files = {}
    rootp = Path(root)
    for g in globs:
        for p in rootp.glob(g):
            if p.is_file():
                text = read(p)
                if text is not None:
                    files[str(p.relative_to(rootp))] = text
    return files


def rule_version_pinned(version, app, site, out, wiki=None):
    v = version.lstrip("v")
    pin = f"DUBTITLERR_TAG=v{v}"
    pin_like = [
        ("README.md", app, "README quickstart pin", pin),
        ("src/content/docs/docs/getting-started.md", site, "site getting-started pin", pin),
        ("src/pages/index.astro", site, "homepage install const", pin),
    ]
    for rel, tree, label, needle in pin_like:
        text = collect(tree, [rel]).get(rel)
        if text is None:
            out.append(Finding("version-pinned", "hard", rel, f"{label}: file not found"))
        elif needle not in text:
            out.append(Finding("version-pinned", "hard", rel, f"{label}: '{needle}' not present"))
    changelog = collect(app, ["CHANGELOG.md"]).get("CHANGELOG.md")
    if changelog is None:
        out.append(Finding("version-pinned", "hard", "CHANGELOG.md", "file not found"))
    elif not re.search(rf"^##\s*\[?{re.escape(v)}\]?\s*[-\u2014]", changelog, re.M):
        out.append(Finding("version-pinned", "hard", "CHANGELOG.md", f"no CHANGELOG section for {v}"))
    if wiki:
        home = read(Path(wiki) / "Home.md")
        home_rel = "wiki/Home.md"
    else:
        home = collect(app, ["docs/wiki/Home.md"]).get("docs/wiki/Home.md")
        home_rel = "docs/wiki/Home.md"
    if home is None:
        why = "file not found under --wiki" if wiki else "file not found"
        out.append(Finding("version-pinned", "hard", home_rel, why))
    elif f"`v{v}`" not in home:
        out.append(Finding("version-pinned", "hard", home_rel, f"no `v{v}` tag example"))
    pyproject = collect(app, ["pyproject.toml"]).get("pyproject.toml")
    if pyproject is None:
        out.append(Finding("version-pinned", "hard", "pyproject.toml", "file not found"))
    elif f'version = "{v}"' not in pyproject:
        out.append(Finding("version-pinned", "hard", "pyproject.toml", f"no exact 'version = \"{v}\"'"))


def rule_quickstart_parity(app, site, out):
    readme = collect(app, ["README.md"]).get("README.md", "")
    block = fenced_sh_block(readme, "compose.yaml")
    if not block:
        out.append(Finding("quickstart-parity", "hard", "README.md", "no fenced sh block containing compose.yaml"))
        return
    ref = norm_block(block)
    targets = [
        ("src/content/docs/docs/getting-started.md", site),
        ("src/pages/index.astro", site),
    ]
    for rel, tree in targets:
        text = collect(tree, [rel]).get(rel)
        if text is None:
            out.append(Finding("quickstart-parity", "hard", rel, "file not found"))
            continue
        if rel.endswith(".astro"):
            m = re.search(r"const install = `([^`]*)`", text)
            got = norm_block(m.group(1)) if m else None
        else:
            got = fenced_sh_block(text, "compose.yaml")
            got = norm_block(got) if got else None
        if got is None:
            out.append(Finding("quickstart-parity", "hard", rel, "install block not found"))
        elif got != ref:
            out.append(Finding("quickstart-parity", "hard", rel, "install block differs from README quickstart"))


def rule_stale_mux_framing(app, site, out):
    """Unqualified pre-0.4.0 mux/embed claims, unless qualified nearby."""
    for tree, globs, tag in ((app, APP_GLOBS, "app"), (site, SITE_GLOBS, "site")):
        for rel, text in collect(tree, globs).items():
            lines = text.splitlines()
            for i, line in enumerate(lines):
                matched = None
                for pattern in STALE_MUX_PATTERNS:
                    matched = pattern.search(line)
                    if matched:
                        break
                if not matched:
                    continue
                window = "\n".join(lines[max(0, i - 2) : i + 3])
                if MUX_QUALIFIER_RE.search(window):
                    continue
                out.append(
                    Finding(
                        "stale-mux-framing",
                        "hard",
                        f"{tag}/{rel}:{i + 1}",
                        f"unqualified mux/embed claim ({matched.group(0)!r}); qualify with OUTPUT_MODE=mux or opt-in",
                    )
                )


def rule_required_landing_content(app, site, out):
    def check(tree, rel, tag, requirements, why):
        text = collect(tree, [rel]).get(rel)
        if text is None:
            out.append(Finding("required-landing-content", "hard", f"{tag}/{rel}", f"{why}: file not found"))
            return
        for pattern, description in requirements:
            if not re.search(pattern, text, re.I):
                out.append(Finding("required-landing-content", "hard", f"{tag}/{rel}", f"missing {description}"))

    landing = [
        (r"sidecar|beside the video", "sidecar-by-default delivery"),
        (r"not (?:modified|rewritten|touched)|never touched", "video-files-not-modified statement"),
        (r"NVIDIA", "GPU requirement"),
        (r"OpenAI-compatible", "repair endpoint requirement"),
        (r"pin", "pin-the-image-tag guidance"),
    ]
    check(app, "README.md", "app", landing, "README")
    check(site, "src/content/docs/docs/getting-started.md", "site", landing, "site getting-started")
    check(
        site,
        "src/pages/index.astro",
        "site",
        [
            (r"sidecar|beside the video|not modified", "safety statement on the homepage"),
            (r"getting-started", "link to getting started"),
        ],
        "site homepage",
    )


def rule_experimental_labeled(app, site, out):
    readme = collect(app, ["README.md"]).get("README.md", "")
    section = re.search(r"^## Opt-in and experimental setups[ \t]*$(.*?)(?=^## |\Z)", readme, re.M | re.S)
    if not section:
        out.append(Finding("experimental-labeled", "hard", "README.md", "no '## Opt-in and experimental setups' section"))
    else:
        asr = re.search(r"^### ASR backend[ \t]*$(.*?)(?=^### |\Z)", section.group(1), re.M | re.S)
        if not asr:
            out.append(
                Finding(
                    "experimental-labeled",
                    "hard",
                    "README.md",
                    "no '### ASR backend' subsection under '## Opt-in and experimental setups'",
                )
            )
        elif "experimental" not in asr.group(1).lower():
            out.append(Finding("experimental-labeled", "hard", "README.md", "ASR backend subsection does not say 'experimental'"))
    home = collect(site, ["src/pages/index.astro"]).get("src/pages/index.astro", "")
    for needle, why in (
        ("experimental", "audiocpp card must say experimental"),
        ("off by default", "audiocpp/ssh cards must say off by default"),
    ):
        if needle not in home.lower():
            out.append(Finding("experimental-labeled", "hard", "src/pages/index.astro", why))


def rule_bug_template_versions(version, app, out):
    v = version.lstrip("v")
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", v)
    if not m:
        return
    release = tuple(int(x) for x in m.groups())
    for path in sorted((Path(app) / ".github" / "ISSUE_TEMPLATE").glob("*.yml")):
        text = read(path)
        if text is None:
            continue
        rel = str(path.relative_to(app))
        seen = set()
        for match in CONCRETE_VERSION_RE.finditer(text):
            found = tuple(int(x) for x in match.groups())
            label = "v" + ".".join(match.groups())
            if found < release and label not in seen:
                seen.add(label)
                out.append(
                    Finding(
                        "bug-template-version",
                        "hard",
                        rel,
                        f"names concrete version {label}, older than release v{v}",
                    )
                )


def rule_site_whats_new_release(version, site, out):
    v = version.lstrip("v")
    rel = "src/content/docs/docs/whats-new.md"
    text = collect(site, [rel]).get(rel)
    if text is None:
        out.append(Finding("site-whats-new-release", "hard", rel, "file not found"))
    elif not re.search(VERSION_START + rf"v?{re.escape(v)}" + VERSION_END, text):
        out.append(Finding("site-whats-new-release", "hard", rel, f"does not name release v{v}"))


def rule_site_facts_rule(site, out):
    text = collect(site, ["AGENTS.md"]).get("AGENTS.md", "")
    for needle in ("latest released tag", "The install block is the Quickstart"):
        if needle not in text:
            out.append(Finding("site-facts-rule", "hard", "AGENTS.md", f"site AGENTS.md lost the facts-rule line: '{needle}'"))


def rule_subtitle_counts(sub, out):
    text = collect(sub, ["README.md"]).get("README.md", "")
    if not text:
        out.append(Finding("subtitle-count-drift", "hard", "README.md", "file not found"))
        return
    text = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", text)
    intro = re.search(r"covers\s+(\d+)\s+shows", text)
    table = re.search(r"across\s+(\d+)\s+shows", text)
    if intro and table and intro.group(1) != table.group(1):
        out.append(
            Finding(
                "subtitle-count-drift", "warn", "README.md", f"intro says {intro.group(1)} shows, table says {table.group(1)}"
            )
        )
    elif not table:
        out.append(Finding("subtitle-count-drift", "warn", "README.md", "generated table line not found (across N shows)"))


def rule_wiki_vs_subtitles(app, wiki_root, sub, out):
    if wiki_root:
        home = read(Path(wiki_root) / "Home.md")
        home_rel = "wiki/Home.md"
    else:
        home = collect(app, ["docs/wiki/Home.md"]).get("docs/wiki/Home.md")
        home_rel = "docs/wiki/Home.md"
    if home is None:
        why = "not found under --wiki" if wiki_root else "not found"
        out.append(Finding("wiki-subtitles-honesty", "warn", home_rel, why))
        return
    stext = flat(collect(sub, ["README.md"]).get("README.md", "")) if sub else ""
    if stext and "has not completed human review" in stext and "have had a human review pass" in home:
        out.append(
            Finding(
                "wiki-subtitles-honesty",
                "warn",
                home_rel,
                "Related repositories says reviewed files; subtitles repo says unreviewed",
            )
        )
    if sub:
        if stext and "has not completed human review" not in stext:
            out.append(Finding("wiki-subtitles-honesty", "warn", "README.md", "subtitles repo lost its unreviewed banner"))


def rule_env_example(app, out):
    text = read(Path(app) / ".env.example")
    if text is None:
        out.append(Finding("env-example-current", "warn", ".env.example", "file not found"))
        return
    if "rewrites episodes in place" in text:
        out.append(
            Finding("env-example-current", "warn", ".env.example", "mux-era comment '(the mux stage rewrites episodes in place)'")
        )
    if re.search(r"e\.g\.\s*v0\.\d+\.\d+", text):
        out.append(
            Finding("env-example-current", "warn", ".env.example", "hard-coded example version pin (goes stale each release)")
        )


def rule_upgrade_tellings(app, site, out):
    """Sunset-dated 0.3.0 upgrade caution; kept as warnings so removing it after
    its sunset does not fail the release gate."""
    readme = collect(app, ["README.md"]).get("README.md", "")
    if "## Upgrading from 0.3.0" not in readme:
        out.append(
            Finding(
                "upgrade-tellings",
                "warn",
                "README.md",
                "sunset-dated 0.3.0 upgrade caution: no '## Upgrading from 0.3.0' section",
            )
        )
    gs = collect(site, ["src/content/docs/docs/getting-started.md"]).get("src/content/docs/docs/getting-started.md", "")
    wn = collect(site, ["src/content/docs/docs/whats-new.md"]).get("src/content/docs/docs/whats-new.md", "")
    for rel, text in (("src/content/docs/docs/getting-started.md", gs), ("src/content/docs/docs/whats-new.md", wn)):
        if "Upgrading from 0.3.0" not in text or "OUTPUT_MODE=mux" not in text:
            out.append(Finding("upgrade-tellings", "warn", rel, "sunset-dated 0.3.0 upgrade caution missing or altered"))


def collect_findings(app, site, version, subtitles=None, wiki=None):
    out = []
    rule_version_pinned(version, app, site, out, wiki=wiki)
    rule_quickstart_parity(app, site, out)
    rule_stale_mux_framing(app, site, out)
    rule_required_landing_content(app, site, out)
    rule_experimental_labeled(app, site, out)
    rule_bug_template_versions(version, app, out)
    rule_site_whats_new_release(version, site, out)
    rule_site_facts_rule(site, out)
    rule_env_example(app, out)
    rule_upgrade_tellings(app, site, out)
    if subtitles:
        rule_subtitle_counts(subtitles, out)
        rule_wiki_vs_subtitles(app, wiki, subtitles, out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--app", required=True)
    ap.add_argument("--site", required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--subtitles")
    ap.add_argument("--wiki")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    out = collect_findings(args.app, args.site, args.version, subtitles=args.subtitles, wiki=args.wiki)
    hard = [f for f in out if f.severity == "hard"]
    warn = [f for f in out if f.severity == "warn"]
    if args.json:
        print(json.dumps({"hard": [f.__dict__ for f in hard], "warn": [f.__dict__ for f in warn]}, indent=2))
    else:
        for f in hard + warn:
            print(f.line())
        if not out:
            print("OK: no drift found.")
        elif not hard:
            print(f"{len(warn)} warning(s); run with --strict to fail on them.")
    if hard or (args.strict and warn):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
