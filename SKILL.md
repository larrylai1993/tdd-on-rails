---
name: tdd-on-rails
description: Ruby on Rails 專案的 TDD 流程守則：主對話定規格，測試和實作交給兩個互相看不到的 subagent，合併後故意改壞 code 檢查漏測，再開真的網頁操作，最後才 PR。當使用者要開發新功能、調整既有行為、修 bug、重構，或請你「照流程走 / 用 TDD 做」時套用。只適用 Rails 專案（Gemfile 裡有 rails），不適用純查詢、純說明、或一行字的瑣碎修改。 TDD workflow for Ruby on Rails projects only. Use when the user asks to build a feature, change existing behavior, fix a bug, refactor, or "do it with TDD". Not for questions, explanations, or one-line edits.
hooks:
  Stop:
    - hooks:
        - type: command
          command: 'f="$HOME/.claude/skills/tdd-on-rails/scripts/gate.py"; [ ! -f "$f" ] || python3 -B "$f" hook-stop'
          timeout: 60
---

# TDD on Rails

只適用 Ruby on Rails 專案。Gemfile 裡沒有 rails 就告訴使用者這個流程不適用，不要硬套。

用使用者的語言回覆，產出的規格、測試描述、commit 和 PR 也一樣，除非專案另有慣例。

## 核心規則（Core Rule）

1. 不要一收到需求就動手寫 production code。先走 Phase 0，規格經使用者確認才往下。
2. **規格是唯一依據**。測試和實作都照規格做，兩邊看不到對方。同一個人出題又作答，測試會順著實作的想法寫，漏掉的邊界不會被發現。
3. 主對話負責規格、分派、合併、判斷誰錯。走完整流程時，主對話不自己寫測試或實作。
4. 規格沒寫到的行為，誰都不能猜。agent 停下來回報，主對話問使用者，補進規格後再繼續。

## 個人設定

這個 skill 資料夾裡有 `local.md` 就先讀，裡面是使用者自己的設定（計劃檔放哪、commit 和 PR 的寫法、專案的驗證方式）。跟這份文件衝突時，以 `local.md` 為準。沒有這個檔就照這份文件做。

文件裡提到的其他 skill 是有裝才用，沒裝就照文件的說明自己做。

---

## 完成清單（由 hook 檢查）

做了什麼要用腳本記錄，不是自己說做完就算。回覆前 hook 會檢查，缺項就不能結束；`gh pr create` 前會再檢查一次。

```bash
G=~/.claude/skills/tdd-on-rails/scripts/gate.py
python3 $G init --cases 4                       # 規格確認、切好 branch 後，照案例表列數建立
python3 $G run spec -- bundle exec rspec spec/path/to/xxx_spec.rb
python3 $G mutate app/x.rb --old 'a > b' --new 'a >= b' -- bundle exec rspec spec/path/to/xxx_spec.rb
python3 $G shots after-1.png after-2.png
python3 $G case 1 "輸入 256 字，畫面顯示查無資料，沒有跳錯誤"
python3 $G run lint -- bundle exec pronto run -c origin/master --exit-code   # commit 後跑
python3 $G pr 12345                             # 開 PR 或更新描述後
python3 $G status
```

- 紀錄綁定當時的 code。code 一改，測試、Pronto、故意改壞、截圖、案例全部要重做；只改測試檔時，截圖和案例不用重做。
- 案例一列一列驗、一列一列記，證據寫實際看到的內容。畫面文字、PR 描述、issue／卡片要一致。
- 真的要等使用者決定才能往下，跑 `wait "在等什麼"`，只對下一次停下有效。
- 做不到的項目用 `skip ITEM "原因"`，原因會直接顯示給使用者。沒有畫面或 API 行為改變時，`ui` 用這個跳過。
- 不要為了停下來而用 `wait` 或 `skip`，也不要直接改清單檔。
- `/resume` 或 `/clear` 之後回覆前的檢查會失效，接著做同一件工作時重新叫一次這個 skill。

---

## 先決定走哪一種

