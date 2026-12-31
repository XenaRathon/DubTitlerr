"""deploy/dubtitlerr-publish.service runs the released image, not a bind-mounted source checkout (#50).

The unit is parsed as systemd reads it: comments dropped, backslash continuations joined, the ExecStart line split
and its variables substituted. That command is then run for real, with a stub in place of docker that records the
argv it was given.
"""

import os
import re
import shlex
import subprocess
import tempfile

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


def unit_environment():
    """The unit's own Environment= defaults: what an empty /etc/default file leaves in place."""
    return dict(v.split("=", 1) for k, v in service() if k == "Environment")


def docker_argv(**host):
    """The argv docker receives, with `host` standing for the lines of /etc/default/dubtitlerr-publish."""
    (start,) = [v for k, v in service() if k == "ExecStart"]
    env = {**unit_environment(), **host}

    def expand(word):
        # systemd: $$ is a literal dollar, ${VAR} is replaced even inside quotes
        return re.sub(r"\$\$|\$\{(\w+)\}", lambda m: env.get(m[1], "") if m[1] else "$", word)

    words = shlex.split(start)
    # a whole-word $VAR would be split by systemd; this unit has none, and this helper does not model it
    assert not [w for w in words if re.fullmatch(r"\$\w+", w)]
    argv = [expand(w) for w in words]
    with tempfile.TemporaryDirectory() as tmp:
        stub, seen = os.path.join(tmp, "docker"), os.path.join(tmp, "argv")
        with open(stub, "w") as f:
            f.write(f'#!/bin/sh\nprintf \'%s\\0\' "$0" "$@" >{shlex.quote(seen)}\n')
        os.chmod(stub, 0o755)
        argv = [a.replace("/usr/bin/docker", stub) for a in argv]
        subprocess.run(argv, env={"PATH": os.environ["PATH"], **env}, check=True, timeout=30)
        with open(seen) as f:
            got = f.read().split("\0")[:-1]
    return ["/usr/bin/docker", *got[1:]]


# What the unit ran before it could take the job's lock. An install that does not share must get exactly this.
PLAIN_ARGV = [
    "/usr/bin/docker", "run", "--rm",
    "--name", "dubtitlerr-publish",
    "-e", "MEDIA_ROOT=/media/Anime Library",
    "-e", "DECISIONS_DIR=/config/decisions",
    "-e", "SUBS_REPO=/subs",
    "-e", "PUBLISH_APPLY=1",
    "-e", "GITHUB_USER",
    "-e", "GITHUB_PAT",
    "-v", "/mnt/r520-media-full/Anime Library:/media/Anime Library:ro",
    "-v", "/home/claude/dubtitle-config:/config:ro",
    "-v", "/home/claude/DubTitlerr-subtitles:/subs",
    "--entrypoint", "/bin/sh",
    DEFAULT_IMAGE, "/app/tools/publish_subtitles.sh",
]  # fmt: skip


def test_without_a_state_directory_docker_gets_what_it_always_got():
    assert docker_argv() == PLAIN_ARGV
    assert docker_argv(SUBMISSION_STATE_DIR="") == PLAIN_ARGV


def test_a_state_directory_is_mounted_and_passed_to_the_script():
    for host_dir in ("/srv/submission-state", "/srv/submission state; $(false)"):
        argv = docker_argv(SUBMISSION_STATE_DIR=host_dir)
        added = ["--mount", f"type=bind,source={host_dir},target=/state"]
        at = PLAIN_ARGV.index("--entrypoint")
        # --mount, not -v: docker refuses a missing source instead of making an empty directory to lock
        assert argv == PLAIN_ARGV[:at] + added + PLAIN_ARGV[at:] + ["--state-dir", "/state"]


def test_the_state_directory_is_unset_before_the_environment_file_so_the_file_sets_it():
    keys = service()
    assert keys.index(("Environment", "SUBMISSION_STATE_DIR=")) < keys.index(
        ("EnvironmentFile", "-/etc/default/dubtitlerr-publish")
    )


def test_the_image_comes_from_dubtitlerr_image():
    argv = docker_argv(DUBTITLERR_IMAGE="local/dubtitlerr:mine")
    entry = argv.index("--entrypoint")
    assert argv[entry + 2] == "local/dubtitlerr:mine"  # --entrypoint /bin/sh IMAGE script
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
    argv = docker_argv(GITHUB_USER="someone", GITHUB_PAT="not-a-real-token", SUBMISSION_STATE_DIR="/srv/state")
    assert not [a for a in argv if "GITHUB_PAT=" in a or "not-a-real-token" in a]
    envs = [argv[i + 1] for i, a in enumerate(argv) if a in ("-e", "--env")]
    assert "GITHUB_PAT" in envs and "GITHUB_USER" in envs  # passed by name: docker copies the value from its environment


def test_the_example_timer_drop_in_moves_both_slots_to_new_york():
    timer = [(k, v) for s, k, v in directives(TIMER_DROPIN) if s == "Timer"]
    assert timer == [
        ("OnCalendar", ""),  # empty first: clears the shipped host-local slots instead of adding to them
        ("OnCalendar", "*-*-* 08:00:00 America/New_York"),
        ("OnCalendar", "*-*-* 22:00:00 America/New_York"),
    ]
