#!/usr/bin/env python3
"""tdd-dev-process 的完成清單。用法：gate.py help"""
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

STORE = os.environ.get("TDD_GATE_STORE") or os.path.expanduser("~/.claude/tdd-checklists")
ME = os.path.abspath(__file__)
TEST_PATH = re.compile(r"(^|/)(spec|specs|features|test|tests|__test__|__tests__)/|[._](test|spec)\.\w+$|\.md$")
LABELS = {
    "spec": "相關 spec 全過",
    "lint": "Pronto／lint 通過",
    "mutation": "故意改壞都有測試變紅",
    "ui": "畫面驗證截圖",
    "pr": "PR 描述有截圖、內容是最新的",
}
HELP = """gate.py init --cases N              建立清單（N 是案例表列數；已存在時只更新列數）
gate.py run spec -- <測試指令>        跑測試並記錄
gate.py run lint -- <lint 指令>       跑 Pronto 並記錄
gate.py mutate FILE --old X --new Y -- <測試指令>
                                     改壞一處、跑測試、還原。X 在檔案裡要剛好出現一次
gate.py shots a.png b.png            記錄改動後的截圖（要比 code 新，所以先拍 Before 再拍 After）
gate.py case N "證據"                 第 N 列驗過，寫做了什麼、看到什麼
gate.py pr NUMBER                    檢查 PR 內容並記錄
gate.py skip ITEM "原因"              跳過一項（spec lint mutation ui pr case:N），會顯示給使用者
gate.py wait "在等什麼"               這次回覆要停下來等使用者，只對下一次停下有效
gate.py status                       看清單
"""


