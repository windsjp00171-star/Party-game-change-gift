"""可選的頭像。伺服器只存 key；前端（static/js/view.js）決定怎麼畫，視覺打磨時可整組換掉。"""
AVATARS = (
    "tree", "star", "bell", "gift", "snowman", "reindeer",
    "stocking", "candy", "snowflake", "mitten", "cocoa", "cookie",
)


def is_valid(key: str) -> bool:
    return key in AVATARS
