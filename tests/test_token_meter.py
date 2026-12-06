"""bin/token_meter.py 시험: collect.mjs의 PR #3·#2에서 옮긴 고침과 gist 설명·참가 저장소, collect.mjs와 바이트까지 같은지.

python3 -m unittest tests/test_token_meter.py -v      (저장소 맨 위에서)

- 옮긴 고침: Claude 단가는 날짜(-YYYYMMDD)를 뗀 이름으로도 찾기, Gemini 단가는 가장 긴 접두어, Codex 응답 수,
  모델 이름이 __proto__·constructor·toString이어도 따로 세기.
- 가짜 로그만 써요. HOME과 로그 폴더는 임시 폴더(TMPDIR)라 이 컴퓨터의 기록은 읽지 않고, 아무것도 올리지 않아요. 포트도 열지 않아요.
- CollectParity는 collect.mjs가 있을 때만 돌아요: COLLECT_MJS=<collect.mjs 경로>, 없으면 저장소 맨 위의 collect.mjs.
  bin/token_meter.py 맨 위의 '다시 맞춰 보는 법' 그대로예요. gh는 가짜(TOKEN_METER_GH)라 GitHub에 닿지 않고,
  명단 주소는 file:///라 네트워크를 쓰지 않아요. node가 없으면 건너뛰어요. 파이썬 표준 라이브러리만 써요.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
TM = os.path.join(ROOT, "bin", "token_meter.py")
ME = "tester"
NODE = shutil.which("node")


def collect_mjs():
    p = os.environ.get("COLLECT_MJS") or os.path.join(ROOT, "collect.mjs")
    return p if os.path.isfile(p) else None


# ── 가짜 로그 ───────────────────────────────────────────────────────────
def _jl(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def claude_log(home, models, day="2026-11-01", usage=None, name="s.jsonl"):
    """모델 이름마다 응답 하나(입력 100만, 다른 칸은 usage로)."""
    rows = []
    for i, model in enumerate(models):
        u = dict(usage or {"input_tokens": 1_000_000, "output_tokens": 0})
        rows.append({"type": "assistant", "sessionId": "s1", "timestamp": f"{day}T0{i % 10}:00:00.000Z",
                     "message": {"id": f"{name}-m{i}", "model": model, "usage": u}})
    _jl(os.path.join(home, ".claude", "projects", "p1", name), rows)


def codex_log(home, model="gpt-5", name="rollout-2026-10-01T00-00-00-c1.jsonl", sid="c1"):
    """응답(agent_message) 둘(10월 1일·11월 2일)과 토큰 두 번(누적 입력 10만 → 30만, 출력 1만 → 3만)."""
    def ev(ts, payload):
        return {"type": "event_msg", "timestamp": ts, "payload": payload}

    def usage(i, o):
        u = {"input_tokens": i, "cached_input_tokens": i // 4, "output_tokens": o, "total_tokens": i + o}
        return {"type": "token_count", "info": {"total_token_usage": u, "last_token_usage": u}}
    _jl(os.path.join(home, ".codex", "sessions", "2026", "10", "01", name), [
        {"type": "session_meta", "timestamp": "2026-10-01T00:00:00.000Z", "payload": {"id": sid}},
        {"type": "turn_context", "timestamp": "2026-10-01T00:00:00.000Z", "payload": {"model": model}},
        ev("2026-10-01T00:00:01.000Z", {"type": "agent_message", "message": "x"}),
        ev("2026-10-01T00:00:02.000Z", usage(100_000, 10_000)),
        ev("2026-11-02T00:00:01.000Z", {"type": "agent_message", "message": "x"}),
        ev("2026-11-02T00:00:02.000Z", usage(300_000, 30_000)),
    ])


def gemini_log(home, models, inp=1_000_000, name="session-1.json"):
    """구형 .json 세션 하나에 모델 이름마다 응답 하나(입력 inp, 캐시·출력 없음)."""
    p = os.path.join(home, ".gemini", "tmp", "h0", "chats", name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"sessionId": name, "projectHash": "h0", "messages": [
            {"id": f"g{i}", "type": "gemini", "timestamp": f"2026-11-03T0{i % 10}:00:00.000Z", "model": m,
             "tokens": {"input": inp, "cached": 0, "output": 0, "thoughts": 0}} for i, m in enumerate(models)]}, f)


def run_tm(home, tz="Asia/Seoul", tm=TM):
    """token_meter.py --json(기본 폴더 = 가짜 HOME 아래) → 공개 문서."""
    env = {"HOME": home, "PATH": "/usr/bin:/bin", "TZ": tz, "LANG": "en_US.UTF-8"}
    r = subprocess.run([sys.executable, "-I", tm, "--json", "--login", ME], env=env, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class TempHome(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agencity-token-meter-")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def entries(self, tz="Asia/Seoul"):
        doc = run_tm(self.home, tz)
        return {e["tool"]: e for e in doc["entries"]}


# ── 옮긴 고침 ───────────────────────────────────────────────────────────
class PriceFixes(TempHome):
    def test_claude_dated_names_use_table_price(self):
        """PR #3 ①: 로그의 날짜 붙은 이름(claude-haiku-4-5-20251001)도 단가표 값으로 환산하고 estimated가 아니에요.
        모델별 이름은 로그에 적힌 그대로예요."""
        claude_log(self.home, ["claude-haiku-4-5-20251001", "claude-sonnet-4-5-20250929", "claude-opus-4-5-20251101"])
        cl = self.entries()["claude"]
        self.assertEqual({k: v["cost"] for k, v in cl["byModel"].items()},
                         {"claude-haiku-4-5-20251001": 1, "claude-sonnet-4-5-20250929": 3, "claude-opus-4-5-20251101": 5})
        self.assertEqual(cl["totals"]["cost"], 9)
        self.assertIs(cl["estimated"], False)

    def test_claude_dated_intro_and_fast(self):
        """날짜를 뗀 이름의 단가에 딸린 것(sonnet-5의 할인 기간, opus의 fast)도 그대로 따라와요."""
        claude_log(self.home, ["claude-sonnet-5-20260801"], day="2026-08-15", name="a.jsonl")   # 8월 31일까지 할인 단가 2
        claude_log(self.home, ["claude-opus-4-8-20261001"], usage={"input_tokens": 1_000_000, "output_tokens": 0, "speed": "fast"}, name="b.jsonl")
        cl = self.entries()["claude"]
        self.assertEqual({k: v["cost"] for k, v in cl["byModel"].items()}, {"claude-sonnet-5-20260801": 2, "claude-opus-4-8-20261001": 10})
        self.assertIs(cl["estimated"], False)

    def test_claude_only_one_ascii_date_tail(self):
        """떼는 것은 끝의 '-' + ASCII 숫자 여덟 자리 하나뿐이에요(JS /-\\d{8}$/). 아니면 기본 단가(5)로, estimated예요."""
        claude_log(self.home, ["claude-foo-20250101", "claude-haiku-4-5-2025100", "claude-haiku-4-5-20251001-20251001", "claude-haiku-4-5-２０２５１００１"])
        cl = self.entries()["claude"]
        self.assertEqual({k: v["cost"] for k, v in cl["byModel"].items()},
                         {"claude-foo-20250101": 5, "claude-haiku-4-5-2025100": 5, "claude-haiku-4-5-20251001-20251001": 5, "(other)": 5})   # 전각 숫자 이름은 공개할 때 (other)
        self.assertIs(cl["estimated"], True)

    def test_gemini_longest_prefix(self):
        """PR #3 ②: 접두어 단가는 맞는 것 가운데 가장 긴 것이에요(flash-lite가 flash 단가로 잡히지 않게).
        표에 똑같은 이름이 없으면 접두어로 찾았어도 estimated예요(collect.mjs 그대로)."""
        gemini_log(self.home, ["gemini-2.5-flash-lite-preview-06-17", "gemini-2.5-flash-preview-05-20", "gemini-3.1-flash-lite-preview", "gemini-2.5-flash-lite"])
        gm = self.entries()["gemini"]
        self.assertEqual({k: v["cost"] for k, v in gm["byModel"].items()},
                         {"gemini-2.5-flash-lite-preview-06-17": 0.1, "gemini-2.5-flash-preview-05-20": 0.3,
                          "gemini-3.1-flash-lite-preview": 0.25, "gemini-2.5-flash-lite": 0.1})
        self.assertIs(gm["estimated"], True)

    def test_codex_messages_whole_period(self):
        """PR #3 ③: collect.mjs는 --since·--until 기간 안의 응답만 세요. token_meter.py에는 기간이 없어서(늘 전체)
        날짜가 다른 응답도 모두 세요 — collect.mjs를 기간 없이 돌린 것과 같아요."""
        codex_log(self.home)
        cx = self.entries()["codex"]
        self.assertEqual(cx["messages"], 2)
        self.assertEqual(cx["totals"]["messages"], 2)
        self.assertEqual(cx["totals"]["total"], 330_000)
        self.assertEqual(sorted(cx["byDay"]), ["2026-10-01", "2026-11-02"])

    def test_prototype_names_are_plain_names(self):
        """PR #2: 모델 이름이 __proto__·constructor·toString이어도 모델별로 따로 세고 기본 단가로 환산해요(estimated).
        공개할 때 __proto__만 (other)로 가요. 예전에는 모델별에서 빠지고 환산액 합이 0이 됐어요."""
        claude_log(self.home, ["claude-opus-4-8", "__proto__", "constructor", "toString", "hasOwnProperty"])
        codex_log(self.home, model="constructor")
        gemini_log(self.home, ["__proto__", "valueOf"], inp=200_000)
        e = self.entries()
        self.assertEqual({k: v["cost"] for k, v in e["claude"]["byModel"].items()},
                         {"claude-opus-4-8": 5, "(other)": 5, "constructor": 5, "toString": 5, "hasOwnProperty": 5})
        self.assertEqual(e["claude"]["totals"]["cost"], 25)
        self.assertEqual(e["claude"]["totals"]["messages"], 5)
        self.assertEqual(list(e["codex"]["byModel"]), ["constructor"])
        self.assertEqual(e["codex"]["totals"]["cost"], e["codex"]["byModel"]["constructor"]["cost"])
        self.assertGreater(e["codex"]["totals"]["cost"], 0)
        self.assertEqual({k: v["cost"] for k, v in e["gemini"]["byModel"].items()}, {"(other)": 0.25, "valueOf": 0.25})
        self.assertEqual(e["gemini"]["totals"]["cost"], 0.5)
        self.assertEqual([t for t in ("claude", "codex", "gemini") if e[t]["estimated"] is not True], [])


# ── gist 설명·참가 저장소 ───────────────────────────────────────────────
class GistWords(unittest.TestCase):
    def mod(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("token_meter_under_test", TM)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def test_description_and_repo(self):
        """gist 설명은 참가자마다 공개 gist 페이지에 보여요. 옛 이름도, 실제보다 좁은 'numbers only'도 쓰지 않아요.
        gist는 파일 이름(token-meter.json)으로 찾아서 그 이름은 그대로예요."""
        m = self.mod()
        self.assertEqual(m.GIST_DESCRIPTION, "Code Heights — AI coding agent token usage")
        self.assertEqual(m.GIST_FILE, "token-meter.json")
        self.assertEqual(m.REPO, "Min-heee/codeheights")
        self.assertEqual(m.JOIN_URL("abc123"), "https://github.com/Min-heee/codeheights/issues/new?template=join.yml&title=join&gist=abc123")
        self.assertEqual(m.LEAVE_URL(), "https://github.com/Min-heee/codeheights/issues/new?template=leave.yml&title=leave")

    def test_no_old_description_left(self):
        """gist를 만들거나 고치는 곳은 모두 도우미의 GIST_DESCRIPTION을 써요. 옛 설명 글이 어디에도 남지 않아요."""
        names = [os.path.join(ROOT, "office_server.py"), os.path.join(ROOT, "office.src.html"), os.path.join(ROOT, "README.md")] \
            + glob.glob(os.path.join(ROOT, "bin", "*.py")) + glob.glob(os.path.join(ROOT, "docs", "*.md")) + glob.glob(os.path.join(ROOT, "*.html"))
        for p in sorted(set(names)):
            if not os.path.isfile(p):
                continue
            with open(p, encoding="utf-8") as f:
                text = f.read()
            for old in ("numbers only", "token-meter — AI coding"):
                self.assertNotIn(old, text, os.path.relpath(p, ROOT))
        with open(os.path.join(ROOT, "office_server.py"), encoding="utf-8") as f:
            server = f.read()
        calls = re.findall(r'gist_call\("(PATCH|POST)", [^\n]*?"description": ([\w.]+)', server)
        self.assertEqual(sorted(calls), [("PATCH", "mod.GIST_DESCRIPTION"), ("POST", "mod.GIST_DESCRIPTION")])


# ── collect.mjs와 바이트까지 ────────────────────────────────────────────
FAKE_GH = '''#!{py} -I
"""가짜 gh: api user → 아이디, gist 목록 → [], POST gists → 본문을 FAKE_GH_OUT에 남기고 id를 답해요. 다른 것은 실패."""
import json, os, sys
a = sys.argv[1:]
if a[:1] == ["api"] and "user" in a:
    print({me!r})
elif a[:1] == ["api"] and any(x.startswith("gists?") for x in a):
    print("[]")
elif a[:1] == ["api"] and "POST" in a and "gists" in a:
    with open(os.environ["FAKE_GH_OUT"], "w", encoding="utf-8") as f:
        f.write(sys.stdin.read())
    print(json.dumps({{"id": "abc123", "html_url": "https://gist.github.com/{me}/abc123"}}))
else:
    sys.exit(1)
'''
GEN_RE = re.compile(r'("generatedAt": ")[^"]*(")')


def collect_publish(collect, home, tz, workdir):
    """env -i HOME TZ TOKEN_METER_GH=<가짜> node collect.mjs --publish --json --base file:///없음/ → (gist 본문 dict, 올린 글)."""
    gh, out = os.path.join(workdir, "gh"), os.path.join(workdir, "gist-body.json")
    with open(gh, "w", encoding="utf-8") as f:
        f.write(FAKE_GH.format(py=sys.executable, me=ME))
    os.chmod(gh, 0o755)
    if os.path.exists(out):
        os.remove(out)
    shutil.rmtree(os.path.join(home, ".token-meter"), ignore_errors=True)   # 지난번에 기억한 gist(가짜 HOME 안)를 잊고 늘 새로 만들게
    env = {"HOME": home, "TZ": tz, "PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8", "TOKEN_METER_GH": gh, "FAKE_GH_OUT": out}
    r = subprocess.run([NODE, collect, "--publish", "--json", "--base", "file:///nonexistent/"], env=env,
                       capture_output=True, text=True, timeout=120)
    res = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else None
    if r.returncode != 0 or not (isinstance(res, dict) and res.get("ok")):
        raise AssertionError(f"collect.mjs: {r.stdout}{r.stderr}")
    with open(out, encoding="utf-8") as f:
        body = json.load(f)
    return body, body["files"]["token-meter.json"]["content"]


