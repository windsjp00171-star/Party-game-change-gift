# 派對房 PartyRoom（暫名）

聖誕交換禮物＋派對破冰遊戲房間。規格見 [`docs/SPEC.md`](docs/SPEC.md)，開發規範見 [`CLAUDE.md`](CLAUDE.md)。

目前進度：
- **里程碑 1：骨架與同步**：開房、加入、主持人推進、即時同步與斷線重連。
- **里程碑 2：入場簽名**：開房選交換模式 → 玩家選頭像、手寫簽名、匿名回答 3 題、拿到禮物號碼；大螢幕聖誕卡照原速重播簽名。

- **「現在要做什麼」提示條**：三種畫面最上方都會寫出此刻誰該做什麼，依身分給不同的話，有倒數就一起顯示。

可以直接改文字、不用動程式的設定檔：
- `content/intro_questions.json`：入場三題題庫（草稿）
- `content/instructions.json`：提示條的說法（草稿）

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
2. 後台 **SQL Editor** → 貼上 `supabase/migrations/0001_init.sql` 全部內容 → **Run**。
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

## API

| 方法 | 路徑 | 權限 | 說明 |
| --- | --- | --- | --- |
| POST | `/api/rooms` | — | 開房，body 可帶 `gift_mode`；回 `code`、`host_token`（只出現這一次） |
| GET | `/api/rooms/<code>/state` | 可帶 `X-Player-Token` | 完整狀態；帶 token 時多一個 `me` |
| GET | `/api/rooms/<code>/version` | — | 只回版本號，給輪詢用 |
| POST | `/api/rooms/<code>/players` | — | 加入，回 `player_token` |
| POST | `/api/rooms/<code>/advance` | `X-Host-Token` | 推進一格，body `{"expected_index": n}`；重複呼叫不會跳兩格 |
| POST | `/api/rooms/<code>/me/avatar` | `X-Player-Token` | 選頭像 `{"avatar": "tree"}` |
| POST | `/api/rooms/<code>/me/signature` | `X-Player-Token` | 簽名筆畫 `{"strokes": [[[x, y, t], …], …]}`（座標 0～1、t 毫秒） |
| POST | `/api/rooms/<code>/me/answers` | `X-Player-Token` | 三題答案 `{"answers": {key: 文字}}`，成功後發禮物號碼 |
| GET | `/api/rooms/<code>/signatures` | — | 大螢幕聖誕卡用的所有簽名筆畫 |

所有 POST 都要帶 Flask-WTF 的 `X-CSRFToken` header（頁面 `<meta name="csrf-token">`）。

---

作者 EMMARK 的其他作品與履歷：[作品集](https://windsjp00171-star.github.io/CLAUDE-DESIGN/)