| | 完整流程 | 精簡流程 |
|---|---|---|
| 什麼時候 | 牽涉金額、庫存、權限、租戶資料、狀態轉換、對外 API，或跨好幾層 | 一兩行的修正，不牽涉左邊任何一項 |
| Phase 0 | 全做 | 直接列案例表給使用者確認 |
| 測試和實作 | 兩個 subagent | 主對話自己做，仍然先寫測試、確認會紅 |
| 故意改壞 | 必做 | 必做，至少把這次的修正拿掉一次，確認測試會紅 |
| 開網頁操作 | 畫面或 API 行為有變就做 | 同左 |

開始時用一句話告訴使用者走哪一種。

---

## Phase 0：定規格（不寫任何 code）

1. 讀過相關的既有程式碼、測試，以及 repo 的 `AGENTS.md`／`CLAUDE.md` 和對應 guide，理解目前行為。查得到的事實自己查，不拿來問。
2. **該不該做、選哪個方案**：高風險的改動先列出做與不做的理由、可行方案和取捨，由使用者決定。有 `engineering-critical-thinking` skill 就套用。
3. **問完邊界**：方向定了之後一次問一輪（有 `grilling` skill 就套用），每題附建議答案；要等別題答案才能問的留到下一輪。至少問到：
   - 關聯情境要不要一起處理？不能動的地方是哪些？
   - 空值、上下限、重複送出、同時操作、中途失敗時怎麼辦？
   - 要訂上限時，列出每個受影響的欄位和它在 DB 的長度，不能只看主要的那一個。
   - 沒權限、別人的資料、混合送出（一部分合法、一部分不合法）怎麼辦？
   - 要不要 log、通知、操作紀錄？
   - 要不要 migration、資料回填？既有資料怎麼處理？
   - 哪些畫面和使用者受影響？
4. **寫成規格**（格式見下）。使用者要存計劃檔就放進去，不存就直接貼在對話裡。
5. **等使用者確認規格後**，才進入 Phase 1。

### 規格格式

分成「規格」和「實作備註」兩段。**交給 agent 的只有「規格」這段**，實作備註（打算改哪裡、怎麼改）留給主對話。

**案例表**，每列一個編號：

| # | 情境 | 前提與輸入 | 預期結果 | 不該發生 | 舊 code 上 |
|---|---|---|---|---|---|
| 1 | 檔案放進自己的資料夾 | … | 成功 | | 綠 |
| 2 | 帶別人的資料夾 ID | … | 被拒絕 | DB 多一筆 | 紅 |
| 3 | 自己和別人的資料夾一起送 | … | 整批被拒絕 | 只存進自己的那筆 | 紅 |

「舊 code 上」寫這條測試在改動前應該是紅還是綠。綠的是要保護的既有行為。

**對外介面**：兩邊要接得起來的東西全部先定好，例如 endpoint、參數、回應格式、錯誤碼與訊息、class 和 method 簽名、job 名稱與參數、欄位名稱、i18n key。內部怎麼寫不要寫進規格。

**寫夠了沒**：每一列都能直接寫成一條測試，不用再猜，才算寫完。

### 計劃檔放哪

計劃檔可以不存。`local.md` 有寫位置就照它放，沒有就在規格寫好時問使用者一次：

> 規格要存成筆記嗎？要的話放哪個資料夾？不存也可以，不影響流程。

- **要存**：檔名用「卡號（有的話）加看名字就懂的計劃名」，例如 `ABC-101 訂單列表可以依日期篩選.md`。問使用者要不要把位置寫進 `local.md`，下次就不用再問。
- **不存**：規格留在對話裡，分派給 agent 時貼完整內容。後面提到「更新計劃檔」的步驟改成更新對話裡的規格。
- 不管放哪，都**不要 commit 進專案 repo**，除非使用者要求。

---

## Phase 1：特徵測試（重構或修改既有行為時才做）

動手前先把**現在的行為**用測試記下來，之後變紅就代表行為被改到。

