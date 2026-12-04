"""題目型遊戲（猜猜這是誰、誰最可能）共用的資料存取。模組本身只放規則。"""
from postgrest.exceptions import APIError

from db import supabase
from engine.rooms import UNIQUE_VIOLATION, RoomError


def get_prompts(room: dict, module: str) -> list[dict]:
    res = (
        supabase.table("prompts")
        .select("*")
        .eq("room_id", room["id"])
        .eq("module", module)
        .order("seq")
        .execute()
    )
    return res.data or []


def get_prompt(prompt_id: str) -> dict | None:
    res = supabase.table("prompts").select("*").eq("id", prompt_id).limit(1).execute()
    return res.data[0] if res.data else None


def insert_prompts(room: dict, module: str, rows: list[dict]) -> list[dict]:
    """寫入題目。若已經有人（例如兩台裝置同時觸發）寫過，沿用既有的題目。"""
    if rows:
        try:
            supabase.table("prompts").insert(rows).execute()
        except APIError as exc:
            if exc.code != UNIQUE_VIOLATION:
                raise
    return get_prompts(room, module)


def set_prompt_status(prompt_id: str, status: str) -> None:
    supabase.table("prompts").update({"status": status}).eq("id", prompt_id).execute()


def responses(prompt_id: str) -> list[dict]:
    res = (
        supabase.table("responses")
        .select("player_id,choice_player_id,created_at")
        .eq("prompt_id", prompt_id)
        .order("created_at")
        .execute()
    )
    return res.data or []


def insert_response(room: dict, prompt: dict, player: dict, choice_player_id: str) -> None:
    try:
        supabase.table("responses").insert(
            {
                "room_id": room["id"],
                "prompt_id": prompt["id"],
                "player_id": player["id"],
                "choice_player_id": choice_player_id,
            }
        ).execute()
    except APIError as exc:
        if exc.code == UNIQUE_VIOLATION:
            raise RoomError("你已經作答過了", 409)
        raise


def eligible_players(players: list[dict]) -> list[dict]:
    """完成入場的玩家才能被選、才能作答。"""
    return [p for p in players if p.get("onboarded_at")]


def vote_counts(rows: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in rows:
        if r.get("choice_player_id"):
            counts[r["choice_player_id"]] = counts.get(r["choice_player_id"], 0) + 1
    return counts
