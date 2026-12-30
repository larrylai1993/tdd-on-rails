#!/usr/bin/env python3
"""把開 PR 前的檢查加進 ~/.claude/settings.json。重複跑不會多加。移除：install.py --uninstall"""
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~/.claude")
EXPECTED = os.path.join(HOME, "skills", "tdd-on-rails")
SETTINGS = os.path.realpath(os.path.join(HOME, "settings.json"))
MARK = "tdd-on-rails/scripts/gate.py"
ENTRY = {
    "matcher": "Bash",
    "hooks": [{
        "type": "command",
        "if": "Bash(gh *)",
        # 檔案不在時要放行：python3 找不到檔案會回 2，Claude Code 會當成擋下
        "command": 'f="$HOME/.claude/skills/%s"; [ ! -f "$f" ] || python3 -B "$f" hook-pr' % MARK,
        "timeout": 60,
    }],
}


def main():
    remove = sys.argv[1:] == ["--uninstall"]
    if sys.argv[1:] and not remove:
        sys.exit(__doc__)
    if not remove and os.path.realpath(HERE) != os.path.realpath(EXPECTED):
        sys.exit("要放在 %s 才能用，現在在 %s" % (EXPECTED, HERE))
    raw = ""
    if os.path.exists(SETTINGS):
        with open(SETTINGS, encoding="utf-8") as f:
            raw = f.read()
    try:
        data = json.loads(raw) if raw.strip() else {}
        entries = data.setdefault("hooks", {}).setdefault("PreToolUse", [])
        ours = [e for e in entries if MARK in json.dumps(e)]
    except (ValueError, AttributeError) as e:
        sys.exit("看不懂 %s，沒有動它：%s" % (SETTINGS, e))
    if bool(ours) != remove:
        print("本來就沒有裝" if remove else "已經裝過了，沒有改動")
    else:
        if remove:
            data["hooks"]["PreToolUse"] = [e for e in entries if e not in ours]
        else:
            entries.append(ENTRY)
        os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
        if raw:
            backup = SETTINGS + ".bak-" + time.strftime("%Y%m%d%H%M%S")
            shutil.copy2(SETTINGS, backup)
            print("原本的設定備份在 " + backup)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(SETTINGS))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        if raw:
            shutil.copymode(SETTINGS, tmp)
        os.replace(tmp, SETTINGS)
        print("已移除開 PR 前的檢查，要整個刪掉就再刪 " + EXPECTED if remove else "裝好了。開新的 Claude Code session，輸入 /tdd-on-rails 就能用")
    if not remove:
        for tool in ("git", "gh"):
            if not shutil.which(tool):
                print("提醒：找不到 %s，要先裝" % tool)


if __name__ == "__main__":
    main()
