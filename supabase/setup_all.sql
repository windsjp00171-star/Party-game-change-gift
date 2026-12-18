-- 派對房：新 Supabase 專案一次建好（0001 + 0002 合併）。整段貼到 SQL Editor 按 Run。改 migrations 時記得同步這個檔案。
-- 派對房 MVP 資料表（依 docs/SPEC.md「資料表設計」）
--
-- 安全模型：
-- - 每張表都開 RLS，且不建立任何政策 → anon / authenticated 角色完全讀寫不到。
-- - 另外撤銷 anon / authenticated 的表格與函式權限，雙重保險。
-- - 只有 Flask 用 service key（service_role，會繞過 RLS）讀寫。
-- - 所有資料掛在 rooms 底下，刪房間就連帶刪除（on delete cascade）。
--
-- 套用方式：Supabase 後台 → SQL Editor → 貼上整份 → Run。

create extension if not exists pgcrypto;  -- gen_random_uuid()

-- ---------- rooms：一場派對 ----------
create table public.rooms (
  id              uuid primary key default gen_random_uuid(),
  code            text not null unique check (code ~ '^[A-HJ-NP-Z2-9]{6}$'),  -- 6 碼，不含 0/O/1/I
  host_token_hash text not null,
  script          text not null default 'christmas',
  phase           text not null default 'lobby'
                  check (phase in ('lobby','guess_who','most_likely','leaderboard',
                                   'deal_cards','gift_battle','awards','ended')),
  phase_data      jsonb not null default '{}'::jsonb,  -- idx（劇本中的階段序號）、step、deadline 等
  settings        jsonb not null default '{}'::jsonb,  -- 開房時的選擇，例如 gift_mode
  version         bigint not null default 1,
  created_at      timestamptz not null default now(),
  expires_at      timestamptz not null default now() + interval '24 hours'
);
create index rooms_expires_at_idx on public.rooms (expires_at);

-- ---------- players：玩家 ----------
create table public.players (
  id                uuid primary key default gen_random_uuid(),
  room_id           uuid not null references public.rooms(id) on delete cascade,
  nickname          text not null check (char_length(nickname) between 1 and 20),
  avatar            text,
  signature_strokes jsonb,
  token_hash        text not null unique,
  score             integer not null default 0,
  last_seen_at      timestamptz,
  onboarded_at      timestamptz,  -- 完成入場流程（頭像、簽名、三題、拿到禮物號碼）的時間
  created_at        timestamptz not null default now()
);
create index players_room_id_idx on public.players (room_id, created_at);

-- ---------- intro_answers：入場匿名三題 ----------
create table public.intro_answers (
  id           uuid primary key default gen_random_uuid(),
  room_id      uuid not null references public.rooms(id) on delete cascade,
  player_id    uuid not null references public.players(id) on delete cascade,
  question_key text not null,
  answer       text not null,
  created_at   timestamptz not null default now(),
  unique (player_id, question_key)
);
create index intro_answers_room_id_idx on public.intro_answers (room_id);

-- ---------- prompts：遊戲題目 ----------
create table public.prompts (
  id               uuid primary key default gen_random_uuid(),
  room_id          uuid not null references public.rooms(id) on delete cascade,
  module           text not null check (module in ('guess_who','most_likely','awards')),
  text             text not null,
  context          text,  -- 題目的補充說明，例如猜猜這是誰的原題目「我小時候最丟臉的事」
  owner_player_id  uuid references public.players(id) on delete set null,  -- 題目擁有者（答案作者），這題不能作答
  source_answer_id uuid references public.intro_answers(id) on delete set null,
  seq              integer not null,
  status           text not null default 'pending' check (status in ('pending','asking','revealed')),
  created_at       timestamptz not null default now(),
  unique (room_id, module, seq)
);

-- ---------- responses：作答與投票 ----------
create table public.responses (
  id               uuid primary key default gen_random_uuid(),
  room_id          uuid not null references public.rooms(id) on delete cascade,
  prompt_id        uuid not null references public.prompts(id) on delete cascade,
  player_id        uuid not null references public.players(id) on delete cascade,
  choice_player_id uuid references public.players(id) on delete set null,
  created_at       timestamptz not null default now(),
  unique (prompt_id, player_id)  -- 防重複作答
);
create index responses_prompt_id_idx on public.responses (prompt_id);

