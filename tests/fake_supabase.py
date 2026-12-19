"""測試用的假 Supabase：只實作 engine/rooms.py 用到的那幾個查詢方法，資料放在記憶體。"""
import copy
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from postgrest.exceptions import APIError

UNIQUE = {
    "responses": [("prompt_id", "player_id")],
    "prompts": [("room_id", "module", "seq")],
    "rooms": [("code",)],
    "players": [("token_hash",)],
    "gifts": [("room_id", "number")],
    "intro_answers": [("player_id", "question_key")],
}


def _now():
    return datetime.now(timezone.utc)


def _defaults(table):
    now = _now()
    base = {"id": str(uuid.uuid4()), "created_at": now.isoformat()}
    if table == "rooms":
        base.update(
            script="christmas", phase="lobby", phase_data={}, version=1,
            expires_at=(now + timedelta(hours=24)).isoformat(),
        )
    if table == "rooms":
        base.update(settings={})
    if table == "players":
        base.update(avatar=None, signature_strokes=None, score=0, last_seen_at=None, onboarded_at=None)
    if table == "prompts":
        base.update(status="pending", context=None, owner_player_id=None, source_answer_id=None)
    if table == "cards":
        base.update(used_at=None)
    if table == "gift_events":
        base.update(data={})
    if table == "gifts":
        base.update(kind="normal", holder_player_id=None, opened=False, times_stolen=0, shielded=False)
    return base


class _Result:
    def __init__(self, data):
        self.data = data


class _Query:
    def __init__(self, db, table):
        self.db, self.table = db, table
        self.op, self.payload, self.filters = "select", None, []
        self.cols, self._order, self._limit = "*", None, None

    def select(self, cols="*"):
        self.op, self.cols = "select", cols
        return self

    def insert(self, payload):
        self.op, self.payload = "insert", payload
        return self

    def update(self, payload):
        self.op, self.payload = "update", payload
        return self

    def upsert(self, payload, on_conflict="", ignore_duplicates=False):
        assert on_conflict == "id" and ignore_duplicates, "目前只模擬「id 重複就略過」的 upsert"
        self.op, self.payload = "upsert_ignore", payload
        return self

    def eq(self, col, val):
        self.filters.append(lambda r: r.get(col) == val)
        return self

    def gt(self, col, val):
        self.filters.append(lambda r: r.get(col) is not None and r[col] > val)
        return self

    def order(self, col, desc=False):
        self._order, self._desc = col, desc
        return self

    def limit(self, n):
        self._limit = n
        return self

    def _match(self):
        return [r for r in self.db.tables.setdefault(self.table, []) if all(f(r) for f in self.filters)]

    def execute(self):
        self.db.calls.append((self.table, self.op))
        if (self.table, self.op) in self.db.fail_once:
            # 模擬 Supabase 連線中途被關掉：這次請求沒有生效
            self.db.fail_once.remove((self.table, self.op))
            raise httpx.RemoteProtocolError("Server disconnected")
        rows = self.db.tables.setdefault(self.table, [])
        if self.op == "upsert_ignore":
            payloads = self.payload if isinstance(self.payload, list) else [self.payload]
            new = []
            for p in payloads:
                if any(r.get("id") == p.get("id") for r in rows):
                    continue
                row = _defaults(self.table)
                row.update(copy.deepcopy(p))
                new.append(row)
            rows.extend(new)
            return _Result(copy.deepcopy(new))
        if self.op == "insert":
            payloads = self.payload if isinstance(self.payload, list) else [self.payload]
            new = []
            for p in payloads:
                row = _defaults(self.table)
                row.update(copy.deepcopy(p))
                for cols in UNIQUE.get(self.table, []):
                    key = tuple(row.get(c) for c in cols)
                    if any(tuple(r.get(c) for c in cols) == key for r in rows + new):
                        # 和 PostgREST 一樣：一次 insert 多筆時，有一筆衝突就整批不寫入
                        raise APIError({"message": "duplicate", "code": "23505", "hint": None, "details": None})
                new.append(row)
            rows.extend(new)
            return _Result(copy.deepcopy(new))
        if self.op == "update":
            hook = self.db.before_update.pop(0) if self.db.before_update else None
            if hook:
                hook()
            matched = self._match()
            for r in matched:
                r.update(copy.deepcopy(self.payload))
            return _Result([copy.deepcopy(r) for r in matched])
        out = self._match()
        if self._order:
            out = sorted(out, key=lambda r: r[self._order], reverse=getattr(self, "_desc", False))
        if self._limit is not None:
            out = out[: self._limit]
        if self.cols != "*":
            keep = [c.strip() for c in self.cols.split(",")]
            out = [{k: r.get(k) for k in keep} for r in out]
        return _Result(copy.deepcopy(out))


class _Rpc:
    def __init__(self, db, name, params):
        self.db, self.name, self.params = db, name, params

    def execute(self):
        if self.name == "add_scores":
            for pid, delta in self.params["p_deltas"].items():
                for p in self.db.tables.get("players", []):
                    if p["id"] == pid:
                        p["score"] += int(delta)
            return _Result(None)
        assert self.name == "bump_room_version"
        for r in self.db.tables["rooms"]:
            if r["id"] == self.params["p_room_id"]:
                r["version"] += 1
                return _Result(r["version"])
        return _Result(None)


class FakeSupabase:
    def __init__(self):
        self.tables = {}
        self.calls = []
        self.before_update = []  # 測試用：在下一次 update 執行前插入動作（模擬同時寫入）
        self.fail_once = []  # 測試用：(表名, 動作) 下一次執行時丟出連線中斷錯誤

    def table(self, name):
        return _Query(self, name)

    def rpc(self, name, params):
        return _Rpc(self, name, params)
