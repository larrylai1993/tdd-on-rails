# TDD on Rails

[English](README.md) | 繁體中文

給 Claude Code 用的 Ruby on Rails TDD 流程，加上一份由程式檢查的完成清單。測試沒跑、畫面沒驗、lint 沒過，AI 就不能說做完，也不能開 PR。

## 快速安裝

```bash
git clone https://github.com/larrylai1993/tdd-on-rails.git ~/.claude/skills/tdd-on-rails
python3 ~/.claude/skills/tdd-on-rails/install.py
```

裝完開一個新的 Claude Code session，輸入：

```
/tdd-on-rails 訂單列表要可以依日期篩選
```

第二行指令會在 `~/.claude/settings.json` 加一個 hook，用來在開 PR 前檢查。它會先備份，不會動到其他設定，重複跑也不會多加。

只適用 Rails 專案，流程以 RSpec、RuboCop、migration 為前提。

需要 `git`、Python 3.9 以上、[GitHub CLI](https://cli.github.com/) 2.99.0 以上（要能用 `gh pr create --attach` 上傳截圖）。目前只在 macOS 上用過，Windows 不支援。

| 要做什麼 | 指令 |
|---|---|
| 更新 | `git -C ~/.claude/skills/tdd-on-rails pull` |
| 移除 | `python3 ~/.claude/skills/tdd-on-rails/install.py --uninstall`，再刪掉資料夾 |

## 流程長怎樣

1. **定規格**：AI 先問清楚邊界，列出案例表，等你確認。這是你最該花時間看的一步。
2. **分開寫**：測試和實作交給兩個互相看不到的 AI，避免測試順著實作寫。小修正會走精簡流程，不分開。
3. **故意改壞**：把 code 改壞幾處，確認測試真的會變紅。
4. **開畫面操作**：實際點一次並截圖。
5. **開 PR**：你要求才開，截圖會附在描述裡。

## 清單檢查什麼

| 項目 | 通過條件 |
|---|---|
| 測試 | 沒有失敗，RSpec 至少要跑到 1 條 |
| Lint | 沒有報錯。專案有用 Pronto 就一定要跑 Pronto |
| 故意改壞 | 至少 1 處，每一處都有測試變紅 |
| 截圖 | 檔案存在，而且比 code 新 |
| 案例表 | 每一列都有寫驗證證據 |
| PR（開了之後） | 描述有圖，PR 的 code 跟本機一樣 |

- Code 一改，前面的紀錄就失效，要重做。
- 做不到的項目，AI 可以寫原因跳過，原因會直接顯示給你看。
- 只有叫了這個 skill 的工作會被檢查，平常問答不受影響。

看目前做到哪，在專案裡跑：

```bash
python3 ~/.claude/skills/tdd-on-rails/scripts/gate.py status
```

## 個人設定（可以不做）

規格寫好時，AI 會問要不要存成筆記，不存也可以。

不想每次被問，或團隊有自己的規矩，就在這個資料夾建一個 `local.md`，用白話寫就好。它不會進 git，更新時也不會被蓋掉：

```markdown
- 計劃檔放 ~/notes/plans/，檔名用「卡號 計劃名」
- Commit message 用英文
- 畫面驗證時，用 bin/dev 起 server，port 用 3100
```

## 擋不住的

- 案例證據是 AI 自己寫的，截圖內容程式也看不懂，這兩個還是要人看。
- `/resume` 或 `/clear` 之後，回覆前的檢查會失效，要重新叫一次 skill。開 PR 的檢查不受影響。
- 連續擋 8 次後，Claude Code 會放行。
- 只攔 `gh pr create`，從網頁開 PR 不會攔。
- 檢查程式自己出錯時會放行，並顯示訊息。

## 改了 `gate.py` 之後

```bash
python3 -B scripts/test_gate.py
```