-- ---------- gifts：現場的實體禮物 ----------
create table public.gifts (
  id               uuid primary key default gen_random_uuid(),
  room_id          uuid not null references public.rooms(id) on delete cascade,
  number           integer not null,
  kind             text not null default 'normal' check (kind in ('normal','heaven','hell')),  -- 天堂地獄模式用
  giver_player_id  uuid references public.players(id) on delete set null,
  holder_player_id uuid references public.players(id) on delete set null,
  opened           boolean not null default false,
  times_stolen     integer not null default 0,
  shielded         boolean not null default false,
  created_at       timestamptz not null default now(),
  unique (room_id, number)
);

-- ---------- cards：道具卡 ----------
-- steal 搶奪、shield 保護、swap 交換、push 塞給你（天堂地獄分輪版的地獄回合）
create table public.cards (
  id         uuid primary key default gen_random_uuid(),
  room_id    uuid not null references public.rooms(id) on delete cascade,
  player_id  uuid not null references public.players(id) on delete cascade,
  kind       text not null check (kind in ('steal','shield','swap','push')),
  used_at    timestamptz,
  created_at timestamptz not null default now()
);
create index cards_player_id_idx on public.cards (player_id);

-- ---------- gift_events：交換過程紀錄（只新增、不修改） ----------
create table public.gift_events (
  id               uuid primary key default gen_random_uuid(),
  room_id          uuid not null references public.rooms(id) on delete cascade,
  kind             text not null,
  actor_player_id  uuid references public.players(id) on delete set null,
  gift_id          uuid references public.gifts(id) on delete set null,
  target_player_id uuid references public.players(id) on delete set null,
  data             jsonb not null default '{}'::jsonb,  -- 細節：用的卡、牽涉的禮物號碼；撤回時 {"undoes": 事件 id}
  created_at       timestamptz not null default now()
);
create index gift_events_room_id_idx on public.gift_events (room_id, created_at);

-- ---------- 原子地把房間 version +1（有人加入等「不換階段」的寫入用） ----------
create or replace function public.bump_room_version(p_room_id uuid)
returns bigint
language sql
set search_path = public
as $$
  update public.rooms set version = version + 1 where id = p_room_id returning version;
$$;

-- ---------- 一次替多位玩家加分（揭曉時用），避免讀出再寫回的競爭 ----------
-- p_deltas：{"<player_id>": 分數變化, ...}
create or replace function public.add_scores(p_deltas jsonb)
returns void
language sql
set search_path = public
as $$
  update public.players p
     set score = p.score + (d.value)::integer
    from jsonb_each_text(p_deltas) d
   where p.id = (d.key)::uuid;
$$;

-- ---------- RLS：全部開啟，不建立任何政策 ----------
alter table public.rooms         enable row level security;
alter table public.players       enable row level security;
alter table public.intro_answers enable row level security;
alter table public.prompts       enable row level security;
alter table public.responses     enable row level security;
alter table public.gifts         enable row level security;
alter table public.cards         enable row level security;
alter table public.gift_events   enable row level security;

-- ---------- 撤銷前端角色的權限（雙重保險） ----------
revoke all on public.rooms, public.players, public.intro_answers, public.prompts,
              public.responses, public.gifts, public.cards, public.gift_events
  from anon, authenticated;

revoke all on function public.bump_room_version(uuid) from public, anon, authenticated;
grant execute on function public.bump_room_version(uuid) to service_role;
revoke all on function public.add_scores(jsonb) from public, anon, authenticated;
grant execute on function public.add_scores(jsonb) to service_role;

-- 讓伺服器端（service_role）能讀寫資料表。
--
-- 新版 Supabase 專案不會再自動把 public schema 的資料表權限給 service_role，
-- 只跑 0001 的話，Flask 會遇到「permission denied for table rooms」。
-- 前端角色（anon / authenticated）依然沒有任何權限，RLS 也維持開啟、不建政策。
--
-- 套用方式：Supabase 後台 → SQL Editor → 貼上整份 → Run。重複執行也沒關係。

grant usage on schema public to service_role;

grant select, insert, update, delete
  on public.rooms, public.players, public.intro_answers, public.prompts,
     public.responses, public.gifts, public.cards, public.gift_events
  to service_role;

grant execute on function public.bump_room_version(uuid) to service_role;
grant execute on function public.add_scores(jsonb) to service_role;
