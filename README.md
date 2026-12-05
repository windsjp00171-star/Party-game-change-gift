# 派對房 PartyRoom（暫名）

聖誕交換禮物＋派對破冰遊戲房間。規格見 [`docs/SPEC.md`](docs/SPEC.md)，開發規範見 [`CLAUDE.md`](CLAUDE.md)。

目前進度：
- **里程碑 1：骨架與同步**：開房、加入、主持人推進、即時同步與斷線重連。
- **里程碑 2：入場簽名**：開房選交換模式 → 玩家選頭像、手寫簽名、匿名回答 3 題、拿到禮物號碼；大螢幕聖誕卡照原速重播簽名。

- **里程碑 3：兩個破冰遊戲**：猜猜這是誰（8 題、20 秒）、誰最可能（6 題、15 秒）、計分、排行榜；主持人可提前結束、加 10 秒、下一題。
- **里程碑 4：交換禮物大戰**：發道具卡、輪流選禮物（主持人可代選）、出卡時間（搶奪／保護／交換／塞給你）、最後機會、撤回上一步；一般版與兩種天堂地獄版。
- **里程碑 5：頒獎**：自動獎（王者禮物、江洋大盜、讀心大師、撲克臉、地獄之王）一個個揭曉、最佳送禮人投票、全體簽名卡下載成 PNG。
- **里程碑 6：視覺與音效**：粉圓體／Caveat 字型、暖色光暈、大螢幕燈串與飄雪、紙卡材質；關鍵瞬間動畫（簽名金粉、倒數心跳、揭曉鼓聲＋翻面＋彩帶、搶奪震動＋貼紙、保護金泡泡、交換對飛、頒獎聚光燈＋紙花雨）；大螢幕音效（WebAudio 即時合成，無授權問題，主持人可一鍵靜音）；控制台亮色模式。
- **規則說明**：每個遊戲開始前先停在規則卡（大螢幕＋主持人照念＋玩家手機），玩到一半可點「📖 規則」再看。
- **「現在要做什麼」提示條**：三種畫面最上方都會寫出此刻誰該做什麼，依身分給不同的話，有倒數就一起顯示。

- **自訂題目**：主持控制台的「✏️ 自訂題目」可以每行一題改入場題目、「誰最可能」題目、題數、秒數、交換玩法，只影響這一場。建議派對前先開房改好（房間保留 24 小時）。

可以直接改文字、不用動程式的設定檔（全部房間的預設值）：
- `content/intro_questions.json`：入場三題題庫（草稿）
- `content/instructions.json`：提示條的說法（草稿）
- `content/most_likely_questions.json`：「誰最可能」題庫（草稿）
- `content/rules.json`：每個遊戲開始前的規則說明（草稿）
- `playbooks/christmas.json`：題數、每題秒數

## 結構

```
app.py                 Flask 進入點（CSRF、blueprint、錯誤頁）
config.py              讀 .env
db.py                  唯一的 Supabase client ＋ Realtime HTTP 廣播
engine/                派對引擎：房號與 token、劇本展開、房間／玩家／推進
playbooks/             劇本設定檔（模組順序與參數）
routes/decorators.py   唯一一份權限裝飾器（@host_required、@player_required …）
routes/api.py          JSON API
routes/pages.py        頁面與 QR code
static/js/realtime.js  唯一初始化 supabase-js 的檔案（只訂閱廣播）
static/js/sync.js      廣播＋10 秒輪詢＋回前景／網路恢復立即重拿
supabase/migrations/   建表 SQL
tests/                 pytest（用記憶體假資料庫，不需要 Supabase）
```

## 一、準備 Supabase（只做一次）

1. 在 Supabase 建一個新專案。
2. 後台 **SQL Editor** → 依序貼上並執行（**Run**）：
   - `supabase/migrations/0001_init.sql`（建表）
   - `supabase/migrations/0002_grant_service_role.sql`（讓伺服器能讀寫資料表；新版 Supabase 必要）
3. 後台 **Realtime → Settings**：確認 **允許公開頻道**（不要開 "private channels only"）。
   玩家免登入，只能用公開頻道；頻道裡只會傳 `version` 數字，不含任何遊戲內容。
4. 後台 **Project Settings → API Keys** 記下三個值：
   - Project URL → `SUPABASE_URL`
   - secret key（或舊版 `service_role`）→ `SUPABASE_SERVICE_KEY`（只放後端）
   - publishable key（或舊版 `anon`）→ `SUPABASE_ANON_KEY`（會送到瀏覽器，正常）

## 二、本機跑起來

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env      # 填入上面三個值，SECRET_KEY 隨便填一串亂數
.venv/bin/pytest          # 跑測試（不需要 Supabase）
.venv/bin/flask --app app run --host 0.0.0.0 --port 5000
```

電腦開 http://localhost:5000 。手機要測的話，手機和電腦連同一個 Wi-Fi，開 `http://<電腦的區網 IP>:5000`。

