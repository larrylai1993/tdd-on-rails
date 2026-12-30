#!/usr/bin/env python3
"""gate.py 的測試，全部在暫存 repo 跑：python3 test_gate.py"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gate.py")
PY = sys.executable
CREATE = "gh pr create --title x --attach ./a.png"


class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(os.path.realpath(self.tmp.name), "repo")
        self.bin = os.path.join(self.tmp.name, "bin")
        os.makedirs(self.dir)
        os.makedirs(self.bin)
        self.env = dict(os.environ, TDD_GATE_STORE=os.path.join(self.tmp.name, "store"),
                        PATH=self.bin + ":" + os.environ["PATH"])
        self.env.pop("CLAUDE_PROJECT_DIR", None)
        self.git("init", "-q", "-b", "master")
        self.git("config", "user.email", "t@example.test")
        self.git("config", "user.name", "t")
        self.write("app.rb", "LIMIT = 1\n")
        self.commit("base")
        self.git("switch", "-q", "-c", "fix/x")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *a):
        subprocess.run(["git", *a], cwd=self.dir, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def write(self, name, text):
        p = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        return p

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def gate(self, *a, ok=True, stdin=None):
        r = subprocess.run([PY, GATE, *a], cwd=self.dir, env=self.env, input=stdin,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        if ok is not None:
            self.assertEqual(r.returncode == 0, ok, r.stdout)
        return r.stdout

    def hook(self, name, **payload):
        out = self.gate("hook-" + name, stdin=json.dumps(dict(payload, cwd=payload.get("cwd", self.dir))))
        return json.loads(out) if out.strip() else {}

    def stop(self, **kw):
        return self.hook("stop", **kw)

    def pr(self, command, **kw):
        out = self.hook("pr", tool_input={"command": command}, **kw)
        return out.get("hookSpecificOutput", {}).get("permissionDecisionReason", "")

    def shot(self, name="a.png"):
        p = os.path.join(self.tmp.name, name)
        with open(p, "wb") as f:
            f.write(b"x" * 2000)
        return p

    def complete(self):
        self.write("app.rb", "LIMIT = 255\n")
        self.gate("init", "--cases", "1")
        self.commit("fix")
        self.verify()

    def verify(self, value="255"):
        self.gate("run", "spec", "--", "true")
        self.gate("run", "lint", "--", "true")
        self.gate("mutate", "app.rb", "--old", value, "--new", "9", "--", "grep", "-q", value, "app.rb")
        self.gate("shots", self.shot())
        self.gate("case", "1", "貼 256 字，顯示查無商品")

    def test_沒有改動不擋(self):
        self.assertEqual(self.stop(), {})

    def test_有改動但沒清單會擋(self):
        self.write("new.rb", "x\n")
        self.assertEqual(self.stop()["decision"], "block")

    def test_剛_commit_完就改成一樣大小也看得出來(self):
        for i in range(5):
            self.write("app.rb", "LIMIT = %d\n" % (i % 2 + 2))
            self.commit("c%d" % i)
            self.write("app.rb", "LIMIT = 7\n")
            self.git("update-ref", "refs/heads/master", "HEAD")
            self.assertEqual(self.stop().get("decision"), "block", i)

    def test_全部完成才放行(self):
        self.write("app.rb", "LIMIT = 255\n")
        self.gate("init", "--cases", "1")
        reason = self.stop()["reason"]
        for key in ("spec", "lint", "mutation", "ui", "case:1"):
            self.assertIn("（%s）" % key, reason)
        self.commit("fix")
        self.verify()
        self.assertEqual(self.stop(), {})

    def test_驗完又改_code_全部作廢(self):
        self.complete()
        self.write("app.rb", "LIMIT = 512\n")
        reason = self.stop()["reason"]
        for key in ("spec", "lint", "mutation", "ui", "case:1"):
            self.assertIn("（%s）" % key, reason)
        self.assertIn("又改了", reason)
        self.commit("512")
        self.assertIn("（ui）", self.pr(CREATE))
        self.verify("512")
        self.assertEqual(self.pr(CREATE), "")

    def test_只改測試不用重拍截圖(self):
        self.complete()
        self.write("spec/app_spec.rb", "x\n")
        reason = self.stop()["reason"]
        self.assertIn("（spec）", reason)
        self.assertNotIn("（ui）", reason)

    def test_commit_不會讓紀錄作廢(self):
        self.write("app.rb", "LIMIT = 255\n")
        self.write("lib/new.rb", "new\n")
        self.gate("init", "--cases", "1")
        self.verify()
        self.assertEqual(self.stop(), {})
        self.commit("fix")
        self.assertEqual(self.stop(), {})

    def test_commit_前跑的_lint_不能拿來開_pr(self):
        self.write("app.rb", "LIMIT = 255\n")
        self.gate("init", "--cases", "1")
        self.verify()
        self.commit("fix")
        self.assertIn("（lint）", self.pr(CREATE))
        self.gate("run", "lint", "--", "true")
        self.assertEqual(self.pr(CREATE), "")

    def test_有_pronto_的_repo_不能用別的代替(self):
        self.write("Gemfile.lock", "GEM\n  specs:\n    pronto (0.11.2)\n")
        self.gate("init", "--cases", "1")
        self.assertIn("要跑 Pronto", self.gate("run", "lint", "--", "true", ok=False))
        self.assertIn("沒 commit", self.gate("run", "lint", "--", "pronto", "run", "-c", "x", "--exit-code", ok=False))

    def test_失敗和零條測試不記錄(self):
        self.write("app.rb", "LIMIT = 255\n")
        self.gate("init", "--cases", "1")
        self.gate("run", "spec", "--", "false", ok=False)
        fake = os.path.join(self.bin, "rspec")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\necho '0 examples, 0 failures'\n")
        os.chmod(fake, 0o755)
        self.gate("run", "spec", "--", "rspec", ok=False)
        self.assertIn("（spec）", self.stop()["reason"])

    def test_改壞沒抓到會擋_而且一定還原(self):
        self.complete()
        self.gate("mutate", "app.rb", "--old", "LIMIT", "--new", "MAX", "--", "true", ok=False)
        with open(os.path.join(self.dir, "app.rb")) as f:
            self.assertEqual(f.read(), "LIMIT = 255\n")
        self.assertIn("沒抓到", self.stop()["reason"])

    def test_截圖比_code_舊不收(self):
        old = self.shot("old.png")
        os.utime(old, (time.time() - 100,) * 2)
        self.write("app.rb", "LIMIT = 255\n")
        self.gate("init", "--cases", "1")
        self.assertIn("重拍", self.gate("shots", old, ok=False))

    def test_wait_只放行一次而且會顯示缺項(self):
        self.write("app.rb", "LIMIT = 255\n")
        self.gate("init", "--cases", "1")
        self.gate("wait", "等確認規格")
        msg = self.stop()["systemMessage"]
        self.assertIn("等確認規格", msg)
        self.assertIn("（ui）", msg)
        self.assertEqual(self.stop()["decision"], "block")

    def test_跳過會顯示一次_改_code_後失效(self):
        self.complete()
        self.write("app.rb", "LIMIT = 256\n")
        self.commit("x")
        self.gate("skip", "ui", "沒有畫面可以驗")
        for a in (("run", "spec", "--", "true"), ("run", "lint", "--", "true"), ("case", "1", "用 curl 打過 API 確認"),
                  ("mutate", "app.rb", "--old", "256", "--new", "9", "--", "grep", "-q", "256", "app.rb")):
            self.gate(*a)
        self.assertIn("沒有畫面可以驗", self.stop()["systemMessage"])
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.pr("gh pr create --title x"), "")
        self.write("app.rb", "LIMIT = 300\n")
        self.assertIn("（ui）", self.stop()["reason"])

    def test_背景工作在跑時放行但顯示缺項(self):
        self.write("app.rb", "LIMIT = 255\n")
        self.gate("init", "--cases", "1")
        self.assertIn("（spec）", self.stop(background_tasks=[{"id": "1", "status": "running"}])["systemMessage"])

    def test_pr_擋法(self):
        self.write("app.rb", "LIMIT = 255\n")
        self.assertEqual(self.pr(CREATE), "")  # 沒清單的 branch 不管
        self.gate("init", "--cases", "1")
        for c in (CREATE, "git push && " + CREATE, "FOO=1 gh -R a/b pr create", "x=$(gh pr create)", "gh pr new",
                  "cat <<'E' > b.md\nhi\nE\ngh pr create"):
            self.assertIn("清單沒過", self.pr(c), c)
        for c in ("gh pr view 1", "echo 'gh pr create'", "cat > a.md <<'E'\ngh pr create\nE\nls", "git commit -m \"gh pr create\""):
            self.assertEqual(self.pr(c), "", c)
        self.assertIn("清單沒過", self.pr("cd %s && %s" % (self.dir, CREATE), cwd="/"))
        self.commit("fix")
        self.verify()
        self.assertIn("--attach", self.pr("gh pr create"))
        self.assertEqual(self.pr(CREATE), "")

    def test_開完_pr_要檢查描述(self):
        self.complete()
        self.assertEqual(self.pr(CREATE), "")
        self.assertIn("（pr）", self.stop()["reason"])
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.dir).decode().strip()

        def fake(body, oid=head):
            p = os.path.join(self.bin, "gh")
            with open(p, "w") as f:
                f.write("#!/bin/sh\ncat <<'E'\n%s\nE\n" % json.dumps(
                    {"body": body, "headRefName": "fix/x", "headRefOid": oid, "url": "https://x/1"}))
            os.chmod(p, 0o755)
        fake("沒圖")
        self.assertIn("沒有截圖", self.gate("pr", "1", ok=False))
        fake("![a](https://github.com/user-attachments/assets/1)", "abc")
        self.assertIn("push", self.gate("pr", "1", ok=False))
        fake("![a](https://github.com/user-attachments/assets/1)")
        self.gate("pr", "1")
        self.assertEqual(self.stop(), {})
        self.write("app.rb", "LIMIT = 512\n")
        self.assertIn("（pr）", self.stop()["reason"])

    def test_不在_git_repo_不擋_壞掉會講(self):
        self.assertEqual(self.stop(cwd="/"), {})
        self.assertIn("出錯", json.loads(self.gate("hook-stop", stdin="壞掉"))["systemMessage"])


if __name__ == "__main__":
    unittest.main()