- 交給測試 agent 做。這是唯一要它讀舊實作的階段，因為此時舊 code 就是規格。
- 先盤點既有測試缺什麼，只補這次會動到的範圍。狀態類的功能把狀態組合列完整。
- 權限從 controller 開始測，檢查 DB 有沒有被改，不只看回應；同時要測「有權限的可以做」。
- 同時操作的測試要用真的 DB，不能用 mock。
- 這些測試必須在還沒改的 code 上全綠。
- **發現舊 bug**：不要把錯的行為寫成正確答案。測試寫修好後該有的樣子，在 example 裡用 `pending '已知漏洞：…'` 標記，再回報使用者，由使用者決定這次修不修，或那其實就是業務邏輯。
- 規格要改掉的行為不必寫特徵測試，列進案例表就好。

純重構沒有新行為：這個階段的測試就是考題，跳過 Phase 2 的測試 agent，只派實作 agent，並告訴它哪些行為不能變。

---

## Phase 2：測試和實作分開做

### 開工前

- `git status --short` 確認目前 checkout 乾淨。有不認得的改動就停下來問。
- 記下起點 commit：`git rev-parse HEAD`。Phase 1 有新增測試而使用者還沒要求 commit 時，把那些檔案的路徑一併記下。

### 兩個 agent

同一則訊息一起派出去，都用 `general-purpose`。**不要用 `fork`**，fork 會帶著整段對話，等於兩邊都知道答案。

| | 測試 agent | 實作 agent |
|---|---|---|
| 在哪裡做 | 目前的 checkout | `isolation: "worktree"` |
| 拿到什麼 | 規格、起點 commit、測試 guide 的路徑 | 規格、起點 commit、對應層的 guide 路徑 |
| 可以看 | 既有 code、factory、鄰近 spec | 既有 code、既有 spec |
| 不能看 | 實作 agent 的 worktree、計劃檔 | 目前的 checkout、計劃檔 |
| 不能改 | production code | 測試檔 |
| 跑 rspec | 可以 | **不行**，只跑 `ruby -c` 和 rubocop |

實作 agent 不跑 rspec 的原因：兩邊通常共用同一個本機 test DB，同時跑會互相干擾；新的 worktree 也沒有被 gitignore 的設定檔，例如 `config/database.yml`。

### 測試 agent 的 brief 要寫

- 貼上完整規格，每一列至少一條測試，描述裡看得出對應哪個編號。
- 「不該發生」那欄要有斷言，不能只驗回應。
- 只從規格定好的對外介面測，不測內部怎麼寫，也不 mock 被測的物件本身。
- 遵循鄰近既有測試的風格（RSpec、FactoryBot、`let` / `subject`、`describe` / `context` / `it`），放在對應目錄。描述用使用者行為（`context '當...' do` / `it '應該...' do`）。
- 有前端改動時，遵循既有 `*.spec.ts` / `*.test.tsx` 風格。
- 跑測試，逐條比對「舊 code 上」那欄。該紅的要**因為規格描述的原因**而紅；因為 factory 寫錯、語法錯而紅的不算。
- 規格有洞就列出來回報，不要自己決定。
- 回報：編號對應到哪條測試、紅綠結果、紅的原因、規格問題。

### 實作 agent 的 brief 要寫

- 貼上完整規格。先確認 worktree 的 `HEAD` 是起點 commit，不是的話 `git switch --detach <起點 commit>`。
- 用最小改動完成規格，由內而外：Model / Domain、Service / Job、Migration、Controller / API、Frontend。
- 優先 early return / guard clause；nil 安全要明確；注意 N+1；每個新的 `.rb` 檔開頭加 `# frozen_string_literal: true`。
- Migration 只寫檔案，不要執行。
- 不寫測試，也不要去找新測試。
- 規格有洞就列出來回報，不要自己決定。
- 不 commit。回報：worktree 路徑、改了哪些檔、每個編號由哪段 code 負責、規格問題。

任何一邊回報規格有洞：問使用者，更新計劃檔，再用 `SendMessage` 把**同一份更新**給兩邊。

---

## Phase 3：合併，判斷誰錯

1. 等兩邊都做完。先確認測試 agent 沒動 production code、實作 agent 沒動測試檔。
2. 把實作搬進目前的 checkout：
   ```bash
   git -C <worktree> add -N .
   git -C <worktree> diff --binary <起點 commit> > <暫存路徑>/impl.patch
   git apply --check <暫存路徑>/impl.patch && git apply <暫存路徑>/impl.patch
   ```
