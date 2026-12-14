"""deploy/dubtitlerr-publish.service runs the released image, not a bind-mounted source checkout (#50).

The unit is parsed as systemd reads it: comments dropped, backslash continuations joined. Then the `docker run`
argv is split like a shell would (systemd's own splitting agrees for the quoting this file uses).
"""

import os
import shlex

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVICE = os.path.join(ROOT, "deploy", "dubtitlerr-publish.service")
TIMER_DROPIN = os.path.join(ROOT, "deploy", "dubtitlerr-publish.timer.d", "timezone.conf")
DEFAULT_IMAGE = "ghcr.io/xenarathon/dubtitlerr:latest"


def directives(path):
    """[(section, key, value)] in file order, continuations joined, comments and blank lines dropped."""
    out, section, pending = [], None, ""
    with open(path) as f:
        for raw in f:
            line = raw.rstrip("\n")
            if not pending and (not line.strip() or line.lstrip().startswith(("#", ";"))):
                continue
            if line.endswith("\\"):
                pending += line[:-1] + " "
                continue
            line, pending = pending + line, ""
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
                continue
            key, _, value = line.partition("=")
            out.append((section, key.strip(), value.strip()))
    return out


def service():
    return [(k, v) for s, k, v in directives(SERVICE) if s == "Service"]


def docker_argv():
    (start,) = [v for k, v in service() if k == "ExecStart"]
    return shlex.split(start)


def test_the_image_comes_from_dubtitlerr_image():
    argv = docker_argv()
    entry = argv.index("--entrypoint")
    image = argv[entry + 2]  # --entrypoint /bin/sh IMAGE script
    assert image == "${DUBTITLERR_IMAGE}"
    assert argv[entry + 3] == "/app/tools/publish_subtitles.sh"


def test_the_ghcr_default_is_set_before_the_environment_file_so_the_file_overrides_it():
    keys = service()
    defaults = [i for i, (k, v) in enumerate(keys) if k == "Environment" and v == f"DUBTITLERR_IMAGE={DEFAULT_IMAGE}"]
    env_file = [i for i, (k, v) in enumerate(keys) if k == "EnvironmentFile" and v == "-/etc/default/dubtitlerr-publish"]
    assert len(defaults) == 1 and len(env_file) == 1
    assert defaults[0] < env_file[0]


def test_the_image_in_use_is_logged_before_the_run():
    pre = [v for k, v in service() if k == "ExecStartPre"]
    assert pre == ['/usr/bin/echo "publish: image ${DUBTITLERR_IMAGE}"']


def test_no_source_checkout_is_mounted_over_app():
    argv = docker_argv()
    mounts = [argv[i + 1] for i, a in enumerate(argv) if a in ("-v", "--volume")]
    assert mounts, "the media, config and subs mounts are still expected"
    assert not [m for m in mounts if m.split(":")[1] == "/app" or m.split(":")[1].startswith("/app/")]
    assert not [a for a in argv if a.startswith("APP_DIR=")]


def test_the_token_never_reaches_docker_argv_with_a_value():
    argv = docker_argv()
    assert not [a for a in argv if "GITHUB_PAT=" in a]
    envs = [argv[i + 1] for i, a in enumerate(argv) if a in ("-e", "--env")]
    assert "GITHUB_PAT" in envs and "GITHUB_USER" in envs  # passed by name: docker copies the value from its environment


def test_the_example_timer_drop_in_moves_both_slots_to_new_york():
    timer = [(k, v) for s, k, v in directives(TIMER_DROPIN) if s == "Timer"]
    assert timer == [
        ("OnCalendar", ""),  # empty first: clears the shipped host-local slots instead of adding to them
        ("OnCalendar", "*-*-* 08:00:00 America/New_York"),
        ("OnCalendar", "*-*-* 22:00:00 America/New_York"),
    ]
