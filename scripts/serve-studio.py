#!/usr/bin/env python3
"""Serve the Studio 3622 web app and optional local Chatterbox jobs."""

import argparse
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "web"
VOICE_PATH = re.compile(r"/api/voice/([0-9a-f]{32})")
MEDIA_RANGE = re.compile(r"bytes=(\d{0,12})-(\d{0,12})")
VOICE_LIMIT = 220
VOICE_TIMEOUT = 420


@dataclass
class VoiceJob:
    cancelled: Event = field(default_factory=Event)
    state: str = "working"
    sample: bytes = b""


class VoiceQueue:
    def __init__(self, python, model, profiles, threads):
        self.python = python
        self.model = model
        self.profiles = profiles
        self.threads = threads
        self.lock = Lock()
        self.active = None
        self.jobs = {}

    def submit(self, text, profile):
        with self.lock:
            if self.active is not None:
                return None
            token = uuid4().hex
            job = VoiceJob()
            if len(self.jobs) >= 6:
                del self.jobs[next(iter(self.jobs))]
            self.jobs[token] = job
            self.active = token
        Thread(target=self.render, args=(token, job, text, profile), daemon=True).start()
        return token

    def result(self, token):
        with self.lock:
            job = self.jobs.get(token)
            return (job.state, job.sample) if job else (None, b"")

    def cancel(self, token):
        with self.lock:
            if self.active != token:
                return False
            self.jobs[token].cancelled.set()
            return True

    def render(self, token, job, text, profile):
        state, sample = "failed", b""
        try:
            reference, head = self.profiles[profile]
            with TemporaryDirectory(prefix="studio3622-voice-") as folder:
                work = Path(folder)
                source, output = work / "input.txt", work / "result.wav"
                source.write_text(text, encoding="utf-8")
                env = {
                    **os.environ,
                    "HF_HOME": os.environ.get("HF_HOME", str(work / "cache")),
                    "OMP_NUM_THREADS": str(self.threads),
                    "MKL_NUM_THREADS": str(self.threads),
                }
                command = [
                    str(self.python), str(ROOT / "training/render_t3.py"),
                    "--model", str(self.model), "--reference", str(reference), "--head", str(head),
                    "--text", str(source), "--output", str(output),
                ]
                with subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL) as process:
                    deadline = monotonic() + VOICE_TIMEOUT
                    while process.poll() is None:
                        if job.cancelled.wait(.25) or monotonic() >= deadline:
                            process.kill()
                            break
                    exit_code = process.wait()
                if job.cancelled.is_set():
                    state = "cancelled"
                elif monotonic() >= deadline:
                    state = "timed_out"
                elif exit_code == 0 and output.is_file() and 12 < output.stat().st_size <= 8 * 1024 * 1024:
                    wave = output.read_bytes()
                    if wave[:4] == b"RIFF" and wave[8:12] == b"WAVE":
                        state, sample = "ready", wave
        except OSError:
            state = "failed"
        finally:
            with self.lock:
                job.state, job.sample = state, sample
                self.active = None


