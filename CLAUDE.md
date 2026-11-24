# Party-game-change-gift（暫名：派對房 PartyRoom）

聖誕交換禮物＋派對破冰遊戲房間。大螢幕（筆電接投影）＋每位玩家用自己的手機瀏覽器加入。
完整規格見 `docs/SPEC.md`，動工前先讀完。

## 工作方式

- 一次只做一個里程碑（見 SPEC「開發里程碑」），做完停下來讓富毅實測，再進下一個。
- 不要提前做 SPEC 裡「MVP 範圍外」的功能。
- 非瑣碎工作以謹慎優先於速度。
- 回覆與文件一律用繁體中文。

## 技術堆疊

- 後端：Python Flask（預計部署 Render）
- 資料庫：Supabase Postgres，所有表開 RLS、不開 anon 政策，只有 Flask 用 service key 讀寫
- 即時同步：Supabase Realtime Broadcast，頻道 `room:{code}`，只廣播 `version`；裝置收到後向 `GET /api/rooms/<code>/state` 取狀態
- 前端：Jinja 模板＋原生 JS；動畫用 GSAP、canvas-confetti

## 硬性規範（違反即為錯誤）

- 禁止在 `db.py` 以外建立 Supabase client。一律 `from db import supabase`。
  - 前端 supabase-js 只在一個 JS 檔初始化，且只用來訂閱廣播頻道。
- 禁止在 route 裡手寫權限檢查。一律用 `routes/decorators.py` 的裝飾器（`@host_required`、`@player_required`）。
- 禁止在多個檔案各自定義權限裝飾器。整個專案只有 `routes/decorators.py` 一份。
- CSRF 只用 Flask-WTF 一套（表單欄位 `csrf_token`／header `X-CSRFToken`），禁止另寫一套。
- 所有遊戲規則與計分都在伺服器端判定，手機只送作答、只負責顯示。
- token（player/host）只存雜湊值。
- 瀏覽器 localStorage 讀寫一律包 try/catch。

## 架構約定

- 三層：派對引擎 / 遊戲模組 / 劇本。
- 每個遊戲模組放在自己的檔案，只對外暴露四個動作：`setup(room)`、`accept(player, input)`、`reveal(prompt)`、`score(prompt)`。
- 劇本是設定檔，列出模組順序與參數（題數、秒數）。
- 階段推進只能由主持人或已到期的倒數觸發；伺服器核對 `phase_data.deadline`，重複呼叫不可跳兩格。每次推進 `version` +1 並廣播。

## 視覺

- 風格：「暖黃燈串下的客廳派對」，聖誕、手作、有材質，動畫要有物理感（彈簧、回彈、拋物線）。
- 禁止：SVG 描邊動畫、純幾何扁平風、管理後台樣板感。
- 寫前端時用 Impeccable 設計 skill 把關。細節見 SPEC「視覺與氛圍風格」。
