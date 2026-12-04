"""Read skill invocations out of each host's session transcripts."""

from __future__ import annotations

import glob
import json
import os
import re
from pathlib import Path

HOME = Path.home()

MAX_FILES = 40          # per host
MAX_BYTES = 12_000_000  # per file


# ---------------- helpers ----------------

def _read_jsonl(path: Path, limit: int = MAX_BYTES, need: str | None = None) -> list[str]:
    """Yield lines cheaply; stop after `limit` bytes. `need` pre-filters lines."""
    out: list[str] = []
    total = 0
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                total += len(line)
                if total > limit:
                    break
                if need and need not in line:
                    continue
                out.append(line)
    except Exception:
        pass
    return out


def _read_zstd_jsonl(path: Path, limit: int = MAX_BYTES, need: str | None = None) -> list[str]:
    try:
        import zstandard as zstd
    except ImportError:
        # 退化到 zstd 命令行
        import shutil
        import subprocess

        exe = shutil.which("zstd")
        if not exe:
            return []
        try:
            raw = subprocess.run([exe, "-dc", str(path)], capture_output=True, timeout=120).stdout[:limit]
        except Exception:
            return []
        out = []
        for line in raw.decode("utf-8", "replace").splitlines():
            if need and need not in line:
                continue
            out.append(line)
        return out

    out: list[str] = []
    total = 0
    try:
        with open(path, "rb") as f:
            with zstd.ZstdDecompressor().stream_reader(f) as r:
                buf = b""
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        if need and need.encode() not in line:
                            continue
                        out.append(line.decode("utf-8", "replace"))
                    if total > limit:
                        break
    except Exception:
        pass
    return out


def _recent(pattern: str, n: int = MAX_FILES) -> list[Path]:
    files = [Path(p) for p in glob.glob(pattern, recursive=True)]
    files.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    return files[:n]




# ---------------- 提到也算命中 ----------------

TAIL_BYTES = 3_000_000  # 只扫最近 3MB，够覆盖最近几轮对话


def _skill_names() -> list[str]:
    """已安装的 skill 名字，从各宿主 skills 目录里取。"""
    from .scan import effective_hosts

    names: set[str] = set()
    for _host, _name, root in effective_hosts():
        try:
            for p in Path(root).iterdir():
                if p.is_dir() and (p / "SKILL.md").exists():
                    names.add(p.name)
        except Exception:
            continue
    return sorted(names, key=len, reverse=True)


def _read_tail_lines(path: Path, max_bytes: int = TAIL_BYTES) -> list[str]:
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            if size > max_bytes:
                f.seek(size - max_bytes)
                f.readline()
            raw = f.read()
        return raw.decode("utf-8", "replace").splitlines()
    except Exception:
        return []


def _mention_pattern(names: list[str]):
    if not names:
        return None
    return re.compile(r"(?<![\w-])(" + "|".join(re.escape(n) for n in names) + r")(?![\w-])")


def _append_mentions(hits: list[dict], paths, host: str, host_name: str, names: list[str], text_of) -> None:
    """从助手消息里抽"提到了某个 skill"，去重到 10 分钟一桶。"""
    pat = _mention_pattern(names)
    if pat is None or not names:
        return
    seen: set[tuple[str, str, int]] = set()
    for path in paths:
        for line in _read_tail_lines(path):
            if "assistant" not in line and "AgentMessage" not in line:
                continue
            try:
                ev = json.loads(line)
            except Exception:
                continue
            text = text_of(ev)
            if not text:
                continue
            ts = _iso_ms(ev.get("timestamp"))
            for m in pat.finditer(text):
                bucket = ts // 600_000
                key = (path.stem[-8:], m.group(1), bucket)
                if key in seen:
                    continue
                seen.add(key)
                hits.append({
                    "host": host,
                    "hostName": host_name,
                    "skill": m.group(1),
                    "time": ts,
                    "session": path.stem[-8:],
                    "event": "提到 skill",
                    "exact": False,
                    "mention": True,
                })


def _claude_text(ev: dict) -> str:
    msg = ev.get("message") or {}
    if msg.get("role") != "assistant":
        return ""
    parts = [b.get("text", "") for b in msg.get("content") or [] if isinstance(b, dict) and b.get("type") == "text"]
    return "\n".join(parts)


