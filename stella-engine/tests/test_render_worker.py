"""The render worker against Stella's real server code, on this Mac only: take a job, make it, send it back, clean up.

Run from stella-engine:   .venv/bin/python tests/test_render_worker.py
The render token is a pretend one. Your Keychain and the dev server are not used. Stop the render worker first.
No picture is opened by a person: everything is measured.
"""
import base64
import contextlib
import io
import json
import shutil
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import render_worker as rw                                                  # noqa: E402
import stella                                                               # noqa: E402
from engine import motion                                                   # noqa: E402

PHOTO = ROOT / "samples" / "fake" / "photo" / "gift-box_rs450.jpg"
PRIVATE = ("Sharma", "Crockery", "98370", "9837012456", "Station Road", "Civil Lines", "Bareilly", "Gift Box", "test-session")
KEEP = Path(tempfile.mkdtemp(prefix="stella-worker-test-"))                 # one real reel, reused where the reel is not the point
logs = []


def setUpModule():
    global node, TOKEN, server
    Image.new("RGB", (600, 600), "#dddddd").save(KEEP / "plain.png")
    Image.new("RGBA", (300, 200), "#8A3F60").save(KEEP / "logo.png")
    (KEEP / "damaged.png").write_bytes((KEEP / "logo.png").read_bytes()[:60] + bytes(200))
    rw.CACHE = rw.CACHE.with_name("stella-render-test")                     # own folders and lock, so a running worker is not disturbed
    engine = rw.ENGINE.with_name("stella-render-engine-test")
    motion.BUILD, motion.JOBS = engine / "build", engine / "public" / "jobs"
    rw.cutout.new_session = lru_cache(None)(rw.cutout.new_session)          # load the cut-out model once, not for every test
    node = subprocess.Popen(["node", "--no-warnings", str(ROOT / "tests" / "render_server.mjs")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=ROOT)
    hello = json.loads(node.stdout.readline())
    TOKEN = hello["token"]
    server = rw.Server(hello["base"], TOKEN)


def tearDownModule():
    node.stdin.close()
    node.wait(20)
    shutil.rmtree(KEEP)
    shutil.rmtree(rw.CACHE, ignore_errors=True)


def ask(do, **more):
    node.stdin.write(json.dumps({"do": do, **more}) + "\n")
    node.stdin.flush()
    answer = json.loads(node.stdout.readline())
    if "error" in answer:
        raise AssertionError(answer["error"])
    return answer["data"]


def sql(text, *args):
    return ask("sql", text=text, args=args)


def new_job(who, file=PHOTO, shop=None, logo=None, **product):
    """A shop with one waiting photo, and nothing else in the queue."""
    sql("UPDATE jobs SET status = 'failed' WHERE status IN ('queued','rendering')")
    ask("shop", who=who, more=shop or {})
    if logo:
        ask("logo", who=who, file=str(KEEP / logo))
    return ask("upload", who=who, file=str(file), more={"product_name": "Gift Box", "price": "450", **product})


def work(api=None):
    """One turn of the worker. Returns (went well, what it logged)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        ok = rw.run(api or server, once=True)
    logs.append(out.getvalue())
    return ok, out.getvalue()


def status(job):
    return sql("SELECT status, attempts, error, locked_by FROM jobs WHERE id = ?", job["job_id"])[0]


def ready_reel(during=None):
    """Stands in for the slow reel. during() runs at that moment, in the middle of a job."""
    def make_reel(template, job, boxes, out, originals, rendered):
        rendered()
        if during:
            during()
        shutil.copyfile(KEEP / "reel.mp4", out)
        return {"result": "PASS"}
    return mock.patch.object(motion, "make_reel", make_reel)


class T1_Jobs(unittest.TestCase):
    def tearDown(self):
        self.assertEqual(list(rw.CACHE.iterdir()), [], "photos were left behind")
        self.assertEqual(list(motion.JOBS.glob("render-*")), [], "working copies were left behind")

    def test_1_a_waiting_photo_becomes_finished_content(self):
        job = new_job("WHOLE", shop={"handle": ""}, logo="logo.png", mrp="499", offer="10% OFF")
        ok, said = work()
        self.assertTrue(ok, said)
        seen = ask("content", who="WHOLE")["jobs"][0]
        self.assertEqual(seen["status"], "done")
        self.assertEqual(sorted(seen["outputs"]), ["caption", "post_4x5", "reel", "status_9x16"])
        self.assertEqual(sql("SELECT COUNT(*) AS n FROM outputs WHERE job_id = ?", job["job_id"])[0]["n"], 5, "the four above and the check report")
        got = {k: base64.b64decode(ask("file", who="WHOLE", url=o["url"])) for k, o in seen["outputs"].items()}
        for kind, size in (("post_4x5", (1080, 1350)), ("status_9x16", (1080, 1920))):
            self.assertEqual(Image.open(io.BytesIO(got[kind])).size, size)
        caption = got["caption"].decode()
        self.assertIn("Gift Box", caption)
        self.assertIn("₹450 (MRP ₹499)", caption)
        (KEEP / "reel.mp4").write_bytes(got["reel"])
        facts = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration", "-of", "json", str(KEEP / "reel.mp4")], capture_output=True, text=True).stdout)
        self.assertEqual((facts["streams"][0]["width"], facts["streams"][0]["height"]), (1080, 1920))
        self.assertAlmostEqual(float(facts["format"]["duration"]), 10, delta=0.2)

    def test_1b_the_shop_sees_every_step_in_order(self):
        new_job("STEPS")
        seen, real = [], rw.Server.ask

        def ask_server(self, method, path, body=None, *a, **k):
            answer = real(self, method, path, body, *a, **k)
            if "/progress/" in path:
                seen.append((body["step"], ask("content", who="STEPS")["jobs"][0]["step"]))
            return answer
        with ready_reel(lambda: time.sleep(1)), mock.patch.object(rw.Server, "ask", ask_server):
            self.assertTrue(work()[0])
        self.assertEqual(seen, [(s, s) for s in ("cutout", "scene", "reel", "checking")])

    def test_1c_lost_step_messages_do_not_matter(self):
        new_job("NOSTEPS")
        real = rw.Server.ask

        def ask_server(self, method, path, *a, **k):
            if "/progress/" in path:
                raise rw.Offline
            return real(self, method, path, *a, **k)
        with ready_reel(), mock.patch.object(rw.Server, "ask", ask_server):
            self.assertTrue(work()[0])

    def test_2_a_changed_product_never_reaches_the_shop(self):
        job = new_job("TAMPER")
        real = stella.stills.compose

        def tampered(*args):
            img, box, rest = real(*args)
            return 255 - np.asarray(img), box, rest                          # the real check must notice this
        with ready_reel(), mock.patch.object(stella.stills, "compose", tampered):
            for n, want in ((1, "queued"), (2, "queued"), (3, "failed")):
                self.assertFalse(work()[0])
                now = status(job)
                self.assertEqual((now["status"], now["attempts"]), (want, n))
                self.assertEqual(now["error"], "The product check did not pass: post_4x5.jpg, status_9x16.jpg")
        self.assertEqual(ask("content", who="TAMPER")["jobs"][0]["outputs"], {})
        self.assertEqual(sql("SELECT COUNT(*) AS n FROM outputs WHERE job_id = ?", job["job_id"])[0]["n"], 0, "nothing was sent")
        self.assertIn("no job was waiting", work()[1])

    def test_3_a_job_taken_over_during_the_render_is_dropped(self):
        job = new_job("LATE")

        def too_late():
            sql("UPDATE jobs SET locked_at = locked_at - 16 * 60000 WHERE id = ?", job["job_id"])
            self.assertEqual(ask("claim")["job"]["id"], job["job_id"])
        with ready_reel(too_late):
            ok, said = work()
        self.assertFalse(ok)
        self.assertIn("no longer ours, dropped", said)
        now = status(job)
        self.assertEqual((now["status"], now["attempts"]), ("rendering", 2), "the other computer still has it")
        self.assertTrue(now["locked_by"].startswith("other:"))

    def test_4_a_photo_deleted_during_the_render_is_dropped(self):
        job = new_job("GONE")
        before = len(ask("files"))
        with ready_reel(lambda: ask("remove", who="GONE", id=job["photo_id"])):
            ok, said = work()
        self.assertFalse(ok)
        self.assertIn("no longer ours, dropped", said)
        self.assertEqual(len(ask("files")), before - 1)

    def test_5_stopping_by_hand_gives_the_job_back(self):
        job = new_job("STOP")
        before = signal.signal(signal.SIGINT, signal.default_int_handler)     # a program started in the background ignores Ctrl+C
        self.addCleanup(signal.signal, signal.SIGINT, before)
        with ready_reel(lambda: os.kill(os.getpid(), signal.SIGINT)), self.assertRaises(KeyboardInterrupt):
            work()
        self.assertEqual((status(job)["status"], status(job)["error"]), ("queued", "The Mac was stopped"))

    def test_6_reasons_are_plain_and_private(self):
        nothing = Image.new("L", (600, 600))                                 # the cut-out model found no product
        for file, reason in (("plain.png", "No clear product was found in the photo"), ("damaged.png", "The photo is damaged and cannot be opened")):
            job = new_job("PLAIN", file=KEEP / file)
            with mock.patch("rembg.remove", return_value=nothing):
                work()
            self.assertEqual(status(job)["error"], reason)

        def breaks():
            raise RuntimeError("Sharma Crockery 9837012456")
        with ready_reel(breaks):
            job = new_job("BREAK")
            _, said = work()
        self.assertEqual(status(job)["error"], "The engine could not make this pack")
        self.assertIn("engine error: RuntimeError at", said)

    def test_6b_a_damaged_logo_does_not_hold_back_the_content(self):
        new_job("LOGO", logo="damaged.png")
        with ready_reel():
            ok, said = work()
        self.assertTrue(ok, said)
        self.assertIn("using the initials", said)

    def test_7_no_internet_halfway_does_not_crash(self):
        job, real = new_job("CUT"), rw.Server.ask

        def ask_server(self, method, path, *a, **k):
            if "/output/" in path or "/done/" in path:
                raise rw.Offline
            return real(self, method, path, *a, **k)
        with ready_reel(), mock.patch.object(rw.Server, "ask", ask_server):
            self.assertFalse(work()[0])
        self.assertEqual(status(job)["status"], "rendering", "the server takes it back after 15 minutes")

    def test_8_old_leftovers_are_cleared_at_the_start_and_nothing_else(self):
        sql("UPDATE jobs SET status = 'failed' WHERE status IN ('queued','rendering')")
        old = "11111111-2222-4333-8444-555555555555"
        mine, other = motion.JOBS / f"render-{old}", motion.JOBS / f"render-keep-{os.getpid()}"
        for d in (rw.CACHE / old, mine, other):
            d.mkdir(parents=True)
        try:
            self.assertTrue(work()[0])
            self.assertFalse(mine.exists() or (rw.CACHE / old).exists())
            self.assertTrue(other.exists())
        finally:
            other.rmdir()


class T2_Talking(unittest.TestCase):
    """Waiting, trying again, and keeping the token at home. Uses a tiny pretend server."""
    def setUp(self):
        self.answers, self.calls = [], []
        test = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                test.calls.append((self.path, self.headers.get("Authorization")))
                code = test.answers.pop(0) if test.answers else 200
                self.send_response(code)
                if code == 302:
                    self.send_header("Location", "/elsewhere")
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")
            do_POST = do_GET

            def log_message(self, *_):
                pass
        self.http = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.server = rw.Server(f"http://127.0.0.1:{self.http.server_port}", TOKEN)
        self.waits = []
        p = mock.patch.object(rw.time, "sleep", self.waits.append)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)

    def test_three_tries_then_it_gives_up(self):
        self.answers = [500, 503]
        self.assertEqual(self.server.ask("GET", "/x")[0], b"{}")
        self.assertEqual(self.waits, [2, 6])
        self.answers = [500, 500, 500, 200]
        with self.assertRaises(rw.Offline):
            self.server.ask("GET", "/x")
        self.assertEqual(len(self.calls), 6)

    def test_a_clear_no_is_not_repeated_and_redirects_are_not_followed(self):
        for code, error in ((400, rw.Refused), (302, rw.Refused)):
            self.answers = [code]
            with self.assertRaises(error):
                self.server.ask("GET", "/x")
        self.answers = [409]
        with self.assertRaises(rw.LockLost):
            self.server.ask("POST", "/x", {}, lock="mine")
        self.assertEqual([c[0] for c in self.calls], ["/x"] * 3)

    def test_a_wrong_token_stops_with_a_clear_message(self):
        self.answers = [401]
        with self.assertRaisesRegex(rw.CannotStart, "did not accept the render token") as e:
            work(self.server)
        self.assertNotIn(TOKEN, str(e.exception))

    def test_only_safe_addresses(self):
        for bad in ("http://example.com", "https://example.com/path", "file:///etc", "https://a@b.com"):
            with self.assertRaises(rw.CannotStart):
                rw.Server(bad, TOKEN)

    def test_it_asks_every_5_seconds_and_survives_no_internet(self):
        class Enough(Exception):
            pass
        none, job = {"job": None}, {"job": {"id": "x"}}
        script = [none, rw.Offline(), none, none, none, job, none, Enough()]
        fake = mock.Mock()
        fake.claim.side_effect = script
        out = io.StringIO()
        with mock.patch.object(rw, "handle", return_value=True), mock.patch.object(motion, "prepare"), mock.patch.object(rw.cutout, "new_session"), contextlib.redirect_stdout(out), self.assertRaises(Enough):
            rw.run(fake)
        self.assertEqual(self.waits, [5] * 6)
        logs.append(out.getvalue())

    def test_two_workers_cannot_run_together(self):
        with rw.only_one(), self.assertRaisesRegex(rw.CannotStart, "already running"):
            work()


class T3_Log(unittest.TestCase):
    def test_nothing_private_was_logged(self):
        everything = "".join(logs)
        self.assertIn("rendered and checked", everything)
        for word in (TOKEN, *PRIVATE):
            self.assertNotIn(word, everything)
        for line in everything.splitlines():
            self.assertRegex(line, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d  ([0-9a-f]{8}|-       )  \S")
        if os.environ.get("SHOW_LOG"):
            print("\n" + logs[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
