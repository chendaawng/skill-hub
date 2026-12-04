# Skill Hub

管理同一台机器上**多个 AI 编程助手宿主**的 skill：统一查看、跨宿主复制、启用禁用、以及**看哪些请求命中了哪个 skill**。

![技能页](screenshot-skills.png)

## 下载（macOS · Apple Silicon）

不想配环境的话，直接下打包好的 App：

**[⬇︎ 下载 Skill-Hub-0.1.0-arm64.zip](https://github.com/chendaawng/skill-hub/releases/latest)**

```
1. 解压 zip
2. 把 Skill Hub.app 拖进「应用程序」
3. 右键点 App → 打开 → 在弹窗里再点「打开」
```

**为什么第 3 步要右键**：这个包没有做 Apple 公证，双击会被系统拦一次。右键打开一次之后就不会再问。

也可以用终端一次性解除限制：

```bash
xattr -d com.apple.quarantine "/Applications/Skill Hub.app"
```

**适用范围**

| 机型 | 怎么装 |
|---|---|
| Apple Silicon（M1/M2/M3/M4） | ✅ 直接下载 |
| Intel Mac | 目前没有预编译包，用下面的[源码安装](#源码安装) |
| Windows / Linux | 源码安装（界面用 pywebview，理论上可跑，未测试） |

要求 macOS 12 及以上。App 自带 Python 运行时，**不需要**预装任何依赖。

## 支持哪些宿主

| 宿主 | 目录 |
|---|---|
| DeepSeek Harness | `~/.dsh/skills` |
| Claude Code | `~/.claude/skills` |
| Codex | `~/.codex/skills`（含 `.system` 内置） |
| 共享目录 | `~/.agents/skills` |
| Antigravity | `~/.gemini/config/skills` |
| Cursor | `~/.cursor/skills` |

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
| Antigravity | 会话记录里读取了 SKILL.md（本地无会话数据，**未实测**） | 推测 |

命中页会跟随左侧选中的宿主过滤：选「全部」看所有，选某个宿主只看它。

## 新增 / 导入

- 选宿主 → 填名字和描述 → 直接生成 `SKILL.md` 模板
- 或者填一个本地目录（含 SKILL.md）导入

## 通用性与权限

**路径是相对的**：所有宿主目录都从 `$HOME` 推导（`~/.dsh/skills` 等），换台机器、换个用户名都能用。

**宿主不存在就跳过**：没装 Claude Code 就没有 `~/.claude/skills`，侧边栏会标「未安装」，不影响其它宿主。

**自定义路径**：`~/.skillhub/config.json`

```json
{
  "hosts": [
    { "id": "dsh", "name": "DSH（备用）", "path": "/opt/skills/dsh" },
    { "id": "team", "name": "团队共享", "path": "/Volumes/share/skills" }
  ]
}
```

也可以用环境变量临时覆盖：`SKILLHUB_HOSTS='[{"id":"team","path":"/tmp/skills"}]'`

### 权限

| 操作 | 需要什么 | 没有会怎样 |
|---|---|---|
| 扫描 / 查看 / 命中 | 目录**可读** | 该宿主显示 0 个 |
| 复制 / 禁用 / 删除 / 新建 | 目录**可写** | 侧边栏标「只读」，按钮置灰，错误提示告诉你怎么修 |

- 读 `~/.claude`、`~/.codex` 这类 dotfiles **不需要** macOS 的完全磁盘访问或任何 TCC 授权（它们不在受保护目录列表里）。
- 如果目录属于 root 或公司策略锁定：用有权限的账号运行，或 `chmod u+w`，或改用「共享目录」宿主。
- 写失败时的提示会直接说明原因和处理方式，不会静默失败。

## 源码安装

```bash
git clone https://github.com/chendaawng/skill-hub.git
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