def _dsh_text(ev: dict) -> str:
    if ev.get("role") != "assistant":
        return ""
    content = ev.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text", "") for c in content if isinstance(c, dict))
    return ""


def _codex_text(ev: dict) -> str:
    payload = ev.get("payload") or {}
    if ev.get("type") == "response_item":
        if payload.get("type") != "message" or payload.get("role") != "assistant":
            return ""
        parts = [c.get("text", "") for c in payload.get("content") or [] if isinstance(c, dict)]
        return "\n".join(parts)
    if ev.get("type") == "event_msg":
        item = payload.get("item") or {}
        if item.get("type") == "AgentMessage":
            return item.get("text") or ""
    return ""


# ---------------- adapters ----------------

def hits_dsh() -> list[dict]:
    hits = []
    for path in _recent(os.path.expanduser("~/.dsh/sessions/**/*.jsonl.zstd")):
        for line in _read_zstd_jsonl(path, need='"tool/call"'):
            if '"skill"' not in line:
                continue
            try:
                ev = json.loads(line)
            except Exception:
                continue
            if ev.get("type") != "tool/call":
                continue
            data = ev.get("data") or {}
            if data.get("name") != "skill":
                continue
            try:
                args = json.loads(data.get("arguments") or "{}")
            except Exception:
                args = {}
            hits.append({
                "host": "dsh",
                "hostName": "DSH",
                "skill": args.get("name") or "?",
                "time": ev.get("time", 0),
                "session": path.parent.name.replace("session-", "")[:8],
                "event": "调用 skill 工具",
                "exact": True,
            })
    return hits


def hits_claude() -> list[dict]:
    hits = []
    for path in _recent(os.path.expanduser("~/.claude/projects/*/*.jsonl")):
        for line in _read_jsonl(path, need='"Skill"'):
            try:
                ev = json.loads(line)
            except Exception:
                continue
            msg = ev.get("message") or {}
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                if block.get("name") != "Skill":
                    continue
                inp = block.get("input") or {}
                hits.append({
                    "host": "claude",
                    "hostName": "Claude",
                    "skill": inp.get("skill") or inp.get("command") or "?",
                    "time": _iso_ms(ev.get("timestamp")),
                    "session": (ev.get("sessionId") or path.parent.name)[:8],
                    "event": "调用 Skill 工具",
                    "exact": True,
                })
    _append_mentions(hits, _recent(os.path.expanduser("~/.claude/projects/*/*.jsonl")),
                     "claude", "Claude", _skill_names(), _claude_text)
    return hits


def hits_codex() -> list[dict]:
    """Codex 没有 skill 工具：命中 = 工具调用里读取了某个 SKILL.md（启发式）。

    只认 payload.type 为 custom_tool_call / function_call 的记录，
    跳过 session_meta、world_state、compacted 这类"技能清单注入"的噪音。
    """
    hits = []
    pat = re.compile(r"skills/([^/\"'\s]+)/SKILL\.md")
    seen_call: set[str] = set()
    for path in _recent(os.path.expanduser("~/.codex/sessions/**/*.jsonl")):
        for line in _read_jsonl(path, need="SKILL.md"):
            try:
                ev = json.loads(line)
            except Exception:
                continue
            if ev.get("type") != "response_item":
                continue
            payload = ev.get("payload") or {}
            if payload.get("type") not in ("custom_tool_call", "function_call"):
                continue
            call_id = payload.get("call_id") or payload.get("id") or ""
            if call_id and call_id in seen_call:
                continue
            blob = json.dumps(payload, ensure_ascii=False)
            m = pat.search(blob)
            if not m:
                continue
            if call_id:
                seen_call.add(call_id)
            hits.append({
                "host": "codex",
                "hostName": "Codex",
                "skill": m.group(1),
                "time": _iso_ms(ev.get("timestamp")),
                "session": path.stem[-8:],
                "event": "读取 SKILL.md",
                "exact": False,
            })
    # 除了真读文件，助手消息里"提到"也算一次命中
    files = _recent(os.path.expanduser("~/.codex/sessions/**/*.jsonl"))
    _append_mentions(hits, files, "codex", "Codex", _skill_names(), _codex_text)
    return hits