## 三、部署到 Render（用 4G 實測一定要做）

玩家用自己的行動網路，連不到你家的區網，所以實測請用部署後的網址。

1. Render 後台 → **New → Blueprint** → 選這個 repo（會讀 `render.yaml`）。
2. 依提示填 `SUPABASE_URL`、`SUPABASE_SERVICE_KEY`、`SUPABASE_ANON_KEY`。`SECRET_KEY` 會自動產生。
3. 部署完成後得到 `https://partyroom-xxxx.onrender.com`。
4. 免費方案閒置 15 分鐘會休眠，第一次打開要等 30～60 秒。派對前 10 分鐘先打開一次。

## 四、手機實測步驟（里程碑 1）

準備：主持人手機 A、玩家手機 B 和 C、一台當大螢幕的裝置（電腦或平板；沒有也可以先略過）。

1. **開房**：手機 A 開網站首頁 → 按「開新派對」→ 直接進入主持控制台，記下房號。
2. **開大螢幕**：控制台展開「開大螢幕」，用電腦或平板掃 QR，或打開那個網址。
3. **加入**：手機 B、C 掃大螢幕上的 QR（或在首頁輸入房號）→ 填暱稱 → 加入。
   大螢幕和控制台的人數、名單應在 1～2 秒內更新。
4. **推進**：手機 A 按「下一步」。大螢幕、B、C 應在 1～2 秒內同時切到「猜猜這是誰」。多按幾次走完全部 9 個階段。
5. **重複按**：快速連按「下一步」，或用兩支手機同時打開控制台一起按，階段每次只會前進一格。
6. **鎖屏**：手機 B 鎖屏 → A 按下一步 → 解鎖 B，應立刻顯示新階段，不用等。
7. **斷網**：手機 C 開飛航模式 → A 按兩次下一步 → C 關飛航模式，應立刻追上。
8. **關掉重開**：手機 B 把分頁關掉，重新掃 QR，應直接回到玩家畫面，而且還是同一個暱稱，不會變成新玩家。

畫面最下方的灰色列會顯示同步狀態：
- 「即時連線中」：廣播正常，切換應在 1～2 秒內。
- 「…重連中」或「只靠輪詢」：廣播沒接上，但最多 10 秒內還是會更新。看到這個請告訴我。

## 五、手機實測步驟（里程碑 2：入場簽名）

1. 主持手機開房時選一種交換玩法（一般版／天堂地獄分輪／天堂地獄混池）。
2. 大螢幕停在入場階段時，會顯示一張空白聖誕卡與 QR。
3. 玩家手機掃碼 → 暱稱 → 選頭像 → 用手指簽名 → 回答 3 題 → 看到禮物號碼（天堂地獄版會有金、黑兩個號碼）。
4. 每位玩家簽完名，大螢幕卡片上應照原本的速度一筆一筆寫出他的簽名。
5. 控制台名單：完成入場的人有 ✓，還在填的人顯示「入場中」。
6. 簽到一半把分頁關掉再掃 QR，應回到剛才那一步繼續，不會重來。
7. 同時兩、三個人一起按送出，禮物號碼不會重複。

## 六、手機實測步驟（里程碑 3：破冰遊戲）

至少 3 個人（含主持人也可以按「我也要玩」）都完成入場後：

1. 主持人按「下一步：猜猜這是誰」。大螢幕出現一則匿名答案與 20 秒倒數，手機出現大家的頭像。
2. 答案的作者手機上會看到「這題是你的，保持撲克臉！」，不能作答。
3. 其他人選一個人 → 按「送出，鎖定答案」。大螢幕上已作答的頭像會亮起來（作者的頭像也會在幾秒後亮，避免被看出來）。
4. 倒數到 0 會自動揭曉；主持人也可以按「提前結束」或「加 10 秒」。
5. 揭曉：大螢幕顯示得票長條與答案，手機顯示「猜中了 +100」或「沒猜中」，作者看到騙過幾個人。
6. 主持人按「下一題」⋯⋯ 8 題後進排行榜，再進「誰最可能」（可以投自己，投中得主 +50）。
7. 故意在倒數快結束時一直按「提前結束」、或兩支手機同時打開控制台一起按：每次只會前進一步，分數不會重複加。

## 七、手機實測步驟（里程碑 4：交換禮物大戰）

至少 3 人。破冰遊戲可以一路按「提前結束」快轉到「發道具卡」。

