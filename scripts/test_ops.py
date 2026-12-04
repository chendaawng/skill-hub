"""Sandbox test for ops: copy / disable / enable / link / delete."""

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from skillhub import ops, scan  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="skillhub-test-"))
a = tmp / "hostA"
b = tmp / "hostB"
a.mkdir()
b.mkdir()

scan.effective_hosts = lambda: [("a", "Host A", a), ("b", "Host B", b)]
ops.DISABLED_DIR = tmp / "disabled"
ops.TRASH_DIR = tmp / "trash"

failures = []


def check(label, cond):
    print(("  ✅ " if cond else "  ❌ ") + label)
    if not cond:
        failures.append(label)


print("1) 创建 skill")
r = ops.create_skill("a", "demo", "一个测试用的 skill")
check("SKILL.md 生成", (a / "demo" / "SKILL.md").exists())
items = scan.scan_all()
check("扫描能读到", any(i["name"] == "demo" for i in items))

print("2) 复制到 Host B")
ops.copy_skill("a:demo", "b")
check("B 有实体文件", (b / "demo" / "SKILL.md").exists())
check("B 是复制不是软链", not (b / "demo").is_symlink())
check("两边都有", len([i for i in scan.scan_all() if i["name"] == "demo"]) == 2)

print("3) 禁用 Host A 的那份")
ops.set_enabled("a:demo", False)
check("A 里没了", not (a / "demo").exists())
check("进了 disabled", (tmp / "disabled" / "a" / "demo" / "SKILL.md").exists())
check("disabled 列表有 1 条", len(ops.disabled_list()) == 1)

print("4) 重新启用")
ops.set_enabled("a:demo", True)
check("A 恢复了", (a / "demo" / "SKILL.md").exists())
check("disabled 清空", len(ops.disabled_list()) == 0)

print("5) 软链模式（改名避免冲突）")
shutil.move(str(b / "demo"), str(b / "demo-linked"))
ops.copy_skill("a:demo", "b", mode="link", overwrite=False)
check("B 出现软链", (b / "demo").is_symlink())
check("软链指向 A", (b / "demo").resolve() == (a / "demo").resolve())

print("6) 详情读取")
d = ops.read_detail("a:demo")
check("返回正文", "demo" in d["text"])
check("文件列表非空", len(d["files"]) >= 1)

print("7) 删除（进回收站）")
ops.delete_skill("a:demo")
check("A 里没了", not (a / "demo").exists())
check("进了 trash", any((tmp / "trash").glob("*a-demo*")))

print("8) 覆盖已有（overwrite）")
(tmp / "src").mkdir()
(tmp / "src" / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
ops.import_from_path(str(tmp / "src"), "a")
check("导入成功", (a / "src" / "SKILL.md").exists())

shutil.rmtree(tmp, ignore_errors=True)
print()
if failures:
    print(f"失败 {len(failures)} 项：{failures}")
    sys.exit(1)
print("全部通过 ✅")