def _iso_ms(s: str | None) -> int:
    if not s:
        return 0
    try:
        import datetime as dt

        return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
    except Exception:
        return 0


def hits_antigravity() -> list[dict]:
    """Antigravity 的会话存在 ~/.gemini/antigravity/conversations（本地暂无数据，未实测）。

    判定方式：记录里出现 skills/<name>/SKILL.md，或名为 skill 的工具调用。
    """
    hits = []
    roots = [
        os.path.expanduser("~/.gemini/antigravity/conversations"),
        os.path.expanduser("~/.gemini/antigravity/brain"),
    ]
    pat = re.compile(r"skills/([^/\"\'\s]+)/SKILL\.md")
    for root in roots:
        if not os.path.isdir(root):
            continue
        for path in _recent(os.path.join(root, "**", "*"), n=MAX_FILES):
            if not path.is_file():
                continue
            if path.suffix not in (".json", ".jsonl", ".txt", ".pb", ""):
                continue
            for line in _read_jsonl(path, need="skill"):
                m = pat.search(line)
                if not m:
                    continue
                hits.append({
                    "host": "antigravity",
                    "hostName": "Antigravity",
                    "skill": m.group(1),
                    "time": 0,
                    "session": path.stem[:8],
                    "event": "读取 SKILL.md",
                    "exact": False,
                })
    return hits


def all_hits(days: int | None = None, host: str | None = None) -> list[dict]:
    hits = hits_dsh() + hits_claude() + hits_codex() + hits_antigravity()
    if host and host != "all":
        hits = [h for h in hits if h["host"] == host]
    if days:
        import time

        cutoff = (time.time() - days * 86400) * 1000
        hits = [h for h in hits if h["time"] >= cutoff]
    hits.sort(key=lambda h: h["time"], reverse=True)
    for h in hits:
        h["timeText"] = _fmt(h["time"])
    return hits


def _fmt(ms: int) -> str:
    import datetime as dt

    if not ms:
        return "时间未知"
    return dt.datetime.fromtimestamp(ms / 1000).strftime("%m-%d %H:%M")


def usage_index(hits: list[dict] | None = None) -> dict:
    """按 skill 名字汇总：最后命中时间、命中次数、出现在哪些宿主。"""
    hs = hits if hits is not None else all_hits()
    idx: dict[str, dict] = {}
    for h in hs:
        name = h.get("skill") or "?"
        e = idx.setdefault(name, {"last": 0, "count": 0, "hosts": set()})
        e["last"] = max(e["last"], h.get("time") or 0)
        e["count"] += 1
        e["hosts"].add(h.get("host") or "?")
    return {
        k: {"last": v["last"], "count": v["count"], "hosts": sorted(v["hosts"])}
        for k, v in idx.items()
    }


def log_window(hits: list[dict] | None = None) -> dict:
    """可查日志的时间范围（用来判断"三个月"这类档位是否可信）。"""
    hs = hits if hits is not None else all_hits()
    times = [h["time"] for h in hs if h.get("time")]
    if not times:
        return {"oldest": 0, "newest": 0, "days": 0}
    oldest, newest = min(times), max(times)
    return {"oldest": oldest, "newest": newest, "days": int((newest - oldest) / 86400000)}


def stats(hits: list[dict]) -> dict:
    from collections import Counter

    return {
        "total": len(hits),
        "sessions": len({(h["host"], h["session"]) for h in hits}),
        "bySkill": dict(Counter(h["skill"] for h in hits).most_common(20)),
        "byHost": dict(Counter(h["hostName"] for h in hits)),
        "byDay": dict(Counter(_day(h["time"]) for h in hits if h["time"]).most_common(14)),
    }


def _day(ms: int) -> str:
    import datetime as dt

    return dt.datetime.fromtimestamp(ms / 1000).strftime("%m-%d")


if __name__ == "__main__":
    hs = all_hits()
    print(f"命中 {len(hs)} 条")
    for h in hs[:10]:
        mark = "精确" if h["exact"] else "推测"
        print(f"  [{h['hostName']:6s}] {mark}  {h['skill']:28s} {h['session']}")
    s = stats(hs)
    print("\n按宿主:", s["byHost"])
    print("Top skills:", list(s["bySkill"].items())[:5])
