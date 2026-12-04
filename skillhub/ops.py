"""Filesystem operations: copy between hosts, enable/disable, delete, create."""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

from . import scan

DISABLED_DIR = Path.home() / ".skillhub" / "disabled"
TRASH_DIR = Path.home() / ".skillhub" / "trash"

TEMPLATE = """---
name: {name}
description: {description}
user-invocable: true
---

# {title}

在这里写这个 skill 的用法：什么时候触发、步骤、注意事项。

## 什么时候用

- 

## 怎么做

1. 

## 注意

- 
"""


def host_root(host: str) -> Path:
    for h, _n, p in scan.effective_hosts():
        if h == host:
            return p
    raise KeyError(f"未知宿主：{host}")


def _check_writable(path: Path) -> None:
    """目录不存在或不可写时给出可操作的提示。"""
    if not path.exists():
        raise PermissionError(f"目录不存在：{path}")
    if not os.access(path, os.W_OK):
        raise PermissionError(
            f"没有写权限：{path}\n"
            f"可能原因：目录属于其他用户、被系统保护，或在公司策略下只读。\n"
            f"处理：用有权限的账号运行，或给它 chmod u+w，或改用「共享目录」宿主。"
        )


def _find(skill_id: str) -> dict:
    for item in scan.scan_all():
        if item["id"] == skill_id:
            return item
    raise KeyError(f"找不到 skill：{skill_id}")


def _unique_dest(root: Path, dir_name: str) -> Path:
    dest = root / dir_name
    if not dest.exists():
        return dest
    raise FileExistsError(f"目标已存在：{dest}")


def copy_skill(skill_id: str, target_host: str, mode: str = "copy", overwrite: bool = False) -> dict:
    """把一个 skill 复制/软链到另一个宿主目录。

    mode: copy（复制实体）| link（软链到原位置，改一处两边生效）
    """
    src = _find(skill_id)
    root = host_root(target_host)
    _check_writable(root)
    dest = root / src["dirName"]

    if dest.exists() or dest.is_symlink():
        if not overwrite:
            raise FileExistsError(f"目标已存在：{dest}（可勾选覆盖）")
        if dest.is_symlink() or dest.is_file():
            dest.unlink()
        else:
            shutil.rmtree(dest)

    if mode == "link":
        os.symlink(src["realPath"], dest)
    else:
        shutil.copytree(src["path"], dest, symlinks=False, dirs_exist_ok=True)

    return {"ok": True, "dest": str(dest), "mode": mode}


def set_enabled(skill_id: str, enabled: bool) -> dict:
    """禁用 = 移出宿主目录到 ~/.skillhub/disabled；启用 = 移回去。"""
    if enabled:
        # 被禁用的条目已经不在宿主目录里，从 disabled 列表里找
        entry = next((d for d in disabled_list() if d["id"] == skill_id), None)
        if entry is None:
            raise KeyError(f"禁用列表里没有：{skill_id}")
        stash = Path(entry["stash"])
        src = host_root(entry["host"]) / entry["dirName"]
        _check_writable(src.parent)
        if src.exists() or src.is_symlink():
            raise FileExistsError(f"目标位置已被占用：{src}")
        shutil.move(str(stash), str(src))
        return {"ok": True, "path": str(src)}

    item = _find(skill_id)
    src = Path(item["path"])
    _check_writable(src.parent)
    _check_writable(DISABLED_DIR if DISABLED_DIR.exists() else DISABLED_DIR.parent)
    stash = DISABLED_DIR / item["host"] / item["dirName"]
    if not src.exists() and not src.is_symlink():
        raise FileNotFoundError(f"找不到：{src}")
    stash.parent.mkdir(parents=True, exist_ok=True)
    if stash.exists():
        raise FileExistsError(f"已存在同名禁用项：{stash}")
    shutil.move(str(src), str(stash))
    return {"ok": True, "stash": str(stash)}


def disabled_list() -> list[dict]:
    out = []
    if not DISABLED_DIR.exists():
        return out
    for host_dir in sorted(DISABLED_DIR.iterdir()):
        if not host_dir.is_dir():
            continue
        for d in sorted(host_dir.iterdir()):
            md = d / "SKILL.md"
            if not md.exists():
                continue
            meta, _ = scan.read_skill_md(md)
            out.append({
                "id": f"{host_dir.name}:{d.name}",
                "host": host_dir.name,
                "name": meta.get("name") or d.name,
                "dirName": d.name,
                "description": meta.get("description", ""),
                "stash": str(d),
            })
    return out


def delete_skill(skill_id: str) -> dict:
    """移到回收站（~/.skillhub/trash/<时间戳>），不做不可逆删除。"""
    item = _find(skill_id)
    src = Path(item["path"])
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = TRASH_DIR / f"{stamp}-{item['host']}-{item['dirName']}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))
    return {"ok": True, "trash": str(dest)}


def delete_many(skill_ids: list[str]) -> dict:
    """批量移到回收站。返回成功/失败明细，不中断其它项。"""
    ok, failed = [], []
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for sid in skill_ids:
        try:
            item = _find(sid)
            src = Path(item["path"])
            # 软链只删链接本身，不动源目录
            dest = TRASH_DIR / f"{stamp}-{item['host']}-{item['dirName']}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            if src.is_symlink():
                src.unlink()
                ok.append({"id": sid, "unlinked": True})
            else:
                shutil.move(str(src), str(dest))
                ok.append({"id": sid, "trash": str(dest)})
        except Exception as e:  # noqa: BLE001
            failed.append({"id": sid, "error": str(e)})
    return {"ok": len(failed) == 0, "deleted": ok, "failed": failed}


def create_skill(host: str, name: str, description: str, body: str | None = None) -> dict:
    if not name or "/" in name or name.startswith("."):
        raise ValueError("名字不合法")
    root = host_root(host)
    _check_writable(root)
    dest = root / name
    if dest.exists():
        raise FileExistsError(f"已存在：{dest}")
    dest.mkdir(parents=True)
    text = (TEMPLATE.format(name=name, description=description or "（待补充）", title=name)
            if body is None else body)
    (dest / "SKILL.md").write_text(text, encoding="utf-8")
    return {"ok": True, "path": str(dest)}


def read_detail(skill_id: str) -> dict:
    item = _find(skill_id)
    md = Path(item["path"]) / "SKILL.md"
    text = md.read_text(encoding="utf-8", errors="replace") if md.exists() else ""
    files = []
    try:
        for p in sorted(Path(item["path"]).rglob("*")):
            if p.is_file():
                files.append({"name": str(p.relative_to(item["path"])), "bytes": p.stat().st_size})
    except Exception:
        pass
    return {"item": item, "text": text, "files": files[:200]}


def import_from_path(src_path: str, target_host: str, mode: str = "copy") -> dict:
    src = Path(src_path).expanduser()
    if not (src / "SKILL.md").exists():
        raise FileNotFoundError(f"{src} 下没有 SKILL.md")
    root = host_root(target_host)
    _check_writable(root)
    dest = _unique_dest(root, src.name)
    if mode == "link":
        os.symlink(str(src.resolve()), dest)
    else:
        shutil.copytree(src, dest, symlinks=False, dirs_exist_ok=True)
    return {"ok": True, "dest": str(dest)}


if __name__ == "__main__":
    print(json.dumps({"hosts": [{"id": h, "name": n, "path": str(p)} for h, n, p, _ in scan.HOSTS]},
                     ensure_ascii=False, indent=1))
    print("disabled:", len(disabled_list()))
