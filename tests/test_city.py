"""에이전시티 도시 U-12 시험: 나라(profile.country)·공개 미리보기 지문·자동 올리기 간격·참가 명령 태그·화면 글의 token-meter 이름.
U-40 코드하이츠로 옮기기: 넘김 페이지(pages/index.html)·명단 주소(env → org.json city.registry → 코드하이츠)·/city.html 넘김·앱의 '도시' 링크·안내서 앵커.

python3 -m unittest tests/test_city.py -v      (저장소 맨 위에서)

도시 페이지(city.html)와 설치 없이 참가하는 명령(bin/city_join.py)은 코드하이츠(codeheights 저장소)로 옮겼어요. 그 시험(참가 명령, 숫자 거르기,
'나' 표시, 참가 처리 중, 순위 줄·순위표, 카드 그림, 화면)도 그쪽으로 옮겨서 여기에는 없어요. 여기는 앱이 쓰는 것만 봐요.

진짜 GitHub·gist·도시 명단은 쓰지 않아요. 127.0.0.1의 빈 포트(9400번대)에 가짜 GitHub(gist API·기기 로그인)과 가짜 명단을 띄우고,
저장소를 임시 폴더(/private/tmp 아래)에 복사해 그 안에서 서버(office_server.py)·공개 도우미(bin/office_public.py)를 돌려요.
HOME도 임시 폴더라 이 컴퓨터의 Claude 기록·설정은 읽지 않아요. 넘김 페이지와 앱 화면 시험은 그 코드를 꺼내 node에서 가짜 주변과 함께 돌려요
(node가 없으면 건너뛰어요. 포트를 열지 않아요). 파이썬 표준 라이브러리만 써요.
"""
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import LOCAL, ME, ROOT, TMP_BASE, FakeGitHub, copy_repo, free_port, run_node   # noqa: E402