def sh(args, cwd, env=None, check=False):
    p = subprocess.run(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and p.returncode:
        raise RuntimeError("%s: %s" % (" ".join(args[:3]), p.stderr.decode("utf-8", "replace")[-300:]))
    return p.returncode, p.stdout


def git(root, *args, **kw):
    code, out = sh(["git", *args], root, **kw)
    return out.decode("utf-8", "replace").strip() if code == 0 else ""


class Repo:
    def __init__(self, cwd):
        self.root = git(cwd, "rev-parse", "--show-toplevel") if os.path.isdir(cwd) else ""
        if not self.root:
            raise LookupError("不在 git repo 裡：%s" % cwd)
        common = git(self.root, "rev-parse", "--git-common-dir")
        main = os.path.realpath(os.path.join(self.root, common))
        self.branch = git(self.root, "branch", "--show-current") or "detached"
        slug = re.sub(r"[^A-Za-z0-9]+", "-", os.path.dirname(main)).strip("-")
        name = re.sub(r"[^\w.-]+", "-", self.branch) + "-" + hashlib.sha1(self.branch.encode()).hexdigest()[:6]
        self.path = os.path.join(STORE, slug, name + ".json")
        self.default = git(self.root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
        if not self.default:
            for ref in ("origin/master", "origin/main", "master", "main"):
                if git(self.root, "rev-parse", "--verify", "-q", ref):
                    self.default = ref
                    break
        self._files = None

    def base(self):
        return git(self.root, "merge-base", "HEAD", self.default) if self.default else git(self.root, "rev-parse", "HEAD")

    def diffs(self):
        """每個改動檔案的內容 hash。commit 前後、未追蹤的新檔都算出同樣的值。"""
        if self._files is not None:
            return self._files
        index = os.path.join(self.root, git(self.root, "rev-parse", "--git-path", "index"))
        fd, tmp = tempfile.mkstemp(prefix="tdd-gate-index-")
        os.close(fd)
        try:
            if os.path.exists(index):
                shutil.copy2(index, tmp)  # 保留 mtime，git 靠它判斷檔案有沒有改過
            else:
                os.unlink(tmp)
            env = dict(os.environ, GIT_INDEX_FILE=tmp)
            sh(["git", "add", "-N", "--", "."], self.root, env=env, check=True)
            _, out = sh(
                ["git", "-c", "core.quotepath=false", "diff", "-U0", "--no-color", "--no-ext-diff",
                 "--no-textconv", "--no-renames", "--binary", self.base()],
                self.root, env=env, check=True)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        files = {}
        for chunk in re.split(rb"(?m)^diff --git ", out)[1:]:
            head, _, rest = chunk.partition(b"\n")
            name = head.decode("utf-8", "replace").rsplit(" b/", 1)[-1].strip('"')
            lines = [l for l in rest.split(b"\n") if not l.startswith((b"index ", b"@@ "))]
            files[name] = hashlib.sha1(b"\n".join(lines).rstrip()).hexdigest()
        self._files = files
        return files

    def fp(self, kind):
        files = self.diffs()
        keys = [f for f in sorted(files) if kind == "all" or not TEST_PATH.search(f)]
        return hashlib.sha1("\n".join(f + files[f] for f in keys).encode()).hexdigest()[:12]

    def dirty(self):
        return bool(git(self.root, "status", "--porcelain"))


def load(repo):
    try:
        with open(repo.path) as f:
            return json.load(f)
    except FileNotFoundError:
        return None


@contextlib.contextmanager
def editing(repo, create=False):
    os.makedirs(os.path.dirname(repo.path), exist_ok=True)
    with open(repo.path + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load(repo)
        if data is None:
            if not create:
                sys.exit("這個 branch 還沒有清單，先跑 gate.py init --cases N")
            data = {"branch": repo.branch, "inited": False, "cases": 0, "items": {}, "mutations": {}, "skips": {}}
        yield data
        tmp = repo.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, repo.path)


def evaluate(repo, data, for_pr=False):
    """回傳 [(key, 名稱, 狀態 ok/skip/todo, 說明)]"""
    allfp, codefp = repo.fp("all"), repo.fp("code")
    rows = []

    def add(key, label, ok, note):
        skip = data["skips"].get(key)
        if ok:
            rows.append((key, label, "ok", note))
        elif skip and skip["fp"] == codefp:
            rows.append((key, label, "skip", skip["reason"]))
        else:
            rows.append((key, label, "todo", note))

    for key, fp in (("spec", allfp), ("lint", allfp), ("ui", codefp)):
        it = data["items"].get(key)
        ok = bool(it) and it["fp"] == fp
        note = it["note"] if ok else ("做過，但之後 code 又改了，要重做" if it else "還沒做")
        if key == "lint" and ok and for_pr and not it.get("committed"):
            ok, note = False, "上次跑的時候還有沒 commit 的改動，commit 後要重跑"
        add(key, LABELS[key], ok, note)
    muts = [m for m in data["mutations"].values() if m["fp"] == allfp]
    missed = [m["name"] for m in muts if not m["caught"]]
    note = "%d 處都抓到" % len(muts) if muts else ("做過，但之後 code 又改了，要重做" if data["mutations"] else "還沒做")
    if missed:
        note = "沒抓到：" + "；".join(missed)
    add("mutation", LABELS["mutation"], bool(muts) and not missed, note)
    for n in range(1, data["cases"] + 1):
        it = data["items"].get("case:%d" % n)
        ok = bool(it) and it["fp"] == codefp
        add("case:%d" % n, "案例 %d" % n, ok, it["note"] if ok else ("做過，但之後 code 又改了，要重驗" if it else "還沒驗"))
    if data.get("pr_expected") and not for_pr:
        it = data["items"].get("pr")
        ok = bool(it) and it["fp"] == codefp
        add("pr", LABELS["pr"], ok, it["note"] if ok else "PR 開了之後還沒檢查，或 code 又改了：gate.py pr NUMBER")
    return rows


def listing(rows, states):
    return "\n".join("- %s（%s）：%s" % (label, key, note) for key, label, st, note in rows if st in states)


def record(repo, key, fp, note, **extra):
    with editing(repo) as d:
        d["items"][key] = dict(extra, fp=fp, note=note, at=time.strftime("%F %T"))
        d["skips"].pop(key, None)


def execute(repo, cmd):
    log = tempfile.NamedTemporaryFile(prefix="tdd-gate-", suffix=".log", delete=False)
    code = subprocess.run(cmd, cwd=repo.root, stdout=log, stderr=subprocess.STDOUT).returncode
    log.close()
    with open(log.name, errors="replace") as f:
        return code, f.read(), log.name


def need_list(repo):
    if not (load(repo) or {}).get("inited"):
        sys.exit("這個 branch 還沒有清單，先跑 gate.py init --cases N")


def split_cmd(args):
    if "--" not in args or args[-1] == "--":
        sys.exit("要用 -- 接要跑的指令\n\n" + HELP)
    i = args.index("--")
    return args[:i], args[i + 1:]


def cmd_init(repo, args):
    if len(args) != 2 or args[0] != "--cases" or not args[1].isdigit() or int(args[1]) < 1:
        sys.exit(HELP)
    if repo.branch in ("detached", (repo.default or "").split("/")[-1]):
        sys.exit("現在在 %s，先切到這張卡的 branch 再建清單" % repo.branch)
    with editing(repo, create=True) as d:
        d.update(inited=True, cases=int(args[1]))
    print("清單：" + repo.path)
    cmd_status(repo, [])


def cmd_run(repo, args):
    need_list(repo)
    head, cmd = split_cmd(args)
    if head not in (["spec"], ["lint"]):
        sys.exit(HELP)
    key, line = head[0], " ".join(cmd)
    dirty = repo.dirty()
    lock = os.path.join(repo.root, "Gemfile.lock")
    if key == "lint" and os.path.exists(lock) and re.search(r"^    pronto \(", open(lock).read(), re.M):
        if "pronto" not in line:
            sys.exit("這個 repo 有 Pronto，lint 要跑 Pronto，跟 CI 一樣")
        if dirty and not re.search(r"\s(-w|--workdir)\b", line):
            sys.exit("還有沒 commit 的改動，-c 只檢查 commit 過的內容。先 commit，或改用：bundle exec pronto run --workdir --exit-code")
        if "--exit-code" not in line:
            sys.exit("要加 --exit-code，不然有問題也會回 0")
    fp = repo.fp("all")
    code, out, log = execute(repo, cmd)
    print(out[-2500:] + "\nlog：" + log)
    if code:
        sys.exit("沒過（exit %d），不記錄" % code)
    note = line
    if key == "spec":
        m = re.findall(r"(\d+) examples?, (\d+) failures?[^\n]*", out)
        if "rspec" in line:
            if not m or int(m[-1][0]) == 0:
                sys.exit("沒有跑到任何 example，不記錄")
            note = "%s 條，0 失敗" % m[-1][0]
    if Repo(repo.root).fp("all") != fp:
        sys.exit("跑的過程中 code 被改了，不記錄，重跑一次")
    record(repo, key, fp, note, committed=not dirty)
    print("已記錄：%s（%s）" % (LABELS[key], note))


def cmd_mutate(repo, args):
    need_list(repo)
    head, cmd = split_cmd(args)
    if len(head) != 5 or head[1] != "--old" or head[3] != "--new":
        sys.exit(HELP)
    path, old, new = os.path.join(repo.root, head[0]), head[2], head[4]
    fp = repo.fp("all")
    with open(path, encoding="utf-8", newline="") as f:
        src = f.read()
    if src.count(old) != 1 or old == new:
        sys.exit("--old 在檔案裡要剛好出現一次（現在 %d 次），而且要跟 --new 不同" % src.count(old))
    name = "%s: %s 改成 %s" % (head[0], old.strip()[:80], new.strip()[:80] or "（刪掉）")
    backup = tempfile.mktemp(prefix="tdd-gate-backup-")
    shutil.copy2(path, backup)
    try:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(src.replace(old, new))
        code, out, log = execute(repo, cmd)
    finally:
        shutil.copy2(backup, path)
        os.unlink(backup)
    m = re.findall(r"(\d+) examples?, (\d+) failures?([^\n]*)", out)
    if "rspec" in " ".join(cmd) and (not m or int(m[-1][0]) == 0 or "error" in m[-1][2]):
        sys.exit("測試沒跑起來（語法或載入錯誤），不算，換個改法\n" + out[-1500:] + "\nlog：" + log)
    caught = code != 0
    with editing(repo) as d:
        d["mutations"] = {k: v for k, v in d["mutations"].items() if v["fp"] == fp}
        d["mutations"][hashlib.sha1((name + old + new).encode()).hexdigest()[:10]] = {"name": name, "fp": fp, "caught": caught}
        d["skips"].pop("mutation", None)
    print("%s：%s（%s）\n已還原。log：%s" % ("抓到" if caught else "沒抓到，要補測試", name, " ".join(m[-1][:1]) + " 條" if m else "exit %d" % code, log))
    if not caught:
        sys.exit(1)


def cmd_shots(repo, args):
    need_list(repo)
    if not args:
        sys.exit(HELP)
    changed = [os.path.join(repo.root, f) for f in repo.diffs() if not TEST_PATH.search(f)]
    newest = max([os.path.getmtime(f) for f in changed if os.path.exists(f)] or [0])
    for a in args:
        p = os.path.abspath(a)
        if not os.path.isfile(p) or os.path.getsize(p) < 1000:
            sys.exit("截圖不存在或是空的：" + p)
        if os.path.getmtime(p) < newest:
            sys.exit("這張比 code 舊，要重拍：" + p)
    record(repo, "ui", repo.fp("code"), "%d 張截圖" % len(args), files=[os.path.abspath(a) for a in args])
    print("已記錄 %d 張" % len(args))


def cmd_case(repo, args):
    need_list(repo)
    if len(args) != 2 or not args[0].isdigit() or not 1 <= int(args[0]) <= load(repo)["cases"]:
        sys.exit("用法：gate.py case N \"證據\"，N 要在案例表範圍內，一次一列")
    if len(args[1].strip()) < 10:
        sys.exit("證據太短，寫清楚做了什麼、看到什麼")
    record(repo, "case:" + str(int(args[0])), repo.fp("code"), args[1].strip())
    print("已記錄案例 " + args[0])


def cmd_pr(repo, args):
    need_list(repo)
    if len(args) != 1 or not args[0].isdigit():
        sys.exit(HELP)
    code, out = sh(["gh", "pr", "view", args[0], "--json", "body,headRefName,headRefOid,url"], repo.root)
    if code:
        sys.exit("讀不到 PR " + args[0])
    pr = json.loads(out.decode())
    if pr["headRefName"] != repo.branch:
        sys.exit("PR %s 是 %s 的，不是現在的 branch" % (args[0], pr["headRefName"]))
    if repo.dirty() or pr["headRefOid"] != git(repo.root, "rev-parse", "HEAD"):
        sys.exit("本機跟 PR 的內容不一樣，先 commit 並 push")
    ui = [r for r in evaluate(repo, load(repo)) if r[0] == "ui"][0]
    if ui[2] == "todo":
        sys.exit("畫面驗證還沒完成：" + ui[3])
    if ui[2] == "ok" and not re.search(r"user-attachments/assets/|!\[[^\]]*\]\(https?://|<img ", pr["body"]):
        sys.exit("PR 描述裡沒有截圖，用 gh pr edit %s --body-file ... --attach ... 補上" % args[0])
    with editing(repo) as d:
        d["pr_expected"] = True
    record(repo, "pr", repo.fp("code"), pr["url"])
    print("已記錄 " + pr["url"])


def cmd_skip(repo, args):
    need_list(repo)
    d0 = load(repo)
    if len(args) != 2 or args[0] not in list(LABELS) + ["case:%d" % n for n in range(1, d0["cases"] + 1)]:
        sys.exit(HELP)
    if len(args[1].strip()) < 5:
        sys.exit("要寫原因")
    with editing(repo) as d:
        d["skips"][args[0]] = {"reason": args[1].strip(), "fp": repo.fp("code")}
        d.pop("shown", None)
    print("已標跳過，會顯示給使用者看：%s" % args[0])


def cmd_wait(repo, args):
    if len(args) != 1 or len(args[0].strip()) < 4:
        sys.exit("用法：gate.py wait \"在等使用者決定什麼\"")
    with editing(repo, create=True) as d:
        d["wait"] = args[0].strip()
    print("下一次可以停下來，缺的項目會列給使用者看")


def cmd_status(repo, _args):
    d = load(repo)
    if not d or not d["inited"]:
        return print("這個 branch 還沒有清單")
    mark = {"ok": "[x]", "skip": "[跳過]", "todo": "[ ]"}
    for key, label, st, note in evaluate(repo, d):
        print("%s %s（%s）：%s" % (mark[st], label, key, note))


def hook_repo(payload):
    for cwd in (payload.get("cwd"), os.environ.get("CLAUDE_PROJECT_DIR")):
        if cwd:
            with contextlib.suppress(LookupError):
                return Repo(cwd)
    return None


def say(**out):
    print(json.dumps(out, ensure_ascii=False))


def hook_stop(payload):
    repo = hook_repo(payload)
    if not repo:
        return
    d = load(repo)
    rows = evaluate(repo, d) if d and d["inited"] else []
    todo = listing(rows, ("todo",))
    started = bool(d and d["inited"])
    if not started and not repo.diffs():
        return
    if started and not todo:
        skipped = listing(rows, ("skip",))
        with editing(repo) as e:
            e.pop("wait", None)
            shown, e["shown"] = e.get("shown"), skipped
        if skipped and shown != skipped:
            say(systemMessage="TDD 清單完成，但這些被跳過：\n" + skipped)
        return
    missing = todo or "- 還沒建立清單"
    if d and d.get("wait"):
        with editing(repo) as e:
            why = e.pop("wait")
        return say(systemMessage="TDD 清單還沒完成，在等你：%s\n還缺：\n%s" % (why, missing))
    busy = [t for t in payload.get("background_tasks") or [] if t.get("status") in (None, "running", "pending")]
    if busy:
        return say(systemMessage="背景工作還在跑，TDD 清單還缺：\n" + missing)
    say(decision="block", reason=(
        "tdd-dev-process 清單還沒完成，不能結束：\n%s\n\n"
        "繼續做完並用 %s 記錄（gate.py help 看用法）。"
        "真的要等使用者決定才能往下，跑 gate.py wait \"在等什麼\"；做不到的用 gate.py skip 寫原因。"
        "不要為了停下來而用 wait 或 skip。" % (missing, ME)))


PR_CREATE = re.compile(r"(?:^|[;&|({\n]|\$\(|`)\s*(?:\w+=\S*\s+)*(?:\S*/)?gh(?:\s+-\S+(?:\s+[^-\s]\S*)?)*\s+pr\s+(?:create|new)\b")


def bare(command):
    """拿掉 heredoc 內容和引號字串，避免文件裡提到指令就被當成要執行"""
    command = re.sub(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?\n\s*\2(?=\n|$)", r"\3", command, flags=re.S)
    return re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", "Q", command.replace("\\\n", " "), flags=re.S)


def hook_pr(payload):
    command = (payload.get("tool_input") or {}).get("command", "")
    if not PR_CREATE.search(bare(command)):
        return
    cd = re.match(r"\s*cd\s+(\"[^\"]+\"|'[^']+'|[^\s;&]+)", command)
    if cd:
        payload = dict(payload, cwd=os.path.join(payload.get("cwd") or "/", os.path.expanduser(cd[1].strip("\"'"))))
    repo = hook_repo(payload)
    d = load(repo) if repo else None
    if not d or not d["inited"]:
        return
    rows = evaluate(repo, d, for_pr=True)
    why = listing(rows, ("todo",))
    if repo.dirty():
        why += "\n- 還有沒 commit 的改動。commit、push、開 PR 要分開跑"
    if any(r[0] == "ui" and r[2] == "ok" for r in rows) and "--attach" not in command:
        why += "\n- 有截圖但沒有用 --attach 附上，描述要有 Before/After 段"
    if why.strip():
        return say(hookSpecificOutput={
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": "tdd-dev-process 清單沒過，先不能開 PR：\n" + why.strip() + "\n用 " + ME + " 記錄。"})
    with editing(repo) as e:
        e["pr_expected"] = True


def main():
    name, args = (sys.argv[1] if len(sys.argv) > 1 else "help"), sys.argv[2:]
    if name.startswith("hook-"):
        try:
            payload = json.load(sys.stdin)
            {"hook-stop": hook_stop, "hook-pr": hook_pr}[name](payload)
        except Exception as e:  # hook 壞掉要讓使用者看到，不能安靜放行
            say(systemMessage="TDD 清單的檢查腳本出錯，這次沒有檢查：%s: %s" % (type(e).__name__, e))
        return
    cmds = {"init": cmd_init, "run": cmd_run, "mutate": cmd_mutate, "shots": cmd_shots, "case": cmd_case,
            "pr": cmd_pr, "skip": cmd_skip, "wait": cmd_wait, "status": cmd_status}
    if name not in cmds:
        return print(HELP)
    try:
        cmds[name](Repo(os.getcwd()), args)
    except LookupError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
