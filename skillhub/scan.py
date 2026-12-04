"""Scan every host's skills directory and parse SKILL.md front matter."""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

HOME = Path.home()

# 默认宿主：id, 显示名, 目录, 是否可写
DEFAULT_HOSTS = [
    ("dsh", "DeepSeek Harness", HOME / ".dsh/skills"),
    ("claude", "Claude Code", HOME / ".claude/skills"),
    ("codex", "Codex", HOME / ".codex/skills"),
    ("antigravity", "Antigravity", HOME / ".gemini/config/skills"),
    ("cursor", "Cursor", HOME / ".cursor/skills"),
    ("agents", "共享目录", HOME / ".agents/skills"),
]

CONFIG_PATH = HOME / ".skillhub" / "config.json"


def load_config() -> dict:
    """读取 ~/.skillhub/config.json，允许自定义宿主路径。"""
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def effective_hosts() -> list[tuple[str, str, Path]]:
    """合并默认宿主 + 配置文件 + 环境变量。

    config.json 形如：{"hosts": [{"id":"dsh","name":"DSH","path":"/custom/skills"}]}
    环境变量 SKILLHUB_HOSTS 可传同样的 JSON（优先于配置文件）。
    """
    hosts = [(h, n, p) for h, n, p in DEFAULT_HOSTS]
    cfg = {}
    raw_env = os.environ.get("SKILLHUB_HOSTS")
    if raw_env:
        try:
            cfg = {"hosts": json.loads(raw_env)}
        except Exception:
            cfg = {}
    else:
        cfg = load_config()

    for entry in cfg.get("hosts") or []:
        hid = entry.get("id")
        path = entry.get("path")
        if not hid or not path:
            continue
        name = entry.get("name") or hid
        path = Path(os.path.expanduser(path))
        for i, (h, _n, _p) in enumerate(hosts):
            if h == hid:
                hosts[i] = (hid, name, path)
                break
        else:
            hosts.append((hid, name, path))

    # 共享目录固定放最后
    shared = [h for h in hosts if h[0] == "agents"]
    rest = [h for h in hosts if h[0] != "agents"]
    return rest + shared


# 兼容旧代码：默认列表（测试里会被替换）
HOSTS = [(h, n, p, True) for h, n, p in DEFAULT_HOSTS]

REQUIRED = ("name", "description")


def _parse_front_matter(text: str) -> dict:
    """Minimal YAML front-matter reader (handles nested blocks and quotes)."""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    block = text[3:end]
    data: dict = {}
    key = None
    buf: list[str] = []
    for raw in block.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if re.match(r"^[A-Za-z_][\w-]*\s*:", line) and not line.startswith(" "):
            if key:
                data[key] = "\n".join(buf).strip()
            key, _, val = line.partition(":")
            key = key.strip()
            buf = [val.strip()] if val.strip() else []
        elif key and line.startswith(" "):
            buf.append(line.strip())
    if key:
        data[key] = "\n".join(buf).strip()
    for k, v in list(data.items()):
        v = v.strip()
        # YAML 块标量：| 或 > 开头，去掉标记本身
        if v[:1] in ("|", ">"):
            v = v[1:].strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        v = v.replace("\\n", " ")
        v = " ".join(part.strip() for part in v.splitlines()).strip()
        data[k] = v
    return data


def read_skill_md(path: Path) -> tuple[dict, str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return {}, ""
    meta = _parse_front_matter(text)
    body = text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            body = text[end + 4 :]
    return meta, body.strip()


def _entry_info(host: str, host_name: str, path: Path, system: bool = False) -> dict | None:
    skill_md = path / "SKILL.md"
    if not skill_md.exists():
        return None
    meta, body = read_skill_md(skill_md)
    link = path.is_symlink()
    real = path.resolve() if link else path
    try:
        size = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    except Exception:
        size = 0
    try:
        touched = max(skill_md.stat().st_mtime, path.stat().st_mtime)
    except Exception:
        touched = skill_md.stat().st_mtime
    return {
        "id": f"{host}:{path.name}",
        "touched": int(touched * 1000),
        "host": host,
        "hostName": host_name,
        "name": meta.get("name") or path.name,
        "dirName": path.name,
        "description": meta.get("description", ""),
        "invocable": str(meta.get("user-invocable", "")).lower() in ("true", "1", "yes"),
        "path": str(path),
        "realPath": str(real),
        "isLink": link,
        "isSystem": system,
        "bytes": size,
        "mtime": int(skill_md.stat().st_mtime),
        "bodyChars": len(body),
    }


def scan_host(host: str, host_name: str, root: Path) -> list[dict]:
    out: list[dict] = []
    if not root.exists():
        return out
    for entry in sorted(root.iterdir()):
        if entry.name.startswith("."):
            continue
        if not entry.is_dir() and not entry.is_symlink():
            continue
        info = _entry_info(host, host_name, entry)
        if info:
            out.append(info)
            continue
        # system sub-directory (codex .system)
        if entry.is_dir() and entry.name == ".system":
            for sub in sorted(entry.iterdir()):
                if sub.is_dir():
                    si = _entry_info(host, host_name, sub, system=True)
                    if si:
                        out.append(si)
    system_dir = root / ".system"
    if system_dir.exists():
        for sub in sorted(system_dir.iterdir()):
            if sub.is_dir():
                si = _entry_info(host, host_name, sub, system=True)
                if si:
                    out.append(si)
    return out


def scan_all() -> list[dict]:
    seen: set[str] = set()
    result: list[dict] = []
    for host, host_name, root in effective_hosts():
        for item in scan_host(host, host_name, root):
            if item["id"] in seen:
                continue
            seen.add(item["id"])
            result.append(item)
    # 标记同一份实体在多个宿主出现
    by_real: dict[str, list[str]] = {}
    for it in result:
        by_real.setdefault(it["realPath"], []).append(it["host"])
    for it in result:
        it["alsoIn"] = [h for h in by_real[it["realPath"]] if h != it["host"]]
    return result


def hosts_summary() -> list[dict]:
    out = []
    for h, n, p in effective_hosts():
        exists = p.exists()
        out.append({
            "id": h,
            "name": n,
            "path": str(p),
            "exists": exists,
            "writable": os.access(p, os.W_OK) if exists else False,
            "count": len(scan_host(h, n, p)),
        })
    return out


if __name__ == "__main__":
    import sys

    if "--json" in sys.argv:
        print(json.dumps(scan_all(), ensure_ascii=False, indent=1))
    else:
        items = scan_all()
        print(f"共 {len(items)} 个 skill\n")
        for h in hosts_summary():
            print(f"  {h['name']:18s} {h['path']:32s} {h['count']:3d} 个")
        print()
        for it in items[:8]:
            link = " →" if it["isLink"] else "  "
            print(f"  [{it['host']:6s}]{link} {it['name']:32s} {it['description'][:50]}")