CITY_SITE = "https://min-heee.github.io/codeheights/"   # 공개 도시(코드하이츠). office_server.py·office.src.html의 CITY_SITE, 넘김 페이지가 가는 곳
JOIN_CMD = re.compile(r"raw\.githubusercontent\.com/Min-heee/([^/\s]+)/([^/\s]+)/bin/city_join\.py")   # 설치 없이 참가하는 명령


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class CountryList(unittest.TestCase):
    def test_countries_file(self):
        with open(os.path.join(ROOT, "city", "countries.json"), encoding="utf-8") as f:
            c = json.load(f)
        self.assertEqual(len(c), 249)
        self.assertEqual(c, sorted(set(c)))
        self.assertTrue(all(re.match(r"^[A-Z]{2}$", x) for x in c))
        for x in ("KR", "JP", "US", "DE", "GB", "TW", "PS", "XK" if "XK" in c else "KR"):
            self.assertIn(x, c)
        self.assertNotIn("XX", c)

    @staticmethod
    def join_refs():
        """README·docs/*.md에 적힌 설치 없이 참가하는 명령의 (저장소, 태그) 목록."""
        out = []
        for p in ["README.md"] + [os.path.join("docs", n) for n in sorted(os.listdir(os.path.join(ROOT, "docs"))) if n.endswith(".md")]:
            out += [(p,) + m for m in JOIN_CMD.findall(read(p))]
        return out

    def test_join_ref_matches(self):
        """참가 명령은 이제 코드하이츠 저장소의 것이에요(이 저장소의 bin/city_join.py는 옮겼어요). README와 GUIDE의 명령이 같은 태그를 받아요."""
        for gone in (("bin", "city_join.py"), ("city.html",), ("examples", "city")):   # 도시 페이지·예시도 코드하이츠에만 있어요(두 벌이 되지 않게)
            self.assertFalse(os.path.exists(os.path.join(ROOT, *gone)), gone)
        refs = self.join_refs()
        self.assertEqual({p for p, _, _ in refs}, {"README.md", os.path.join("docs", "GUIDE.md")}, refs)
        self.assertEqual({repo for _, repo, _ in refs}, {"codeheights"}, refs)
        self.assertEqual(len({ref for _, _, ref in refs}), 1, refs)
        for p in ("README.md", os.path.join("docs", "GUIDE.md")):
            self.assertNotRegex(read(p), r"Min-heee/agencity/(?:blob/)?[^/\s]+/bin/city_join\.py", p)

    def test_join_ref_is_version(self):
        """명령 태그는 코드하이츠가 릴리스한 판(vX.Y.Z, 첫 태그 v1.0.0)이에요. main처럼 움직이는 이름이면 붙여 넣은 명령이 바뀔 수 있어요.
        에이전시티 VERSION과는 따로 올라가요(코드하이츠는 package.json version과 같게 올려요)."""
        ref = self.join_refs()[0][2]
        self.assertRegex(ref, r"^v\d+\.\d+\.\d+$")
        self.assertGreaterEqual(tuple(int(x) for x in ref[1:].split(".")), (1, 0, 0))

    def test_no_token_meter_name_on_screen(self):
        """대표 결정(2026-10-23): 화면 글과 문서 본문에는 token-meter 이름을 쓰지 않아요. 구조상 그대로인 것(주소, 파일 이름 token-meter.json)만 남아요.
        도시 화면 글(예전 city.html의 T)은 코드하이츠로 옮겨서 그쪽 시험이 봐요. 여기는 문서, 넘김 페이지, start.py 안내 글이에요."""
        docs = [os.path.join(ROOT, "README.md")] + [os.path.join(ROOT, "docs", n) for n in sorted(os.listdir(os.path.join(ROOT, "docs")))
                                                    if n.endswith(".md")]
        for p in docs + [os.path.join(ROOT, "pages", "index.html"), os.path.join(ROOT, "start.py")]:
            with open(p, encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    x = re.sub(r"https?://[^\s)\]>`]+", "", line).replace("token-meter.json", "")
                    self.assertNotIn("token-meter", x, f"{os.path.relpath(p, ROOT)}:{i}")

    def test_public_copy_says_all_that_goes_up(self):
        """토큰 수만 올라가는 것처럼 좁게 쓰지 않아요. 횟수와 환산액, 모델 이름·날짜·시간대·고른 나라도 올라가요. 로그는 읽으니 '읽지 않아요'라고 하지 않아요."""
        narrow = ("토큰 수만", "토큰 숫자만 ", "토큰 수·모델 이름·시각만", "나가는 것: 토큰 수", "토큰 숫자와 고른 나라만", "토큰 숫자(와 고른 나라)만", "숫자(와 고른 나라)만", "토큰 수, 날짜별", "대화 글은 읽지 않아요", "세션 정보는 올리지",
                  "Only token counts", "token numbers only", "Token numbers", "token count", "chat text is not read", "session details", "**숫자만**", "(숫자만)", "숫자만 올려",
                  "numbers only", "(numbers only)")
        for name in ("README.md", "office.src.html", "office_server.py", "start.py", os.path.join("pages", "index.html"), os.path.join("bin", "token_meter.py"),
                     os.path.join("docs", "GUIDE.md"), os.path.join("docs", "VISION.md")):
            self.assertEqual([x for x in narrow if x in read(name)], [], name)
        self.assertIn("나가는 것: 숫자(토큰·횟수·환산액)·모델 이름·날짜·시간대", read("office.src.html"))
        all_ko = "숫자(토큰·횟수·환산액)·모델 이름·날짜·시간대와 고른 나라"
        self.assertIn(all_ko, read("README.md"))
        self.assertIn(all_ko, read("docs", "GUIDE.md"))
        readme = read("README.md")
        self.assertIn("numbers (tokens, counts, cost estimate)", readme)
        self.assertIn("with model names, your time zone and the country you pick", readme)
        # 앱에서 도시에 올리면 agencity.json도 나가요(bin/office_public.py: profile의 소개·동네, 층의 이름·소개·동네·책상·지금 하는 일·업무판 제목)
        office_ko = next(l for l in readme.splitlines() if "**도시에 올리기**를 하면" in l)
        for w in ("소개 한 줄", "동네", "역할 이름·상태", "지금 하는 일", "업무판 제목"):
            self.assertIn(w, office_ko, w)
        office_en = next(l for l in readme.splitlines() if "Publishing from the app (도시에 올리기)" in l)
        for w in ("one-line intro", "district", "role names and status", "current task line", "board titles"):
            self.assertIn(w, office_en, w)

    def test_pages_ships_redirect(self):
        """예전 공개 도시 자리(/agencity/)에는 넘김 페이지(index.html)와 예전 미리보기 그림(city.jpg)만 올려요. 도시 페이지·나라 목록·예시는 코드하이츠에 있어요."""
        yml = read(".github", "workflows", "city.yml")
        self.assertEqual(re.findall(r"^\s*cp (\S+) (_site/\S+)\s*$", yml, re.M), [("pages/index.html", "_site/index.html"), ("docs/city.jpg", "_site/city.jpg")])
        self.assertEqual([x.strip() for x in re.findall(r"^\s*(?:touch|mkdir -p|rsync|cat|echo)\b.*_site.*$", yml, re.M)], ["mkdir -p _site", "touch _site/.nojekyll"])
        for gone in ("city.html", "countries", "examples/city"):
            self.assertNotIn(gone, re.sub(r"^#.*$", "", yml, flags=re.M), gone)
        paths = re.search(r"paths:\n((?:\s+- .*\n)+)", yml).group(1)
        self.assertEqual(re.findall(r"- '([^']+)'", paths), ["pages/**", "docs/city.jpg", ".github/workflows/city.yml"])
        for p in ("pages/index.html", "docs/city.jpg"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, p)), p)
        self.assertEqual(sorted(os.listdir(os.path.join(ROOT, "pages"))), ["index.html"])   # 다른 파일은 올리지 않으니 두지도 않아요

    def test_install_keeps_public_json(self):
        """나라는 public.json에 저장해요. 다시 설치해도 그 파일은 그대로여야 해요."""
        with open(os.path.join(ROOT, "install.sh"), encoding="utf-8") as f:
            line = next(x for x in f if x.strip().startswith("for x in org.json"))
        self.assertIn("public.json", line)

    def test_guide_says_change_and_remove_country(self):
        """설치 없이 참가한 사람이 나라를 바꾸고 빼는 법은 안내서에 남겨요(코드하이츠 README에는 처음 고르는 법만 있어요).
        명령의 --country는 KR처럼 두 글자 코드나 none(빼기)을 받아요."""
        sec = read("docs", "GUIDE.md").split("### 설치 없이 참가하기", 1)[1].split("\n### ", 1)[0]
        self.assertIn("`--country JP`", sec)
        self.assertIn("`--country none`", sec)


