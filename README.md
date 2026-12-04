# Skill Hub

管理同一台机器上**多个 AI 编程助手宿主**的 skill：统一查看、跨宿主复制、启用禁用、以及**看哪些请求命中了哪个 skill**。

![技能页](screenshot-skills.png)

## 支持哪些宿主

| 宿主 | 目录 |
|---|---|
| DeepSeek Harness | `~/.dsh/skills` |
| Claude Code | `~/.claude/skills` |
| Codex | `~/.codex/skills`（含 `.system` 内置） |
| 共享目录 | `~/.agents/skills` |

扫描全部基于 `SKILL.md` + YAML front matter，所以新增宿主只要加一行配置。

## 功能

**技能页**
- 按宿主筛选、按名字/描述搜索
- 卡片显示 名称 / 描述 / 是否软链 / 是否内置 / 在其他宿主也存在的标记
- 详情：完整 SKILL.md 正文 + 文件清单
- **跨宿主复制**：复制实体，或建软链（改一处两边生效）

**命中页**

![命中页](screenshot-hits.png)

- 命中总数、涉及 skill 数、会话数、活跃天数
- 按 skill 排行 + 最近命中明细
- 每条标注 **精确**（宿主有 skill 工具）或 **推测**（靠读取 SKILL.md 判断）

各宿主的判定方式：

| 宿主 | 判定 | 可靠性 |
|---|---|---|
| DSH | `tool/call`，`name == "skill"` | 精确 |
| Claude Code | `tool_use`，`name == "Skill"` | 精确 |
| Codex | 工具调用里读取了 `skills/<name>/SKILL.md` | 推测 |

## 新增 / 导入

- 选宿主 → 填名字和描述 → 直接生成 `SKILL.md` 模板
- 或者填一个本地目录（含 SKILL.md）导入

## 安装

```bash
git clone https://github.com/<you>/skill-hub.git
cd skill-hub
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
./.venv/bin/python app.py
```

打包成 `.app`：

```bash
./scripts/build-app.sh
```

## 安全说明

- 所有数据都在本地，不上传任何内容
- **禁用** = 移到 `~/.skillhub/disabled/`，可一键恢复
- **删除** = 移到 `~/.skillhub/trash/`（带时间戳），不是不可逆删除
- 修改 skill 目录后，**需要在宿主里新开会话**才生效（各家都是启动时加载）

## 已知限制

- Codex 的命中是启发式的，可能漏判（比如它用 `cat` 读文件）
- 只能看到"显式加载"，模型仅参考描述而未加载的不计入
- 会话日志格式是各宿主私有实现，升级后可能需要改适配器

## License

MIT
