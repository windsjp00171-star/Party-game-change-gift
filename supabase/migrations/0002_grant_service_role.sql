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