class StudioHandler(SimpleHTTPRequestHandler):
    timeout = 15

    def __init__(self, *args, voice=None, **kwargs):
        self.voice = voice
        self.range_bytes = None
        super().__init__(*args, directory=str(ASSETS), **kwargs)

    def log_request(self, code="-", size="-"):
        if not urlsplit(self.path).path.startswith("/api/voice"):
            super().log_request(code, size)

    def reply(self, status, content, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            return

    def json_reply(self, status, **content):
        self.reply(status, json.dumps(content).encode("utf-8"), "application/json; charset=utf-8")

    def do_POST(self):
        if urlsplit(self.path).path != "/api/voice":
            return self.json_reply(HTTPStatus.NOT_FOUND, error="unknown_endpoint")
        if self.voice is None:
            return self.json_reply(HTTPStatus.SERVICE_UNAVAILABLE, error="voice_disabled")
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.json_reply(HTTPStatus.FORBIDDEN, error="cross_site")
        if self.headers.get_content_type() != "application/json":
            return self.json_reply(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, error="expected_json")
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError
            payload = json.loads(self.rfile.read(size))
            text, profile = payload["text"].strip(), payload["profile"]
            if not 0 < len(text) <= VOICE_LIMIT or profile not in self.voice.profiles:
                raise ValueError
        except (AttributeError, KeyError, TypeError, ValueError):
            return self.json_reply(HTTPStatus.BAD_REQUEST, error="invalid_voice_request")
        token = self.voice.submit(text, profile)
        if token is None:
            return self.json_reply(HTTPStatus.TOO_MANY_REQUESTS, error="voice_busy")
        self.json_reply(HTTPStatus.ACCEPTED, id=token)

    def do_GET(self):
        route = urlsplit(self.path).path
        match = VOICE_PATH.fullmatch(route)
        if route == "/api/voice":
            return self.json_reply(HTTPStatus.OK, profiles=list(self.voice.profiles) if self.voice else [])
        if match and self.voice:
            state, sample = self.voice.result(match[1])
            if state == "working":
                return self.json_reply(HTTPStatus.ACCEPTED, state=state)
            if state == "ready":
                return self.reply(HTTPStatus.OK, sample, "audio/wav")
            if state == "failed":
                return self.json_reply(HTTPStatus.INTERNAL_SERVER_ERROR, error=state)
            if state == "timed_out":
                return self.json_reply(HTTPStatus.GATEWAY_TIMEOUT, error=state)
            return self.json_reply(HTTPStatus.NOT_FOUND, error="unknown_or_cancelled_job")
        if route.startswith("/api/"):
            return self.json_reply(HTTPStatus.NOT_FOUND, error="unknown_endpoint")
        return super().do_GET()

    def do_DELETE(self):
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.json_reply(HTTPStatus.FORBIDDEN, error="cross_site")
        match = VOICE_PATH.fullmatch(urlsplit(self.path).path)
        if match and self.voice and self.voice.cancel(match[1]):
            return self.json_reply(HTTPStatus.ACCEPTED, state="cancelling")
        self.json_reply(HTTPStatus.NOT_FOUND, error="unknown_job")

    def send_head(self):
        requested = self.headers.get("Range")
        path = Path(self.translate_path(self.path))
        if not requested or path.suffix not in {".wav", ".mp4"} or not path.is_file():
            return super().send_head()
        length = path.stat().st_size
        bounds = MEDIA_RANGE.fullmatch(requested)
        if bounds and bounds[1]:
            start = int(bounds[1])
            end = min(int(bounds[2]), length - 1) if bounds[2] else length - 1
        elif bounds and bounds[2]:
            start, end = max(0, length - int(bounds[2])), length - 1
        else:
            start, end = length, length - 1
        if start > end:
            self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
            self.send_header("Content-Range", f"bytes */{length}")
            self.end_headers()
            return None
        stream = path.open("rb")
        stream.seek(start)
        self.range_bytes = end - start + 1
        self.send_response(HTTPStatus.PARTIAL_CONTENT)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{length}")
        self.send_header("Content-Length", str(self.range_bytes))
        self.end_headers()
        return stream

    def copyfile(self, source, output):
        if self.range_bytes is None:
            return super().copyfile(source, output)
        remaining = self.range_bytes
        while remaining:
            chunk = source.read(min(remaining, 65536))
            if not chunk:
                break
            output.write(chunk)
            remaining -= len(chunk)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--voice-python", type=Path, default=Path(sys.executable))
    parser.add_argument("--voice-model", type=Path)
    parser.add_argument("--narration-reference", type=Path)
    parser.add_argument("--lyrics-reference", type=Path)
    parser.add_argument("--voice-threads", type=int, default=4)
    args = parser.parse_args()

    voice = None
    if args.voice_model is not None:
        model = args.voice_model.absolute()
        required = ("ve.pt", "s3gen.pt", "t3_mtl23ls_v2.safetensors", "grapheme_mtl_merged_expanded_v1.json")
        if not all((model / name).is_file() for name in required):
            parser.error("--voice-model is missing Chatterbox model files")
        refs = {
            "narration": (args.narration_reference, "fleurs-narration-head.safetensors"),
            "lyrics": (args.lyrics_reference, "public-singing-head.safetensors"),
        }
        profiles = {}
        for key, (reference, filename) in refs.items():
            if reference is None:
                continue
            head = ROOT / "training/results" / filename
            if not reference.is_file() or not head.is_file():
                parser.error(f"Missing reference WAV or trained weights for {key}")
            profiles[key] = reference.absolute(), head
        if not profiles or args.voice_threads < 1 or not args.voice_python.is_file():
            parser.error("Chatterbox needs a reference WAV, a Python executable, and positive thread count")
        voice = VoiceQueue(args.voice_python.absolute(), model, profiles, args.voice_threads)

    def handler(*args, **kwargs):
        return StudioHandler(*args, voice=voice, **kwargs)

    with ThreadingHTTPServer((args.host, args.port), handler) as server:
        print(f"studio3622 listening on {args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    main()
