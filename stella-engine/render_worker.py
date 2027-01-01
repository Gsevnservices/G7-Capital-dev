"""STELLA RENDER WORKER: this Mac takes waiting jobs from Stella's server, makes the Cinematic pack and sends it back.

    .venv/bin/python render_worker.py            keeps going until Ctrl+C
    .venv/bin/python render_worker.py --once     one job at most, then stops

What is private stays private:
  - the render token is read from the macOS Keychain, kept in memory only, and never logged
  - photos live in ~/Library/Caches/stella-render/<job id>/ and are deleted after every job, whatever happened
  - nothing is written in Documents, because iCloud would copy it to Apple's servers
  - the log holds the time, the first 8 characters of the job id, the step and the seconds. Nothing about the shop
"""
import argparse
import contextlib
import fcntl
import json
import os
import re
import shutil
import signal
import ssl
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import certifi
from PIL import Image

import stella
from engine import cutout, motion

# ═══ 1. SETTINGS ═══
API = "https://g7-stella-dev.gsevnservices.workers.dev"
CACHE = Path.home() / "Library" / "Caches" / "stella-render"     # outside Documents
ENGINE = CACHE.with_name("stella-render-engine")                 # the engine's packed templates and working copies, also outside
motion.BUILD, motion.JOBS = ENGINE / "build", ENGINE / "public" / "jobs"
IDLE = 5                                         # seconds between questions. A shop is waiting on its phone
RETRY_WAITS = (2, 6)                             # network trouble: 3 tries, with these waits between them
TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_DOWNLOAD = 20 * 1024 * 1024
UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
# What goes back to the server: its name for the file, our name, and the type. The check report travels with "done".
OUTPUTS = (("reel", "reel_cinematic.mp4", "video/mp4"), ("post_4x5", "post_4x5.jpg", "image/jpeg"),
           ("status_9x16", "status_9x16.jpg", "image/jpeg"), ("caption", "caption.txt", "text/plain"))


# ═══ 2. THINGS THAT CAN GO WRONG ═══
class LockLost(Exception):
    """The job is no longer ours (taken over, or the shop deleted the photo). Stop quietly."""


class Refused(Exception):
    """The server said no, and asking again would not help."""
    def __init__(self, status):
        super().__init__(f"the server answered {status}")
        self.status = status


class Offline(Exception):
    """No useful answer after all tries."""


class JobFailed(Exception):
    """The pack cannot be used. The message is short, plain, and says nothing about the shop."""


class CannotStart(Exception):
    """Something on this Mac has to be fixed by a person first."""


# ═══ 3. THE LOG ═══
def log(job, step, seconds=None):
    took = "" if seconds is None else f"  {seconds:.1f}s"
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {(job or '-')[:8]:8}  {step}{took}", flush=True)


# ═══ 4. THE TOKEN ═══
def keychain_token():
    """Read the render token from the Keychain. It is never printed, written down or passed to another program."""
    found = subprocess.run(["/usr/bin/security", "find-generic-password", "-a", "stella", "-s", "stella-render-token", "-w"], capture_output=True, text=True)
    token = found.stdout.strip()
    if found.returncode or not token:
        raise CannotStart("The render token is not in the Keychain. See README.md, \"Running the render worker\".")
    if not re.fullmatch(r"[\x21-\x7e]{16,512}", token):
        raise CannotStart("The render token in the Keychain does not look right. Save it again.")
    return token