3. 有 migration 時，先確認環境是本機，再執行。
4. 跑新測試和相關的既有測試：
   ```bash
   bundle exec rspec spec/path/to/xxx_spec.rb
   ```

有紅的就回去看規格，不是看哪邊比較好改：

| 情況 | 怎麼處理 |
|---|---|
| 實作不符合規格 | 告訴實作 agent「案例 N：什麼輸入、規格要什麼、實際得到什麼」。**不要貼測試 code、測試檔路徑或 backtrace 裡的 spec 內容** |
| 測試不符合規格 | 告訴測試 agent 哪一條跟規格第幾列不一致。**不要貼實作 code** |
| 規格沒講清楚 | 問使用者，更新規格，兩邊都通知 |

不准為了變綠而放寬斷言、刪測試或加 `skip`。來回最多 5 次，仍失敗就停下來，附證據回報。

---

## Phase 4：故意改壞，檢查漏測（必做）

全綠只代表測試沒抱怨，不代表測試抓得到錯。

1. 主對話看著實作的 diff，列出要改壞的地方。每次只改壞一處：
   - 案例表每一列，至少改壞一處負責它的 code
   - 拿掉權限檢查、資料範圍限制（例如只能查自己的資料）、狀態檢查
   - 上下限差一（`>` 改 `>=`、5 改 6）、條件反過來
   - 拿掉 transaction、lock、避免重複的檢查
   - 拿掉存檔、刪除、通知、log 這類副作用
2. 開始前先把要改壞的檔案逐一複製到暫存路徑。不要只靠 `git diff` 備份，還沒 commit 的新檔案不會出現在裡面。
3. 用 `gate.py mutate` 逐一執行，它會改壞、確認真的有改到、跑相關 spec、記下結果、還原。DB 共用，**要一個一個跑**。
4. 語法錯誤或載入失敗造成的紅不算抓到，換個改法重來。
5. 全部跑完，用 `cmp` 確認每個檔案跟備份一模一樣，再跑一次測試確認全綠。

**沒抓到的**：告訴測試 agent「規格第 N 列的這個行為沒有被測到」，請它補測試，不給它看實作。補完把那幾處重跑一次。如果規格根本沒有這個行為，就是規格漏了，或實作多做了，問使用者。改壞後行為其實沒變的，寫明原因後排除。

結果用表格給使用者：改壞什麼、抓到或沒抓到、怎麼處理。

---

## Phase 5：開真的網頁操作

畫面或 API 行為有變就做。交給第三個 agent（`general-purpose`），**只給規格和怎麼開環境**，不給實作和測試。

**怎麼開環境**，依序選：

1. 專案有自己的驗證 skill 或說明文件就照它做。另外開一個 server，不要碰使用者正在用的那個。
2. 沒有的話，用 docker 開臨時的 DB，加上本機起的 API 和前端：
   - container 取專屬名稱，只綁 `127.0.0.1`，避開使用者正在用的 port
   - 密碼和金鑰當場隨機產生，不用正式環境的，也不印出來
   - 只塞自己造的測試資料，不連 staging 或正式 DB

**要做什麼**：

- 照案例表，用瀏覽器實際點按、填表、送出。瀏覽器操作用手邊有的工具，例如 `playwright-cli`。
- 除了看畫面，也查 DB 或檔案，確認真的有存、該擋的真的沒存。重新整理後再看一次。
- 記下 console error 和 4xx / 5xx。
- 每個案例截圖，留著給 PR 用，回報「做了什麼、看到什麼、符不符合規格」。
- 修 bug 或改既有行為時，先在舊 code 上拍 Before，換回新 code 再拍 After。
- 截圖要自己打開看過，畫面上的文字以截圖為準。IP、個資、金鑰先遮掉。
- 走不到的案例要說原因，不能算通過。

**重構時多做新舊版本對照**：起點 commit 和新版各開一份，送同一批請求，比對回應、DB 和產出的檔案。時間、隨機 ID 這類本來就會變的欄位先遮掉再比。

**收尾**：只停自己開的 process 和 container，刪掉自己造的資料。