1. 發道具卡：每支手機看到自己拿到的卡，大螢幕顯示各種卡的總數。主持人按「下一步：交換禮物大戰」。
2. 輪到的人手機上出現可以選的號碼（不會出現自己帶的那份）→ 選一個 → 大螢幕顯示「小明 選了 2 號！」。
3. 實際拆開後，主持人按「2 號已拆，開始出卡」→ 15 秒倒數，持卡的人手機亮起可以出的卡。
4. 手上已經有禮物的人出搶奪卡 → 大螢幕播報「⋯換走了⋯！」→ 現場照螢幕交換 → 主持人按「換好了，下一位」。
5. 兩支手機同時按出卡：只有一張生效，另一支看到「慢了一步！」。
6. 主持人按「↩︎ 撤回上一步」：禮物回到原主、卡退回、重新倒數。
7. 全部拆完 → 30 秒「最後機會」→ 交換結束 → 「下一步：頒獎」。
8. 再開一間「天堂地獄（分輪）」房：天堂回合高分先、地獄回合低分先，最後 3 名拿到塞給你卡。

## 八、手機實測步驟（里程碑 5：頒獎）

1. 交換結束後主持人按「下一步：頒獎」，大螢幕一個個揭曉自動獎，得獎者手機出現「🏆 你得獎了！」。
2. 「開始投票：最佳送禮人」：手機出現禮物號碼（沒有自己帶的那份），選一個 → 「投這份！」。大螢幕顯示已投票人數。
3. 倒數結束或主持人按「提前結束投票」：公布最高票的禮物和送禮人。
4. 「秀出全體簽名卡」：大螢幕秀卡片，手機顯示「謝謝你來」與卡片圖片，可以下載；主持人控制台也有「下載全體簽名卡」。
5. 「下一步：結束」。

## 九、視覺與音效（里程碑 6）注意事項

- 大螢幕第一次要點一下右下角「🔔 點一下開啟音效」（瀏覽器規定要有一次點擊才能出聲）。投影前先點好。
- 主持控制台「🔊 大螢幕音效」可以一鍵靜音；「☀️ 亮色模式」在場地很亮時把控制台切成奶油白底。
- 裝置有開「減少動態效果」時，動畫與飄雪都會關掉；舊筆電會自動減少彩帶粒子。

## API

| 方法 | 路徑 | 權限 | 說明 |
| --- | --- | --- | --- |
| POST | `/api/rooms` | — | 開房，body 可帶 `gift_mode`；回 `code`、`host_token`（只出現這一次） |
| GET | `/api/rooms/<code>/state` | 可帶 `X-Player-Token` | 完整狀態；帶 token 時多一個 `me` |
| GET | `/api/rooms/<code>/version` | — | 只回版本號，給輪詢用 |
| POST | `/api/rooms/<code>/players` | — | 加入，回 `player_token` |
| POST | `/api/rooms/<code>/advance` | `X-Host-Token` | 往下一步（下一階段／揭曉／下一題），body `{"expected_step": state.step_no}`；重複呼叫不會跳兩步 |
| POST | `/api/rooms/<code>/extend` | `X-Host-Token` | 倒數加 10 秒，body `{"expected_step": n}` |
| POST | `/api/rooms/<code>/respond` | `X-Player-Token` | 作答 `{"choice_player_id": …}` |
| POST | `/api/rooms/<code>/gift/pick` | `X-Player-Token` | 輪到的人選禮物 `{"expected_step", "number"}` |
| POST | `/api/rooms/<code>/gift/host-pick` | `X-Host-Token` | 主持人代選 |
| POST | `/api/rooms/<code>/gift/card` | `X-Player-Token` | 出卡 `{"expected_step", "card", …}`；最先送到的生效 |
| POST | `/api/rooms/<code>/gift/undo` | `X-Host-Token` | 撤回上一步 |
| POST | `/api/rooms/<code>/awards/vote` | `X-Player-Token` | 最佳送禮人投票 `{"number": 禮物號碼}` |
| GET／POST | `/api/rooms/<code>/settings` | `X-Host-Token` | 讀取／修改這一場的題目、題數、秒數、交換玩法（只改有送來的欄位） |
| GET | `/api/rooms/<code>/progress` | — | 誰已作答（不含選了誰），大螢幕與主持人用 |
| POST | `/api/rooms/<code>/me/avatar` | `X-Player-Token` | 選頭像 `{"avatar": "tree"}` |
| POST | `/api/rooms/<code>/me/signature` | `X-Player-Token` | 簽名筆畫 `{"strokes": [[[x, y, t], …], …]}`（座標 0～1、t 毫秒） |
| POST | `/api/rooms/<code>/me/answers` | `X-Player-Token` | 三題答案 `{"answers": {key: 文字}}`，成功後發禮物號碼 |
| GET | `/api/rooms/<code>/signatures` | — | 大螢幕聖誕卡用的所有簽名筆畫 |

所有 POST 都要帶 Flask-WTF 的 `X-CSRFToken` header（頁面 `<meta name="csrf-token">`）。

---

作者 EMMARK 的其他作品與履歷：[作品集](https://windsjp00171-star.github.io/CLAUDE-DESIGN/)
