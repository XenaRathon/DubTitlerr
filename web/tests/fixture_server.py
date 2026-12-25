"""Isolated browser-test server. Never discovers or processes a real media library."""

import hashlib
import json
import lzma
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    with tempfile.TemporaryDirectory(prefix="dubtitlerr-ui-test-") as scratch:
        base = Path(scratch)
        media = base / "media"
        glossary_dir = base / "glossaries"
        glossary_dir.mkdir()
        ddir = base / "decisions"
        ddir.mkdir()
        os.environ["REVIEW_TOKEN"] = "browser-fixture-token"
        os.environ["REVIEW_USERNAME"] = "reviewer"
        os.environ["REVIEW_PASSWORD"] = "browser-fixture-password"
        os.environ.pop("REVIEW_AUTH", None)
        # The new pages' backends: admin-guarded run requests, a settings read and two backend probes.
        os.environ["ANIME_ROOT"] = str(media)
        os.environ["MERGE_ROOTS"] = str(media)
        os.environ["REQUESTS_DIR"] = str(base / "requests")
        os.environ["SCHEDULE_FILE"] = str(base / "schedule.json")
        os.environ["REPAIR_LLAMACPP_URL"] = "http://127.0.0.1:18842/healthz"  # this very server: the probe succeeds
        os.environ["VERIFY_LLAMACPP_URL"] = "http://127.0.0.1:9/"  # nothing listens here: the probe fails
        # Settings writes (settings.json, secrets.json) land in this directory.
        (base / "config").mkdir()
        os.environ["CONFIG_DIR"] = str(base / "config")
        os.environ["STOP_FLAG"] = str(base / "stop")  # a restart request lands here, never in /tmp
        os.environ["DT_CONTAINER_BOOT_ID"] = "fixture-boot-1"
        os.environ["REPAIR_PROFILES"] = "{}"  # retired: the General page lists it
        os.environ["LONGCATAI_API_KEY"] = "fixture-secret-key-value"  # must show as "set", never as a value
        os.environ.pop("COMMANDCODE_API_KEY", None)
        os.environ.pop("WEBHOOK_TOKEN", None)
        os.environ["HEARTBEAT_PATH"] = str(base / "heartbeat.json")
        os.environ["GLOSSARY_DIR"] = str(glossary_dir)
        os.environ["DECISIONS_DIR"] = str(ddir)
        os.environ["OUTPUT_MODE"] = "sidecar"
        import common
        import decisions
        import review_auth
        import review_server as rs
        import review_settings
        import subtitle_download
        import unresolved

        common.heartbeat(last_sweep_end=time.time(), roots_readable=True, order_file_present=True)
        # "Now running" on the Runs page: the generate loop mid-episode, the merge loop between passes.
        common.write_run_status(
            "gen", "generate", show="Ember Coast", episode="Ember Coast - S01E01", sweep_started_at=int(time.time())
        )
        common.write_run_idle("merge")
        review_settings.EFFECTIVE_ENV_PATH = str(base / "no-effective.env")  # absent: settings come from the environment
        review_auth.import_env_admin()  # REVIEW_USERNAME/REVIEW_PASSWORD become the browser tests' admin account
        rs.ROOTS = [str(media)]
        decisions.GLOSSARY_DIR = str(glossary_dir)
        decisions.DECISIONS_DIR = str(ddir)
        fixtures = [
            (
                "Neon Harbor",
                "S01E01",
                [
                    (
                        "We're looking for a factory.",
                        "We're looking for a needle.",
                        "repair_applied",
                        "accepted",
                        "We need to find the factory.",
                    ),
                    ("meet me at the harbor", "Meet me at the harbor.", "repair_applied", "accepted", "Meet at the port."),
                    (
                        "The blue compass is ours.",
                        "The compass is ours.",
                        "repair_applied",
                        "accepted",
                        "That blue compass belongs to us.",
                    ),
                    ("Wait for me!", "Weigh four me!", "repair", "rejected_guard", "Wait!"),
                ],
            ),
            (
                "Neon Harbor",
                "S01E02",
                [
                    ("meet me at the harbor", "Meet me at the harbor.", "repair_applied", "accepted", "Meet at the port."),
                    ("we can do this", "We can do this.", "repair_applied", "accepted", "We can manage."),
                ],
            ),
            (
                "Paper Moon",
                "S02E03",
                [
                    ("The stars are bright.", "The scars are bright.", "repair_applied", "accepted", "Bright stars."),
                    (
                        "<img src=x onerror=alert(1)>",
                        "<script>bad</script>",
                        "repair_applied",
                        "accepted",
                        "Untrusted subtitle text.",
                    ),
                ],
            ),
            (
                "Paper Moon",
                "S02E04",
                [
                    ("Stop there!", "Shop where!", "repair", "rejected_guard", ""),
                ],
            ),
        ]
        for show, ep, rows in fixtures:
            (glossary_dir / f"{show}.json").write_text(json.dumps({"show": show}))
            season = "Season 01" if "S01" in ep else "Season 02"
            folder = media / show / season
            folder.mkdir(parents=True, exist_ok=True)
            stem = str(folder / f"{show} - {ep}")
            cards = [{"start": 2 + i * 3, "end": 4 + i * 3, "text": row[0]} for i, row in enumerate(rows)]
            Path(stem + rs.CONF_SUFFIX).write_text(json.dumps(cards))
            for orig, prop, stage, reason, ref in rows:
                unresolved.record(stem, stage, reason, original_text=orig, proposed_text=prop, reference=ref)
            # A sine wave, not copyrighted dialogue. One tagged English audio stream.
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=330:duration=18",
                    "-metadata:s:a:0",
                    "language=eng",
                    "-c:a",
                    "pcm_s16le",
                    "-y",
                    stem + ".mkv",
                ],
                check=True,
                timeout=15,
                stdin=subprocess.DEVNULL,
            )

        # A tiny local stand-in for the public subtitles repository (served under /subs/).
        subs_files: dict[str, bytes] = {}

        def _shared_entry(
            show: str, season: str, ep: str, duration: float, *, with_ass: bool = True, status: str = "unreviewed"
        ) -> tuple[dict, dict[str, bytes]]:
            title = f"{show} - {ep}"
            ass = (
                "[Script Info]\nTitle: Shared sample\n[Events]\n"
                "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
                f"Dialogue: 0,0:00:02.00,0:00:04.00,Default,,0,0,0,,Shared sample line for {ep}.\n"
            ).encode()
            srt = f"1\n00:00:02,000 --> 00:00:04,000\nShared sample line for {ep}.\n".encode()
            compressed = lzma.compress(ass, format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC64, preset=6)
            rel_ass = f"subtitles/{show}/{season}/{title}.ass.xz"
            rel_srt = f"subtitles/{show}/{season}/{title}.srt"
            entry = {
                "show": show,
                "season": season,
                "episode_title": title,
                "duration_seconds": duration,
                "status": status,
                "sha256": hashlib.sha256(ass + b"\x00" + srt).hexdigest(),
                "source": "fixture-video-fingerprint",
                "files": {
                    "ass": (
                        {
                            "path": rel_ass,
                            "sha256": hashlib.sha256(compressed).hexdigest(),
                            "uncompressed_sha256": hashlib.sha256(ass).hexdigest(),
                        }
                        if with_ass
                        else None
                    ),
                    "srt": {"path": rel_srt, "sha256": hashlib.sha256(srt).hexdigest()},
                },
            }
            files = {rel_srt: srt}
            if with_ass:
                files[rel_ass] = compressed
            return entry, files

        neon1 = media / "Neon Harbor" / "Season 01" / "Neon Harbor - S01E01"
        neon2 = media / "Neon Harbor" / "Season 01" / "Neon Harbor - S01E02"
        dur1 = subtitle_download.probe_duration_seconds(str(neon1) + ".mkv") or 18.0
        dur2 = subtitle_download.probe_duration_seconds(str(neon2) + ".mkv") or 18.0
        exact, exact_files = _shared_entry("Neon Harbor", "Season 01", "S01E01", dur1)
        near, near_files = _shared_entry("Neon Harbor", "Season 01", "S01E02", dur2 + 10.0)
        subs_files.update(exact_files)
        subs_files.update(near_files)
        subs_files["manifest/Neon Harbor.json"] = json.dumps([exact, near], indent=2).encode("utf-8")
        paper3 = media / "Paper Moon" / "Season 02" / "Paper Moon - S02E03"
        dur3 = subtitle_download.probe_duration_seconds(str(paper3) + ".mkv") or 18.0
        srt_only, srt_only_files = _shared_entry(
            "Paper Moon", "Season 02", "S02E03", dur3, with_ass=False, status="partially_reviewed"
        )
        subs_files.update(srt_only_files)
        subs_files["manifest/Paper Moon.json"] = json.dumps([srt_only], indent=2).encode("utf-8")
        subtitle_download.BASE_URL = "http://127.0.0.1:18842/subs/"

        class FixtureHandler(rs.Handler):
            def do_GET(self):
                parsed = urllib.parse.urlsplit(self.path)
                path = urllib.parse.unquote(parsed.path)
                if path.startswith("/subs/"):
                    body = subs_files.get(path[len("/subs/") :])
                    if body is None:
                        return self._send(404, {"error": "not found"})
                    return self._send(200, body, "application/octet-stream")
                return super().do_GET()

            def do_POST(self):
                if self.path == "/__test/reset" and self.headers.get("X-Api-Key") == "browser-fixture-token":
                    for file in ddir.glob("*.json"):
                        file.unlink()
                    for file in media.rglob("*.dubtitles.unresolved.jsonl"):
                        records = [json.loads(line) for line in file.read_text().splitlines()]
                        for record in records:
                            record["resolved"] = False
                        file.write_text("".join(json.dumps(r) + "\n" for r in records))
                    rs._QUEUE_CACHE.clear()
                    rs._THROTTLE = rs.LoginThrottle()  # every test signs in from 127.0.0.1; no lockout may leak across tests
                    for file in (base / "requests").glob("*") if (base / "requests").is_dir() else []:
                        file.unlink()
                    for stale in ("settings.json", "settings.json.prev", "secrets.json", "secrets.json.prev"):
                        (base / "config" / stale).unlink(missing_ok=True)
                    (base / "stop").unlink(missing_ok=True)
                    (base / "schedule.json").unlink(missing_ok=True)
                    for show in ("Neon Harbor", "Paper Moon"):
                        (glossary_dir / f"{show}.json").write_text(json.dumps({"show": show}))
                    for folder in (media / "Neon Harbor" / "Season 01", media / "Paper Moon" / "Season 02"):
                        if folder.is_dir():
                            for path in folder.iterdir():
                                if path.name.endswith((".eng.dubtitles.ass", ".eng.dubtitles.srt", ".dubtitles.done")):
                                    path.unlink(missing_ok=True)
                    return self._send(200, {"ok": True})
                return super().do_POST()

        srv = rs.BoundedHTTPServer(("127.0.0.1", 18842), FixtureHandler)
        print("Synthetic review fixture ready on 127.0.0.1:18842", flush=True)
        try:
            srv.serve_forever()
        finally:
            srv.server_close()


if __name__ == "__main__":
    main()