發現問題就回 Phase 3 的表格處理，並補一條會抓到它的自動測試。

---

## Phase 6：品質檢查

```bash
# 只檢查改動的 Ruby 檔（含新檔案）
{ git diff --name-only --diff-filter=d HEAD; git ls-files -o --exclude-standard; } | grep '\.rb$' | sort -u | xargs bundle exec rubocop

# 以下是有用 Pronto 的專案，沒有的話跑專案自己的 lint
# commit 前
bundle exec pronto run --workdir --exit-code

# commit 後、開 PR 前，跟 CI 用同一個指令。預設 branch 不是 master 就換掉
git fetch origin master && bundle exec pronto run -c origin/master --exit-code
```

- 前端有改：跑專案的 type-check / lint。
- 新的 warning / offense 完成前先修掉，除非使用者明確接受。修完重跑相關 spec。
- 改動範圍很大、相關 spec 不足以涵蓋，或使用者要求時，才跑完整 `bundle exec rspec`。
- 移除這次流程建立的 worktree，移除前確認實作已經搬回來。

完成後回報：案例表逐列結果、故意改壞的結果、網頁操作的結果、沒驗到的部分。

---

## Phase 7：PR（只有使用者要求才做 branch / commit / PR）

開 PR 前清單要全過。commit、push、`gh pr create` 分三次跑，不要串成一行，hook 才檢查得到 commit 後的狀態。

開了 PR 之後又改行為：重驗、重拍、重跑 lint，更新 PR 描述、圖、issue／卡片和計劃檔，再跑一次 `gate.py pr`。

1. 開分支 `feat/<計劃名英文 slug>`（或 `fix/...`）。
2. **只 commit 實作與測試**，不要 commit 計劃檔。
3. Commit message 照專案慣例，看 `git log` 和 repo 裡的說明。
4. PR 標題照專案慣例，寫改了什麼行為，不寫改了哪個檔。
5. repo 有自己的 PR 模板就用它，並補上 Before/After；沒有就用下方模板。截圖用 `--attach` 上傳，描述裡的本機路徑會自動換成 GitHub 網址：
   ```bash
   gh pr create --title "..." --body-file body.md --attach ./before.png --attach ./after.png
   ```

### PR Description 撰寫原則

- **以業務邏輯、流程、重點為主**：說清楚「為什麼改、改了什麼行為、使用者/資料會怎麼變」。
- **不要**塞一堆檔名路徑，也**不要**滿版反引號標註類別 / 方法名。需要時點到為止。
- 有畫面驗證就一定要有 Before/After 截圖。
- 流程複雜、文字講不清楚時才附 Mermaid 流程圖。

### PR 模板

````markdown
## 需求來源

（為什麼要做這個改動？來自什麼需求或問題？）

## 功能/問題描述

（目前的行為是什麼？為什麼有問題？）

## 作法

（做了什麼改動、為什麼，幾句話講完，不列檔名）

## Before/After

**Before**：（情境）

![說明](./before.png)

**After**：（情境）

![說明](./after.png)

## Additional Note

（可選：補充說明、限制、後續 TODO、需要在部署環境設定的環境變數等）
````

---

## 失敗處理（Failure Handling）

- **測試失敗**：讀完整錯誤與 backtrace，照 Phase 3 的表格判斷是規格、測試還是實作的問題。
- **NoMethodError on nil**：檢查關聯有沒有載入、early-return 的 nil 行為、`&.` 漏接。
- **N+1 / 慢查詢**：補 `includes` / `preload` / `eager_load`，必要時加 index。
- **Migration 衝突**：檢查有沒有未合併的 migration；`db:rollback` 僅在安全、非破壞性時使用。
- **最多重試 5 次**。仍失敗就停下來，附證據回報目前狀態。

---

## 專案提醒（Project Reminders）

- Soft delete 行為要謹慎；用 `default_scope` / `unscoped` 時想清楚是否會漏資料。
- 通知類（email、push）放背景任務，盡量 fire-and-forget，不要卡住 request。
- 多租戶系統要確認查詢有限定範圍，不會撈到別的租戶的資料。
- 環境變數集中管理，新增的也要補到對應的設定來源。