def tm_text(home, tz, updated_at, tm=TM):
    """같은 HOME·TZ로 serialize(build_doc(아이디, now=그 updatedAt))."""
    code = ("import importlib.util, json, sys\nfrom datetime import datetime\n"
            "s = importlib.util.spec_from_file_location('tm', sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)\n"
            "sys.stdout.write(m.serialize(m.build_doc(sys.argv[2], now=datetime.fromisoformat(sys.argv[3].replace('Z', '+00:00')))))")
    env = {"HOME": home, "PATH": "/usr/bin:/bin", "TZ": tz, "LANG": "en_US.UTF-8"}
    r = subprocess.run([sys.executable, "-I", "-c", code, tm, ME, updated_at], env=env, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return r.stdout


def parity_logs(home, odd_names=False):
    """세 고침이 걸리는 기록(날짜 붙은 Claude 이름, gemini-2.5-flash-lite-*, 날짜가 다른 Codex 응답)과 보통 기록.
    odd_names: __proto__·constructor·toString 같은 모델 이름도(PR #2가 있는 collect.mjs라야 올라가요)."""
    claude_log(home, ["claude-haiku-4-5-20251001", "claude-sonnet-4-5-20250929", "claude-opus-4-5-20251101", "claude-opus-4-8",
                      "claude-foo-20250101", "claude-haiku-4-5-20251001-20251001"], day="2026-10-31")
    claude_log(home, ["claude-sonnet-5-20260801"], day="2026-08-31", usage={"input_tokens": 1234, "output_tokens": 567,
               "cache_creation": {"ephemeral_5m_input_tokens": 1000, "ephemeral_1h_input_tokens": 2000}, "cache_read_input_tokens": 30000}, name="b.jsonl")
    claude_log(home, ["claude-opus-4-8-20261001"], day="2026-11-01", usage={"input_tokens": 777, "output_tokens": 88, "speed": "fast"}, name="c.jsonl")
    codex_log(home)
    gemini_log(home, ["gemini-2.5-flash-lite-preview-06-17", "gemini-2.5-flash-preview-05-20", "gemini-3.1-flash-lite-preview",
                      "gemini-2.5-pro-exp-03-25", "gemini-9-unknown"], inp=250_000)
    if odd_names:
        claude_log(home, ["__proto__", "constructor", "toString", "constructor-20251001"], day="2026-11-02", name="odd.jsonl")
        codex_log(home, model="constructor", name="rollout-2026-10-02T00-00-00-c2.jsonl", sid="c2")
        gemini_log(home, ["__proto__", "hasOwnProperty"], inp=200_000, name="session-odd.json")


@unittest.skipUnless(NODE and collect_mjs(), "collect.mjs나 node가 없어요(COLLECT_MJS=<collect.mjs 경로>로 돌려요)")
class CollectParity(TempHome):
    """bin/token_meter.py 맨 위 약속: 기준은 늘 collect.mjs, 올릴 글은 바이트까지 같아요(기록마다의 generatedAt만 맞춰요)."""

    def same_bytes(self, odd_names):
        parity_logs(self.home, odd_names)
        for tz in ("Asia/Seoul", "America/Los_Angeles", "UTC"):
            with self.subTest(tz=tz):
                body, js = collect_publish(collect_mjs(), self.home, tz, self.tmp)
                at = json.loads(js)["updatedAt"]
                py = tm_text(self.home, tz, at)
                self.assertEqual(GEN_RE.sub(lambda m: m.group(1) + at + m.group(2), js).encode("utf-8"), py.encode("utf-8"))
                self.assertEqual(body["public"], True)

    def test_same_bytes(self):
        self.same_bytes(False)

    def test_same_bytes_odd_model_names(self):
        with open(collect_mjs(), encoding="utf-8") as f:
            if "Object.create(null)" not in f.read():
                self.skipTest("이 collect.mjs에는 PR #2(원형 없는 byModel)가 없어요")
        self.same_bytes(True)


if __name__ == "__main__":
    unittest.main()