class OfficeServer(unittest.TestCase):
    """서버의 공개 범위·나라·미리보기 지문·올리기(가짜 GitHub)."""

    @classmethod
    def setUpClass(cls):
        cls.gh = FakeGitHub()
        cls.tmp = tempfile.mkdtemp(prefix="agencity-u12-", dir=TMP_BASE)
        cls.dir = copy_repo(os.path.join(cls.tmp, "app"))
        cls.home = os.path.join(cls.tmp, "home")
        cls.conf = os.path.join(cls.tmp, "conf")
        os.makedirs(cls.home)
        os.makedirs(cls.conf)
        shutil.copy(os.path.join(cls.dir, "examples", "org.example.json"), os.path.join(cls.dir, "org.json"))
        with open(os.path.join(cls.conf, "github-token.json"), "w") as f:
            json.dump({"login": ME, "token": "testtoken_1234567890", "scope": "gist"}, f)
        os.chmod(os.path.join(cls.conf, "github-token.json"), 0o600)
        cls.meter_gist = cls.gh.add({"token-meter.json": json.dumps({"schema": 1, "app": "token-meter", "login": ME, "entries": []}),
                                     "agencity.json": json.dumps({"schema": 1, "app": "agencity", "login": ME, "profile": {"intro": "", "country": "JP"}, "floors": []})})
        with open(os.path.join(cls.dir, "setup.json"), "w") as f:
            json.dump({"done": True, "github": {"login": ME, "via": "device"}, "tokenMeter": {"gist": cls.meter_gist, "login": ME},
                       "update": {"enabled": False}}, f)
        subprocess.run([sys.executable, "-I", "build.py"], cwd=cls.dir, check=True, capture_output=True)
        cls.port = free_port()
        env = dict(os.environ, HOME=cls.home, OFFICE_PORT=str(cls.port), AGENCITY_CONFIG_DIR=cls.conf, AGENCITY_GITHUB_API=cls.gh.url,
                   AGENCITY_GITHUB_BASE=cls.gh.url, AGENCITY_TOKEN_METER_BASE=cls.gh.url + "/tm", AGENCITY_UPDATE_INTERVAL="0")
        cls.proc = subprocess.Popen([sys.executable, "-I", "office_server.py"], cwd=cls.dir, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.base = f"http://127.0.0.1:{cls.port}"
        for _ in range(100):
            try:
                page = LOCAL.open(cls.base + "/", timeout=2).read().decode("utf-8")
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("서버가 켜지지 않았어요")
        cls.token = re.search(r"const TOKEN = '([A-Za-z0-9_-]{20,})'", page).group(1)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(5)
        cls.gh.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def post(self, path, body):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode("utf-8"), method="POST", headers={
            "Content-Type": "application/json", "Origin": self.base, "X-Office-Token": self.token})
        try:
            with LOCAL.open(req, timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def get(self, path):
        try:
            with LOCAL.open(self.base + path, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, b""

    def public(self):
        with open(os.path.join(self.dir, "public.json"), encoding="utf-8") as f:
            return json.load(f)

    def gist_country(self):
        return (self.gh.doc(self.meter_gist, "agencity.json") or {}).get("profile", {}).get("country")

    def publish(self, expect_keep=None):
        code, pv = self.post("/api/setup/publish", {"preview": True})
        self.assertEqual(code, 200, pv)
        if expect_keep is not None:
            self.assertIs(pv["keepCountry"], expect_keep)
        code, res = self.post("/api/setup/publish", {"digest": pv["digest"]})
        self.assertEqual(code, 200, res)
        return pv, res

    def test_1_state_and_files(self):
        code, st = self.post("/api/setup/state", {})
        self.assertEqual(code, 200)
        self.assertEqual(len(st["countries"]), 249)
        self.assertIsNone(st["country"])
        self.assertEqual(self.get("/city/countries.json")[0], 200)
        self.assertEqual(self.get("/city/../setup.json")[0], 404)
        self.assertEqual(self.get("/city/")[0], 404)

    def test_2_keep_country_from_gist(self):
        """이 맥에서 나라를 정한 적이 없으면, 층을 올릴 때 gist에 있는 나라(JP)를 지우지 않아요."""
        code, _ = self.post("/api/setup/visibility", {"visibility": {"demo": "names"}})
        self.assertEqual(code, 200)
        self.assertNotIn("country", self.public().get("profile", {}))
        pv, res = self.publish(expect_keep=True)
        self.assertNotIn("country", pv["preview"]["profile"])
        self.assertEqual(self.gist_country(), "JP")
        self.assertEqual(res["country"], "JP")
        self.assertEqual(len(self.gh.doc(self.meter_gist, "agencity.json")["floors"]), 1)

    def test_3_digest_guard(self):
        code, res = self.post("/api/setup/publish", {})
        self.assertEqual(code, 409)
        code, pv = self.post("/api/setup/publish", {"preview": True})
        self.post("/api/setup/visibility", {"country": "KR"})   # 확인 상자를 띄운 뒤 다른 창에서 나라를 바꿨어요
        code, res = self.post("/api/setup/publish", {"digest": pv["digest"]})
        self.assertEqual(code, 409, res)
        self.assertIn("달라졌어요", res["error"])

    def test_4_pick_country(self):
        self.assertEqual(self.post("/api/setup/visibility", {"country": "KR"})[0], 200)
        self.assertEqual(self.post("/api/setup/state", {})[1]["country"], "KR")
        pv, res = self.publish(expect_keep=False)
        self.assertEqual(pv["preview"]["profile"]["country"], "KR")
        self.assertEqual(self.gist_country(), "KR")
        st = self.post("/api/setup/state", {})[1]
        self.assertEqual(st["published"]["country"], "KR")
        self.assertIs(st["published"]["current"], True)

    def test_5_bad_country(self):
        for v in ("kr", "XX", "KOR", 7, " KR"):
            self.assertEqual(self.post("/api/setup/visibility", {"country": v})[0], 400, v)

    def test_6_country_without_floors_still_publishes(self):
        """층을 모두 비공개로 해도 나라를 골랐으면 나라는 나가요(층 없이 건물만 세운 사람도 나라 구역에)."""
        self.post("/api/setup/visibility", {"visibility": {"demo": "private"}, "country": "DE"})
        pv, res = self.publish(expect_keep=False)
        self.assertEqual(pv["preview"]["floors"], [])
        self.assertEqual(self.gist_country(), "DE")
        self.assertEqual(res["floors"], 0)

    def test_7_take_down_removes_country(self):
        """도시에서 내리기(공개할 층도 고른 나라도 없음): 정한 적 없는 나라라도 gist의 나라를 같이 빼요(결재 20261024-U-14-1)."""
        g = self.gh.gists[self.meter_gist]
        doc = json.loads(g["files"]["agencity.json"])
        doc["profile"]["country"] = "JP"
        g["files"]["agencity.json"] = json.dumps(doc)
        self.post("/api/setup/visibility", {"visibility": {"demo": "private"}})
        cur = self.public()
        cur["profile"].pop("country", None)   # 정한 적 없음
        with open(os.path.join(self.dir, "public.json"), "w", encoding="utf-8") as f:
            json.dump(cur, f)
        pv, res = self.publish(expect_keep=False)
        self.assertIsNone(self.gist_country())
        self.assertEqual(self.gh.doc(self.meter_gist, "agencity.json")["floors"], [])
        self.assertIsNone(res["country"])

    def test_8_auto_setting_marks_hourly(self):
        self.assertEqual(self.post("/api/setup/meter/settings", {"auto": True})[0], 200)
        with open(os.path.join(self.dir, "setup.json"), encoding="utf-8") as f:
            tm = json.load(f)["tokenMeter"]
        self.assertIs(tm["auto"], True)
        self.assertIs(tm["hourly"], True)
        self.post("/api/setup/meter/settings", {"auto": False})
        with open(os.path.join(self.dir, "setup.json"), encoding="utf-8") as f:
            tm = json.load(f)["tokenMeter"]
        self.assertNotIn("hourly", tm)


    def raw(self, method, path, host=None):
        """넘김을 따라가지 않고 (상태, Location, Cache-Control)만 봐요(urllib는 302를 따라가 바깥 주소로 나가요)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            c.putheader("Host", host or f"127.0.0.1:{self.port}")
            c.endheaders()
            r = c.getresponse()
            r.read()
            return r.status, r.getheader("Location"), r.getheader("Cache-Control")
        finally:
            c.close()

    def test_9a_city_moved(self):
        """예전 앱 안 도시 주소(/city.html)는 코드하이츠로 넘겨요(302, GET·HEAD). 쿼리(?who=…&lang=…)는 그대로, 머리글에 못 넣는 글자만 %로 바꿔요.
        #me 같은 조각은 브라우저가 넘긴 주소에 다시 붙여요. 다른 Host로 온 요청은 넘기지 않고 막아요."""
        for q, want in (("", ""), ("?", ""), ("?who=x", "?who=x"), ("?who=Min-heee&lang=en", "?who=Min-heee&lang=en"),
                        ("?who=%E3%81%82&view=buildings", "?who=%E3%81%82&view=buildings"), ('?who="<b>', "?who=%22%3Cb%3E")):
            for method in ("GET", "HEAD"):
                self.assertEqual(self.raw(method, "/city.html" + q), (302, CITY_SITE + want, "no-store"), (method, q))
        for method in ("GET", "HEAD"):
            self.assertEqual(self.raw(method, "/city.html?who=x", host="evil.example")[0], 403, method)
            self.assertEqual(self.raw(method, "/city.html?who=x", host=f"localhost:{self.port}")[:2], (302, CITY_SITE + "?who=x"), method)
        # %로 바꾸지 않은 UTF-8(날 한글, curl이나 즐겨찾기 도구가 보내요)도 원래 바이트대로 %로 바꿔요(두 번 인코딩하지 않아요)
        for target, want in ((b"/city.html?who=\xed\x95\x9c", "?who=%ED%95%9C"), (b"/city.html?who=\xed\x95\x9c&lang=en", "?who=%ED%95%9C&lang=en"),
                             (b"/city.html?q=caf\xc3\xa9%20x", "?q=caf%C3%A9%20x")):
            for method in ("GET", "HEAD"):
                self.assertEqual(self.raw_bytes(method, target), (302, CITY_SITE + want), (method, target))

    def raw_bytes(self, method, target):
        """요청 줄을 바이트 그대로 보내요(http.client는 ASCII 아닌 주소를 보내지 않아요). (상태, Location)."""
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        try:
            s.sendall(method.encode() + b" " + target + b" HTTP/1.1\r\nHost: 127.0.0.1:" + str(self.port).encode() + b"\r\nConnection: close\r\n\r\n")
            r = http.client.HTTPResponse(s, method=method)
            r.begin()
            r.read()
            return r.status, r.getheader("Location")
        finally:
            s.close()

    def test_9b_old_city_files_not_served(self):
        """깔린 폴더에 예전 도시 파일(city.html, examples/city/)이 남아 있어도 내주지 않아요(install.sh는 파일을 지우지 않아요). 다른 꼴의 주소로 와도요.
        나라 목록(city/countries.json)은 앱이 써서 그대로 내줘요. 첫 화면 머리의 '도시 ↗'는 코드하이츠를 새 창으로 열어요."""
        with open(os.path.join(self.dir, "city.html"), "w", encoding="utf-8") as f:
            f.write("<p>old city</p>")
        os.makedirs(os.path.join(self.dir, "examples", "city"), exist_ok=True)
        with open(os.path.join(self.dir, "examples", "city", "demo.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        for p in ("/./city.html", "/City.html", "/CITY.HTML", "/%63ity.html", "/city.html/", "/examples/city/demo.json", "/examples/city/",
                  "/examples/./city/demo.json", "/x/../city.html"):
            self.assertEqual(self.raw("GET", p)[0], 404, p)
            self.assertEqual(self.raw("HEAD", p)[0], 404, p)
        self.assertEqual(self.raw("GET", "/city.html")[:2], (302, CITY_SITE))
        for method in ("GET", "HEAD"):   # 새 파이썬은 //로 시작하는 주소를 /city.html로 고쳐 받아서 넘기고, 예전 파이썬은 404예요. 옛 파일은 어느 쪽도 안 나가요
            self.assertIn(self.raw(method, "//city.html")[:2], ((302, CITY_SITE), (404, None)), method)
        self.assertEqual(self.get("/city/countries.json")[0], 200)
        page = self.get("/")[1].decode("utf-8")
        self.assertIn(f'<a class="live" href="{CITY_SITE}" target="_blank" rel="noopener" style="text-decoration:none">도시 ↗</a>', page)
        self.assertNotIn('href="city.html', page)


class OfficePublicUnit(unittest.TestCase):
    """bin/office_public.py의 나라 걸러내기와 지문."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("op", os.path.join(ROOT, "bin", "office_public.py"))
        cls.op = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.op)

    def test_country_of(self):
        codes = self.op.countries()
        self.assertEqual(self.op.country_of("KR", codes), "KR")
        for v in ("kr", "XX", "KOR", "", None, 3, "K R", "KR\n"):
            self.assertIsNone(self.op.country_of(v, codes), v)

    def test_digest_ignores_time_and_desk_state(self):
        a = {"schema": 1, "updatedAt": "1", "profile": {"intro": ""}, "floors": [{"floor": 1, "desks": [{"role": "팀장", "state": "대기"}]}]}
        b = json.loads(json.dumps(a))
        b["updatedAt"] = "2"
        b["floors"][0]["desks"][0]["state"] = "일하는 중"
        self.assertEqual(self.op.digest_of(a, False), self.op.digest_of(b, False))
        self.assertNotEqual(self.op.digest_of(a, False), self.op.digest_of(a, True))
        b["floors"][0]["desks"][0]["role"] = "개발자"
        self.assertNotEqual(self.op.digest_of(a, False), self.op.digest_of(b, False))


class AutoUploadGap(unittest.TestCase):
    """자동으로 올리기: 이번 판에서 켠 사람은 1시간마다(55분), 예전 판에서 켠 하루 한 번은 20시간마다."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        cls.tmp = tempfile.mkdtemp(prefix="agencity-u12-auto-", dir=TMP_BASE)
        d = copy_repo(os.path.join(cls.tmp, "app"))
        os.environ.setdefault("AGENCITY_CONFIG_DIR", os.path.join(cls.tmp, "conf"))
        spec = importlib.util.spec_from_file_location("osrv", os.path.join(d, "office_server.py"))
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def started(self, hourly, minutes_ago):
        m, started = self.m, []
        t = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - minutes_ago * 60))
        m.tm_conf = lambda s=None: {"auto": True, "hourly": True if hourly else None, "t": t, "autoAt": None, "gist": "abc12", "login": ME,
                                    "hash": None, "autoErr": None, "joinAt": None}
        m.github_state = lambda s=None: {"login": ME, "via": "device"}
        m.TM_AUTO["running"] = False

        class T:
            def __init__(self, target=None, args=(), name=None, daemon=None):
                started.append(name)

            def start(self):
                pass
        real = m.threading.Thread
        m.threading.Thread = T
        try:
            m.tm_maybe_auto()
        finally:
            m.threading.Thread = real
        return bool(started)

    def test_hourly(self):
        self.assertFalse(self.started(True, 30))
        self.assertTrue(self.started(True, 56))

    def test_old_daily(self):
        self.assertFalse(self.started(False, 120))
        self.assertTrue(self.started(False, 21 * 60))


# ── U-40 코드하이츠로 옮기기 ─────────────────────────────────────────────
class RedirectPage(unittest.TestCase):
    """예전 공개 도시 자리(min-heee.github.io/agencity/)의 넘김 페이지(pages/index.html, city.yml이 index.html로 올려요)."""

    def test_head_and_words(self):
        """canonical·og:url은 코드하이츠, og:title도 코드하이츠예요. og:image는 빼요(정4 a, 옛 그림 간판이 '에이전시티 도시'라서).
        머리의 자동 넘김(meta refresh)은 쓰지 않고, 밖에서 받는 글꼴·스크립트·그림이 없어요. JS가 꺼져 있어도 글과 링크가 보여요."""
        page = read("pages", "index.html")
        self.assertIn('<html lang="ko">', page)
        self.assertIn(f'<link rel="canonical" href="{CITY_SITE}">', page)
        self.assertIn(f'<meta property="og:url" content="{CITY_SITE}">', page)
        title = re.search(r'<meta property="og:title" content="([^"]+)">', page).group(1)
        self.assertIn("코드하이츠", title)
        self.assertIn("Code Heights", title)
        for gone in ("og:image", "twitter:", "token-meter"):
            self.assertNotIn(gone, page)
        self.assertNotRegex(page.lower(), r"http-equiv|\brefresh\b")
        self.assertNotRegex(page, r"\bsrc\s*=|@import|url\(|<link\b(?![^>]*\brel=\"canonical\")")
        self.assertEqual(set(re.findall(r'\bhref="([^"]*)"', page)), {CITY_SITE})
        body = re.search(r"<body>(.*)</body>", re.sub(r"<script>.*?</script>", "", page, flags=re.S), re.S).group(1)
        self.assertIn("<h1>코드하이츠로 옮겼어요</h1>", body)
        self.assertIn(f'<a id="go" href="{CITY_SITE}">min-heee.github.io/codeheights</a>', body)
        self.assertIn('lang="en">The Agencity city moved to Code Heights.', body)

    @unittest.skipUnless(shutil.which("node"), "node가 없어요(넘김 스크립트는 node로 돌려요)")
    def test_script_carries_tail(self):
        """넘김 스크립트는 받은 주소 꼬리(?who=…&lang=…, #me)를 그대로 붙여 코드하이츠로 한 번 넘겨요(replace라 뒤로 가기에 남지 않아요).
        보이는 링크도 같은 주소로 바꿔요."""
        scripts = re.findall(r"<script>(.*?)</script>", read("pages", "index.html"), re.S)
        self.assertEqual(len(scripts), 1)
        cases = [["", ""], ["?who=x&lang=en", "#me"], ["?who=%E3%81%82", ""], ["", "#me"], ["?view=buildings&who=Min-heee", "#me"]]
        code = """
const SCRIPT = %s, CASES = %s, out = [];
for (const [search, hash] of CASES) {
  let to = null, ready = null;
  const go = { href: 'x' };
  const location = { search, hash, assign() { throw new Error('assign'); }, replace(u) { if (to !== null) throw new Error('twice'); to = u; } };
  const document = { addEventListener(ev, fn) { if (ev === 'DOMContentLoaded') ready = fn; }, getElementById(id) { return id === 'go' ? go : null; } };
  new Function('location', 'document', SCRIPT)(location, document);
  if (ready) ready();
  out.push([to, go.href]);
}
console.log(JSON.stringify(out));
""" % (json.dumps(scripts[0]), json.dumps(cases))
        self.assertEqual(run_node(code), [[CITY_SITE + s + h] * 2 for s, h in cases])


class TmRegistry(unittest.TestCase):
    """서버의 명단 주소(tm_base): 시험용 env AGENCITY_TOKEN_METER_BASE → org.json의 city.registry → 코드하이츠 순(명세 7장).
    org.json은 부를 때마다 읽고, registry를 바꾸면 기억한 명단을 버려요. 바깥 env에 시험용 주소가 있어도 지우고 불러온 서버 코드로 봐요."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="agencity-u40-registry-", dir=TMP_BASE)
        cls.dir = copy_repo(os.path.join(cls.tmp, "app"))
        cls.m = cls.load(None)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def load(cls, env_base):
        import importlib.util
        with mock.patch.dict(os.environ, {"AGENCITY_CONFIG_DIR": os.path.join(cls.tmp, "conf"), "HOME": os.path.join(cls.tmp, "home")}):
            os.environ.pop("AGENCITY_TOKEN_METER_BASE", None)
            if env_base is not None:
                os.environ["AGENCITY_TOKEN_METER_BASE"] = env_base
            spec = importlib.util.spec_from_file_location("osrv_registry", os.path.join(cls.dir, "office_server.py"))
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
        return m

    def set_org(self, value):
        """value: None이면 org.json 없음, 'raw:…'면 그 글 그대로, 그 밖에는 JSON."""
        p = os.path.join(self.dir, "org.json")
        if value is None:
            if os.path.exists(p):
                os.remove(p)
            return
        with open(p, "w", encoding="utf-8") as f:
            f.write(value[4:] if isinstance(value, str) and value.startswith("raw:") else json.dumps(value))

    def test_default_and_registry(self):
        m = self.m
        self.assertEqual(m.CITY_SITE, CITY_SITE)
        self.assertEqual(m.TM_ENV_BASE, "")
        self.assertNotIn("city.html", m.CODE_NAMES)   # 예전 도시 파일이 바뀌어도 '새 코드'로 보지 않아요
        other = "https://example.github.io/other/"
        cases = [(None, CITY_SITE), ("raw:{", CITY_SITE), ("raw:[]", CITY_SITE), ({}, CITY_SITE), ({"city": other}, CITY_SITE), ({"city": {}}, CITY_SITE),
                 ({"city": {"registry": other}}, other), ({"city": {"registry": other.rstrip("/")}}, other), ({"city": {"registry": f" {other}/ "}}, other),
                 ({"city": {"registry": "http://127.0.0.1:9471/tm"}}, "http://127.0.0.1:9471/tm/"), ({"city": {"registry": "http://localhost:9471/"}}, "http://localhost:9471/")]
        # members.json까지 적었으면 그 파일이 든 폴더예요(예전 앱 안 도시의 new URL('members.json', registry)와 같아요)
        cases += [({"city": {"registry": other + "members.json"}}, other), ({"city": {"registry": "http://127.0.0.1:9471/tm/members.json"}}, "http://127.0.0.1:9471/tm/"),
                  ({"city": {"registry": "https://example.github.io/members.json"}}, "https://example.github.io/"),
                  ({"city": {"registry": "https://members.json"}}, "https://members.json/"), ({"city": {"registry": other + "my-members.json"}}, other + "my-members.json/")]
        cases += [({"city": {"registry": bad}}, CITY_SITE) for bad in (
            "http://example.github.io/other/", "https://user@example.github.io/other/", "https://example.github.io/other/?a=1", "https://example.github.io/other/#x",
            "https://example.github.io/other/?", "https://example.github.io/other/#", "https://example.github.io/members.json?", "https://example.github.io/members.json#",
            "ftp://example.github.io/", "javascript:alert(1)", "//example.github.io/other/", "https://exa mple.github.io/", "http://[::1]:9471/", "", "   ",
            7, None, True, [other], {"url": other})]
        for org, want in cases:
            self.set_org(org)
            self.assertEqual(m.tm_base(), want, org)
        self.set_org(None)

    def test_env_first(self):
        """시험용 env가 있으면 org.json보다 먼저예요. env도 https나 이 컴퓨터의 http만 받고, 틀리면 없는 것과 같아요."""
        self.set_org({"city": {"registry": "https://example.github.io/other/"}})
        try:
            m = self.load("http://127.0.0.1:9/tm")
            self.assertEqual(m.tm_base(), "http://127.0.0.1:9/tm/")
            m = self.load("http://example.invalid/tm")
            self.assertEqual(m.TM_ENV_BASE, "")
            self.assertEqual(m.tm_base(), "https://example.github.io/other/")
        finally:
            self.set_org(None)

    def test_members_follow_registry(self):
        """registry를 바꾸면 기다리지 않고 새 명단을 읽어요. 새 명단을 못 읽으면 모름(None)이고, 예전 주소의 명단을 쓰지 않아요."""
        m, seen = self.m, []
        lists = {"https://a.example/": {"alice": "a1"}, "https://b.example/": {"bob": "b1"}, "https://c.example/": None}

        def fetch(base=None):
            seen.append(base)
            return lists[base]
        m.TM_MEMBERS.update(at=0.0, failed=0.0, list=None, base="")
        try:
            with mock.patch.object(m, "tm_fetch_members", fetch):
                self.set_org({"city": {"registry": "https://a.example/"}})
                self.assertEqual(m.tm_members(), {"alice": "a1"})
                self.assertEqual(m.tm_members(), {"alice": "a1"})   # 기억한 명단(다시 읽지 않아요)
                self.assertEqual(seen, ["https://a.example/"])
                self.set_org({"city": {"registry": "https://b.example/"}})
                self.assertEqual(m.tm_members(), {"bob": "b1"})
                self.set_org({"city": {"registry": "https://c.example/"}})
                self.assertIsNone(m.tm_members())
                self.assertIsNone(m.tm_members(fresh=True))
                self.assertEqual(seen, ["https://a.example/", "https://b.example/", "https://c.example/"])
        finally:
            self.set_org(None)


class TmRegistryServer(unittest.TestCase):
    """켠 서버가 시험용 env(AGENCITY_TOKEN_METER_BASE) 없이 org.json의 city.registry를 따라 명단을 읽어요(끝-끝).
    가짜 명단은 FakeGitHub의 /tm/members.json이에요. org.json에는 늘 registry를 둬서 진짜 코드하이츠 명단은 읽지 않아요."""

    @classmethod
    def setUpClass(cls):
        cls.gh = FakeGitHub()
        cls.tmp = tempfile.mkdtemp(prefix="agencity-u40-registry-srv-", dir=TMP_BASE)
        cls.dir = copy_repo(os.path.join(cls.tmp, "app"))
        cls.home = os.path.join(cls.tmp, "home")
        cls.conf = os.path.join(cls.tmp, "conf")
        os.makedirs(cls.home)
        os.makedirs(cls.conf)
        cls.set_registry(cls.gh.url + "/tm/")
        with open(os.path.join(cls.conf, "github-token.json"), "w") as f:
            json.dump({"login": ME, "token": "testtoken_1234567890", "scope": "gist"}, f)
        os.chmod(os.path.join(cls.conf, "github-token.json"), 0o600)
        cls.gist = cls.gh.add({"token-meter.json": json.dumps({"schema": 1, "app": "token-meter", "login": ME, "entries": []})})
        with open(os.path.join(cls.dir, "setup.json"), "w") as f:
            json.dump({"done": True, "github": {"login": ME, "via": "device"}, "tokenMeter": {"gist": cls.gist, "login": ME},
                       "update": {"enabled": False}}, f)
        subprocess.run([sys.executable, "-I", "build.py"], cwd=cls.dir, check=True, capture_output=True)
        cls.port = free_port()
        env = dict(os.environ, HOME=cls.home, OFFICE_PORT=str(cls.port), AGENCITY_CONFIG_DIR=cls.conf, AGENCITY_GITHUB_API=cls.gh.url,
                   AGENCITY_GITHUB_BASE=cls.gh.url)
        env.pop("AGENCITY_TOKEN_METER_BASE", None)   # env가 없어야 org.json의 registry를 따라요
        cls.proc = subprocess.Popen([sys.executable, "-I", "office_server.py"], cwd=cls.dir, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.base = f"http://127.0.0.1:{cls.port}"
        for _ in range(100):
            try:
                page = LOCAL.open(cls.base + "/", timeout=2).read().decode("utf-8")
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("서버가 켜지지 않았어요")
        cls.token = re.search(r"const TOKEN = '([A-Za-z0-9_-]{20,})'", page).group(1)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(5)
        cls.gh.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def set_registry(cls, url):
        """예시 org.json에 city.registry만 더해 통째로 바꿔요(반쯤 쓴 파일을 서버가 읽지 않게)."""
        with open(os.path.join(cls.dir, "examples", "org.example.json"), encoding="utf-8") as f:
            o = json.load(f)
        o["city"] = {"registry": url}
        tmp = os.path.join(cls.dir, ".org.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(o, f, ensure_ascii=False)
        os.replace(tmp, os.path.join(cls.dir, "org.json"))

    def status(self):
        req = urllib.request.Request(self.base + "/api/setup/meter/status", data=json.dumps({"fresh": True}).encode("utf-8"), method="POST", headers={
            "Content-Type": "application/json", "Origin": self.base, "X-Office-Token": self.token})
        with LOCAL.open(req, timeout=60) as r:
            return json.loads(r.read())

    def test_member_follows_registry(self):
        """명단에 있으면 True, 명단 주소를 못 읽으면 모름(None, 예전 명단을 쓰지 않아요), 다른 명단에 없으면 False."""
        reads = lambda: len([c for c in self.gh.ours() if c[:2] == ("GET", "/tm/members.json")])   # noqa: E731
        self.gh.members = [{"login": ME, "gist": self.gist}]
        st = self.status()
        self.assertIs(st["member"], True, st)
        self.assertEqual(st["gist"], self.gist)
        n = reads()
        self.assertGreaterEqual(n, 1)
        self.set_registry("http://127.0.0.1:9/")   # 아무도 듣지 않는 포트
        self.assertIsNone(self.status()["member"])
        self.assertEqual(reads(), n)
        self.gh.members = []
        self.set_registry(self.gh.url + "/tm/members.json")   # members.json까지 적어도 그 폴더의 명단이에요
        self.assertIs(self.status()["member"], False)
        self.assertEqual(reads(), n + 1)


class AppCityLinks(unittest.TestCase):
    """앱 안 도시는 없어요(정2 가). 머리의 '도시 ↗'와 설정 → 도시의 '도시 보기 ↗'는 공개 사이트(코드하이츠)를 새 창(맥 앱은 기본 브라우저)으로 열어요."""

    def test_header_link(self):
        src = read("office.src.html")
        self.assertIn(f"const CITY_SITE = '{CITY_SITE}';", src)
        self.assertEqual(re.findall(r"<a [^>]*>도시 ↗</a>", src),
                         [f'<a class="live" href="{CITY_SITE}" target="_blank" rel="noopener" style="text-decoration:none">도시 ↗</a>'])
        self.assertEqual([x.strip() for x in src.splitlines() if "city.html" in x and "예전 city.html" not in x], [])   # 예전 이름으로만 남아요

    @unittest.skipUnless(shutil.which("node"), "node가 없어요(화면 코드는 node로 돌려요)")
    def test_city_view_button(self):
        """건물이 서 있으면 '도시 보기 ↗'가 내 카드 주소(?who=<아이디>#me)를 새 창으로 열어요. 그 브라우저가 나를 '나'로 기억해요."""
        from test_scene import page_js
        code = page_js("esc", "CITY_SITE", "mtHTML") + """
const API = true, MT = { none: false, note: '', err: '', st: null }, mtStage = () => 'built', mtPvHTML = () => '', agoAt = () => '', linkify = s => s || '';
const out = {};
for (const login of ['Min-heee', 'a&b"c']) { MT.st = { login, auto: false }; out[login] = mtHTML(); }
console.log(JSON.stringify(out));
"""
        r = run_node(code)
        self.assertIn(f'<a class="btn" href="{CITY_SITE}?who=Min-heee#me" target="_blank" rel="noopener">도시 보기 ↗</a>', r["Min-heee"])
        self.assertIn(f'href="{CITY_SITE}?who=a%26b%22c#me" target="_blank"', r['a&b"c'])
        self.assertNotIn("city.html", "".join(r.values()))

    def test_start_message(self):
        """start.py가 켠 뒤 알려 주는 도시 주소도 코드하이츠예요."""
        src = read("start.py")
        self.assertIn(f"(도시: {CITY_SITE})", src)
        self.assertNotIn("city.html", src)


def gh_slug(heading):
    """GitHub가 제목에 붙이는 앵커(github-slugger와 같게): 꾸밈을 빼고 소문자로, 글자·숫자·_·-·빈칸만 남기고 빈칸은 -로."""
    h = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    h = re.sub(r"<[^>]+>", "", h).replace("`", "").replace("*", "")
    return re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-")


def md_anchors(text):
    """md 글의 앵커들(제목, 같은 제목은 -1·-2, <a id·name>). 코드 묶음(```) 안의 # 줄은 제목이 아니에요."""
    out, seen, fence = set(), {}, False
    for line in text.splitlines():
        if re.match(r"^\s*(```|~~~)", line):
            fence = not fence
            continue
        m = None if fence else re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if m:
            s = gh_slug(m.group(2))
            n = seen.get(s, 0)
            seen[s] = n + 1
            out.add(s if n == 0 else f"{s}-{n}")
    return out | set(re.findall(r'<a\s+(?:id|name)="([^"]+)"', text))


def md_links(text):
    """md 글의 링크 주소(코드 묶음 밖)."""
    text = re.sub(r"^\s*```.*?^\s*```", "", text, flags=re.S | re.M)
    return re.findall(r"\]\(([^)\s]+)\)", text)


class GuideAnchors(unittest.TestCase):
    """안내서: README·GUIDE의 내부 링크(#앵커)가 실제 제목과 맞아요. '도시에서 나가기'는 앱 사용자용 세 단계와 함께 남아요."""

    def test_internal_anchors(self):
        bad, n = [], 0
        for src in ("README.md", os.path.join("docs", "GUIDE.md")):
            for link in md_links(read(src)):
                if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", link):   # https:, mailto:, claude: 같은 바깥 주소
                    continue
                target, _, frag = link.partition("#")
                path = os.path.normpath(os.path.join(os.path.dirname(src), target)) if target else src
                if not os.path.exists(os.path.join(ROOT, path)):
                    bad.append((src, link, "파일 없음"))
                elif frag:
                    n += 1
                    if path.endswith(".md") and urllib.parse.unquote(frag) not in md_anchors(read(path)):
                        bad.append((src, link, "앵커 없음"))
        self.assertEqual(bad, [])
        self.assertGreater(n, 30)   # 링크를 제대로 찾았는지

    def test_slug_rule(self):
        """앵커 만드는 규칙이 GitHub와 같은지(아는 예)."""
        for h, s in (("도시에서 나가기", "도시에서-나가기"), ("스킬 찾기에 skills.sh 쓰기", "스킬-찾기에-skillssh-쓰기"), ("직원 스킬 (시험 기능)", "직원-스킬-시험-기능"),
                     ("`org.json` 고치기", "orgjson-고치기"), ("A — B", "a--b"), ("Agencity · AI", "agencity--ai")):
            self.assertEqual(gh_slug(h), s)
        self.assertEqual(md_anchors("# a\n```\n# b\n```\n## a\n"), {"a", "a-1"})

    def test_leave_section(self):
        """'### 도시에서 나가기'는 코드하이츠 장 안에 남고(GUIDE·README의 링크가 그리로 와요), 앱 사용자용 세 단계가 차례대로 있어요."""
        guide = read("docs", "GUIDE.md")
        self.assertIn("도시에서-나가기", md_anchors(guide))
        chapter, leave = guide.index("\n## 코드하이츠\n"), guide.index("\n### 도시에서 나가기\n")
        self.assertLess(chapter, leave)
        self.assertLess(leave, guide.index("\n## ", chapter + 1))
        sec = guide[leave:guide.index("\n### ", leave + 1)]
        self.assertEqual(re.findall(r"^(\d)\. \*\*([^*]+)\*\*", sec, re.M), [("1", "자동으로 올리기 끄기"), ("2", "탈퇴 신청"), ("3", "내 gist 지우기")])
        self.assertIn("(https://github.com/Min-heee/codeheights/issues/new?template=leave.yml&title=leave)", sec)
        self.assertGreaterEqual(guide.count("](#도시에서-나가기)"), 2)
        self.assertIn("](docs/GUIDE.md#도시에서-나가기)", read("README.md"))

    def test_guide_matches_app(self):
        """GUIDE 코드하이츠 장이 앱·서버와 같은 말을 해요: 머리의 '도시 ↗', '도시 보기 ↗'와 내 카드 주소, org.json의 city.registry,
        예전 /city.html 넘김, README와 같은 참가 명령. 예전 앱 안 도시를 말하는 문장은 남지 않아요."""
        guide, readme, src, srv = read("docs", "GUIDE.md"), read("README.md"), read("office.src.html"), read("office_server.py")
        i = guide.index("\n## 코드하이츠\n")
        ch = guide[i:guide.index("\n## ", i + 1)]
        self.assertIn("**도시 ↗**", ch)
        self.assertIn(">도시 ↗</a>", src)
        self.assertIn("**도시 보기 ↗**", ch)
        self.assertIn(">도시 보기 ↗</a>", src)
        self.assertIn("`?who=<아이디>#me`", ch)
        self.assertIn("'?who=' + encodeURIComponent(s.login) + '#me'", src)
        self.assertIn('`"city": {"registry": "https://…/"}`', ch)
        self.assertIn('city.get("registry")', srv)
        self.assertIn("`http://127.0.0.1:8765/city.html`", ch)
        self.assertIn(f"[min-heee.github.io/codeheights]({CITY_SITE})", ch)
        self.assertIn("앱 안의 도시 화면은 없어졌어요", ch)
        cmd = re.compile(r"curl -fsSL https://raw\.githubusercontent\.com/Min-heee/codeheights/\S+ \| python3 -I - --country KR")
        self.assertEqual(set(cmd.findall(ch)), set(cmd.findall(readme)))
        self.assertEqual(len(set(cmd.findall(readme))), 1)
        for gone in ("도시 페이지의 **내 건물 세우기 →**", "사무실 위쪽 **도시**로 열어요", "앱 안의 도시는 빌딩 보기로 열려요", "min-heee.github.io/token-meter",
                     "Min-heee/token-meter", "## 에이전시티 도시", "#에이전시티-도시"):
            self.assertNotIn(gone, guide, gone)
            self.assertNotIn(gone, readme, gone)


if __name__ == "__main__":
    unittest.main()