# ═══ 5. TALKING TO THE SERVER ═══
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The token must never follow a redirect to another address."""
    def redirect_request(self, *args):
        return None


class Server:
    def __init__(self, api, token):
        if not re.fullmatch(r"https://[\w.-]+|http://(localhost|127\.0\.0\.1):\d+", api.rstrip("/")):
            raise CannotStart("--api must start with https:// (or be a server on this Mac).")
        self.api, self._token = api.rstrip("/"), token
        self._open = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where()))).open

    def ask(self, method, path, body=None, kind="application/json", lock=None, tries=3, timeout=90):
        """One call. Returns (bytes, content type). Tries again only when that could help."""
        headers = {"Authorization": "Bearer " + self._token, "User-Agent": "stella-render/1", "Content-Type": kind}
        if lock:
            headers["X-Job-Lock"] = lock
        if body is not None and not isinstance(body, bytes):
            body = json.dumps(body).encode()
        for left in range(tries - 1, -1, -1):
            try:
                t0 = time.perf_counter()
                with self._open(urllib.request.Request(self.api + path, data=body, headers=headers, method=method), timeout=timeout) as r:
                    self.first_answer = time.perf_counter() - t0        # how long the server took to start answering
                    data = r.read(MAX_DOWNLOAD + 1)
                    if len(data) > MAX_DOWNLOAD:
                        raise Refused(413)
                    return data, r.headers.get_content_type()
            except urllib.error.HTTPError as e:
                e.close()
                if lock and e.code in (404, 409):
                    raise LockLost from None
                if e.code < 500 and e.code not in (408, 429):
                    raise Refused(e.code) from None
            except OSError:                      # no internet, a broken connection, or no answer in time
                pass
            except Exception as e:               # half an answer
                if type(e).__module__ != "http.client":
                    raise
            if left:
                time.sleep(RETRY_WAITS[min(tries - 1 - left, len(RETRY_WAITS) - 1)])
        raise Offline

    def claim(self):
        # One try only: the loop asks again anyway, and a lost answer may already have taken a job.
        try:
            return json.loads(self.ask("POST", "/render/claim", {"worker": "mac"}, tries=1)[0])
        except ValueError:
            raise Offline from None


# ═══ 6. FROM THE JOB TO THE ENGINE ═══
def download(server, path, out):
    """Save a photo or logo next to `out`, with the ending that fits its type. Returns the file."""
    if not re.fullmatch(r"/render/(photo|logo)/[0-9a-f-]{36}", str(path)):
        raise JobFailed("The server sent an address this Mac does not know")
    data, kind = server.ask("GET", path)
    if kind not in TYPES:
        raise JobFailed("The photo is not a JPG, PNG or WEBP file")
    out = out.with_name(f"{out.name}.{TYPES[kind]}")
    out.write_bytes(data)
    try:
        with Image.open(out) as im:              # the server only reads the first bytes, so damage shows up here
            im.load()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise JobFailed("The photo is damaged and cannot be opened") from None
    return out


def shop_file(claim, folder, logo):
    """The claimed shop in the form of shops/*.json, so stella.py checks it exactly as it checks its own shop files."""
    s = claim["shop"]
    shop = {k: s.get(k) or "" for k in ("name", "city", "area", "address", "phone", "whatsapp", "language", "handle", "accent", "accent2", "category")}
    shop |= {"_demo": False, "logo": logo.name if logo else "", "default_offer": "", "festival": ""}
    path = folder / "shop.json"
    path.write_text(json.dumps(shop, ensure_ascii=False), encoding="utf-8")
    try:
        return stella.load_shop(path)
    except SystemExit:                           # its message could name details of the shop, so it is not passed on
        raise JobFailed("The shop profile is not complete") from None


def make(claim, server, folder, slug, session, step):
    """Download, render and check one job. Returns (folder with the files, check report)."""
    p, short = claim["photo"], claim["job"]["id"]
    t0 = time.perf_counter()
    # stella.py reads the price and MRP from the photo's name. The product's own name is given separately.
    tags = f"_rs{int(p['price'])}" + (f"_mrp{int(p['mrp'])}" if p.get("mrp") else "")
    photo = download(server, p["url"], folder / f"photo{tags}")
    wait = server.first_answer
    log(short, f"photo downloaded, {photo.stat().st_size / 1e6:.1f} MB, server answered after {wait:.1f}s", time.perf_counter() - t0)
    logo = None
    if claim["shop"].get("logo_url"):
        try:
            logo = download(server, claim["shop"]["logo_url"], folder / "logo")
        except JobFailed:                        # a bad logo must not hold back all of a shop's content
            log(short, "the logo cannot be opened, using the initials")
    shop, tpl = shop_file(claim, folder, logo)
    t0, out = time.perf_counter(), folder / "pack"
    try:
        with contextlib.redirect_stdout(None):   # the engine's own notes stay out of the log
            report, _ = stella.make_cinematic(photo, out, shop, tpl, p.get("offer") or "", session(), slug, name=p["product_name"], step=step)
    except ValueError as e:
        if "no clear product" in str(e):
            raise JobFailed("No clear product was found in the photo") from None
        raise
    log(short, "rendered and checked", time.perf_counter() - t0)
    bad = [name for name, r in report["outputs"].items() if r["result"] != "PASS"]
    if bad or report["result"] != "PASS":
        raise JobFailed("The product check did not pass: " + ", ".join(bad or ["report"]))
    return out, report


# ═══ 7. ONE JOB, FROM START TO FINISH ═══
@contextlib.contextmanager
def progress(server, job):
    """Gives a function that tells the shop's page what is happening. It works in the background, one message after the
    other, and a lost message does not matter: the next one, or the finished content, puts it right."""
    def send(name):
        with contextlib.suppress(LockLost, Refused, Offline):
            server.ask("POST", "/render/progress/" + job["id"], {"step": name}, lock=job["lock"], tries=1, timeout=10)
    pool = ThreadPoolExecutor(1)
    try:
        yield lambda name: pool.submit(send, name)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def send_all(server, job, out):
    """Send the four files at the same time. If one cannot be sent, its error is raised after the others have stopped."""
    def send(kind, name, mime):
        t0 = time.perf_counter()
        server.ask("POST", f"/render/output/{job['id']}?kind={kind}", (out / name).read_bytes(), mime, job["lock"])
        log(job["id"], f"sent {kind}", time.perf_counter() - t0)
    with ThreadPoolExecutor(len(OUTPUTS)) as pool:
        for sent in [pool.submit(send, *o) for o in OUTPUTS]:
            sent.result()


@contextlib.contextmanager
def awake():
    """Keep the Mac from going to sleep. caffeinate also stops by itself if this program disappears."""
    c = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        yield
    finally:
        c.terminate()
        c.wait()


def give_back(server, job, reason, tries=3):
    """Tell the server it did not work. It queues the job again, or gives up after the third try."""
    try:
        data, _ = server.ask("POST", "/render/done/" + job["id"], {"ok": False, "error": reason}, lock=job["lock"], tries=tries, timeout=20)
        log(job["id"], "not made: " + reason + (" (given up)" if json.loads(data).get("status") == "failed" else " (back in the queue)"))
    except LockLost:
        log(job["id"], "no longer ours, dropped")
    except (Offline, Refused, ValueError):
        log(job["id"], "not made: " + reason + " (the server could not be told; it takes the job back after 15 minutes)")


def handle(claim, server, session):
    """Returns True if the content reached the server. Never raises, except for Ctrl+C."""
    job, started = claim["job"], time.perf_counter()
    if not UUID.fullmatch(str(job["id"])):
        log(None, "the server sent a job this Mac does not understand")
        return False
    short, slug = job["id"], "render-" + job["id"]
    folder = CACHE / job["id"]
    log(short, f"job taken, try {job['attempt']}")
    try:
        with awake(), progress(server, job) as step:
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True, mode=0o700)
            out, report = make(claim, server, folder, slug, session, step)
            t0 = time.perf_counter()
            send_all(server, job, out)
            log(short, "everything sent", time.perf_counter() - t0)
            done = json.loads(server.ask("POST", "/render/done/" + job["id"], {"ok": True, "verify": report}, lock=job["lock"])[0])
            log(short, str(done.get("status")), time.perf_counter() - started)
            return done.get("status") == "done"
    except LockLost:
        log(short, "no longer ours, dropped")
    except JobFailed as e:
        give_back(server, job, str(e))
    except Offline:
        give_back(server, job, "The connection to the server was lost")
    except Refused as e:
        give_back(server, job, "A file is too big for the server" if e.status == 413 else f"The server refused a step ({e.status})")
    except KeyboardInterrupt:
        give_back(server, job, "The Mac was stopped", tries=1)
        raise
    except Exception as e:                       # the message may hold private details, so only the kind and the place are noted
        at = traceback.extract_tb(e.__traceback__)[-1]
        log(short, f"engine error: {type(e).__name__} at {Path(at.filename).name}:{at.lineno}")
        give_back(server, job, "The engine could not make this pack")
    finally:
        clean(job["id"])
    return False


# ═══ 8. CLEANING UP ═══
def clean(job_id="*"):
    """Delete the photo folder, and the engine's working copy of the product and shop details.

    "*" also clears what a crash or power cut left behind. Only folders made by this program match.
    """
    for folder in [*CACHE.glob(job_id), *motion.JOBS.glob("render-" + job_id)]:
        if UUID.fullmatch(folder.name.removeprefix("render-")):
            shutil.rmtree(folder, ignore_errors=True)
            if folder.exists():
                log(None, "a temporary folder could not be deleted")


@contextlib.contextmanager
def only_one():
    """Two workers on one Mac would delete each other's folders."""
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(CACHE.with_name(CACHE.name + ".lock"), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise CannotStart("The render worker is already running on this Mac.") from None
        yield


# ═══ 9. THE LOOP ═══
def run(server, once=False):
    """Ask for work again and again. Returns True if the last job went well, or there was none."""
    sessions = []

    def session():                               # the cut-out model is loaded once, then kept
        if not sessions:
            sessions.append(cutout.new_session())
        return sessions[0]

    offline = False
    with only_one():
        clean()
        motion.prepare()                         # before taking a job, so a missing tool never costs a try
        session()                                # also before, so the first shop does not wait for it
        log(None, "ready")
        while True:
            claim = None
            try:
                claim = server.claim()
                if offline:
                    log(None, "the server answers again")
                offline = False
            except Refused as e:
                raise CannotStart("The server did not accept the render token. Save the same token in the Keychain and on the server." if e.status == 401
                                  else f"The server refused to give out work ({e.status}).") from None
            except Offline:
                if not offline:
                    log(None, "the server cannot be reached, trying again")
                offline = True
            if claim and claim.get("job"):
                ok = handle(claim, server, session)
                if once:
                    return ok
                continue
            if once:
                log(None, "no job was waiting")
                return not offline
            time.sleep(IDLE)


def main():
    ap = argparse.ArgumentParser(description="Stella: make the content for waiting jobs on this Mac")
    ap.add_argument("--once", action="store_true", help="handle one job at most, then stop")
    ap.add_argument("--api", default=API, help="Stella's server (default: the dev server)")
    args = ap.parse_args()

    def stop(*_):                                # closing the window counts as Ctrl+C
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    try:
        sys.exit(0 if run(Server(args.api, keychain_token()), args.once) else 1)
    except (CannotStart, motion.MotionError) as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        log(None, "stopped")


if __name__ == "__main__":
    main()
