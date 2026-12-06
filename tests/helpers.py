"""시험 여러 파일이 같이 쓰는 도우미(시험 묶음은 없어요. unittest discover는 test*.py만 모아서 이 파일은 돌리지 않아요).

- ROOT(저장소 맨 위), TMP_BASE(임시 폴더를 둘 곳), LOCAL(프록시를 거치지 않는 여는 도구), ME(가짜 GitHub 아이디)
- free_port: 127.0.0.1의 빈 포트(기본 9400번대)
- FakeGitHub: gist API 일부, 기기 로그인, 도시 명단(/tm/members.json), 설치 없이 받는 파일(/raw/…)을 127.0.0.1에 띄워요
- copy_repo: 저장소를 임시 폴더에 복사해요(.git·내 팀 정보·tests는 빼요)
- run_node: node로 코드를 돌려 마지막 줄의 JSON을 돌려줘요

예전에는 tests/test_city.py에 있었어요. 그 파일이 불러오는 순간 city.html을 읽어서, 도시 페이지를 코드하이츠로 옮긴 뒤로는
이 도우미를 가져다 쓰는 다른 시험(test_images·test_live·test_setup·test_staff)까지 멈췄어요. 그래서 여기로 뗐어요.
파이썬 표준 라이브러리만 써요.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
TMP_BASE = "/private/tmp" if os.path.isdir("/private/tmp") else None
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))
ME = "tester"


def run_node(code):
    r = subprocess.run([shutil.which("node"), "-e", code], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise AssertionError(r.stderr[-3000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def free_port(lo=9400, hi=9499):
    for p in range(lo, hi + 1):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise RuntimeError(f"{lo}~{hi}번에 빈 포트가 없어요")


class _OneServer(ThreadingHTTPServer):
    allow_reuse_address = False   # 다른 시험 실행이 이미 쓰는 포트에는 붙지 않아요


class FakeGitHub:
    """gist API 일부(user, gists 목록·하나·만들기·고치기), 기기 로그인, 도시 명단(/tm/members.json),
    설치 없이 돌릴 때 받는 파일(/raw/<저장소 안 경로>, raw에 없으면 404).
    포트는 9400번대에서 고르되 확인하고 놓지 않고 그 자리에서 바로 열어요(동시에 도는 다른 시험과 겨루지 않게).
    calls에는 다른 시험 실행이 잘못 보낸 요청이 섞일 수 있어서, 엄격히 볼 때는 ours()(이 가짜가 아는 경로만)를 봐요."""

    PATHS = ("/login/", "/user", "/gists", "/tm/", "/raw/")

    def __init__(self):
        self.gists, self.calls, self.members, self.seq, self.raw = {}, [], [], 0, {}
        self.port = 0
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, obj):
                data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def body(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n).decode("utf-8") if n else ""
                if self.headers.get("Content-Type", "").startswith("application/x-www-form-urlencoded"):
                    return {k: v[0] for k, v in parse_qs(raw).items()}
                return json.loads(raw or "{}")

            def authed(self):
                return self.headers.get("Authorization", "").startswith("Bearer ")

            def do_GET(self):
                u = urlsplit(self.path)
                fake.calls.append(("GET", u.path, None))
                if u.path.startswith("/raw/"):
                    txt = fake.raw.get(u.path[len("/raw/"):])
                    if txt is None:
                        return self.reply(404, {"message": "Not Found"})
                    data = txt.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    return self.wfile.write(data)
                if u.path == "/tm/members.json":
                    return self.reply(200, {"members": fake.members})
                if not self.authed():
                    return self.reply(401, {"message": "Bad credentials"})
                if u.path == "/user":
                    return self.reply(200, {"login": ME})
                if u.path == "/gists":
                    return self.reply(200, [fake.view(g, False) for g in fake.gists.values()])
                m = re.match(r"^/gists/([0-9a-f]+)$", u.path)
                if m and m.group(1) in fake.gists:
                    return self.reply(200, fake.view(fake.gists[m.group(1)], True))
                return self.reply(404, {"message": "Not Found"})

            def do_POST(self):
                u, b = urlsplit(self.path), self.body()
                fake.calls.append(("POST", u.path, b))
                if u.path == "/login/device/code":
                    return self.reply(200, {"device_code": "devicecode123456", "user_code": "ABCD-1234", "verification_uri": f"http://127.0.0.1:{fake.port}/login/device",
                                            "interval": 1, "expires_in": 120})
                if u.path == "/login/oauth/access_token":
                    return self.reply(200, {"access_token": "faketoken_1234567890", "token_type": "bearer", "scope": "gist"})
                if u.path == "/gists" and self.authed():
                    fake.seq += 1
                    gid = f"{fake.seq:04d}abcdef0123456789"
                    fake.gists[gid] = {"id": gid, "public": b.get("public") is True, "description": b.get("description"),
                                       "files": {k: v["content"] for k, v in b["files"].items() if v}, "updated_at": f"2026-10-24T00:00:{fake.seq:02d}Z"}
                    return self.reply(201, fake.view(fake.gists[gid], True))
                return self.reply(404, {"message": "Not Found"})

            def do_PATCH(self):
                u, b = urlsplit(self.path), self.body()
                fake.calls.append(("PATCH", u.path, b))
                m = re.match(r"^/gists/([0-9a-f]+)$", u.path)
                if not (m and m.group(1) in fake.gists and self.authed()):
                    return self.reply(404, {"message": "Not Found"})
                g = fake.gists[m.group(1)]
                for k, v in b.get("files", {}).items():
                    if v is None:
                        g["files"].pop(k, None)
                    else:
                        g["files"][k] = v["content"]
                return self.reply(200, fake.view(g, True))

        self.srv = None
        for port in range(9400, 9500):
            try:
                self.srv = _OneServer(("127.0.0.1", port), H)
                break
            except OSError:
                continue
        if self.srv is None:
            raise RuntimeError("9400번대에 빈 포트가 없어요")
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.port}"

    def view(self, g, content):
        files = {k: dict({"filename": k, "truncated": False}, **({"content": v} if content else {})) for k, v in g["files"].items()}
        return {"id": g["id"], "public": g["public"], "owner": {"login": ME}, "description": g.get("description"), "files": files,
                "updated_at": g["updated_at"], "html_url": f"https://gist.github.com/{ME}/{g['id']}"}

    def add(self, files):
        self.seq += 1
        gid = f"{self.seq:04d}fedcba9876543210"
        self.gists[gid] = {"id": gid, "public": True, "description": "x", "files": dict(files), "updated_at": f"2026-10-23T00:00:{self.seq:02d}Z"}
        return gid

    def doc(self, gid, name):
        t = self.gists[gid]["files"].get(name)
        return None if t is None else json.loads(t)

    def ours(self):
        """이 가짜가 아는 경로로 온 요청만(다른 시험 실행이 잘못 보낸 GET / 같은 건 빼요)."""
        return [c for c in self.calls if c[1] == "/user" or c[1].startswith(self.PATHS)]

    def writes(self):
        return [c for c in self.calls if c[0] in ("PATCH",) or (c[0] == "POST" and c[1] == "/gists")]

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def copy_repo(dst):
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", ".claude", "org.json", "setup.json", "public.json", "teams",
                                                              "hq", "outbox", ".update", ".usage", "tests"))
    return dst
