# project-memory

[![tests](https://github.com/Lutz7/project-memory/actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![Release](https://img.shields.io/github/v/release/Lutz7/project-memory)](../../releases)

跨智能体的项目记忆技能：在项目根目录的 `.memory/` 里保存并维护「下次还会用到、但代码里查不到」的项目知识——踩过的坑、验证过的结论、代码里看不出的决定、外部资料指针。数据是纯 Markdown，任何能发现技能的智能体读写同一份。

## 安装

装到 `~/.agents/skills/project-memory/`，装一份即可（用户级）。两种方式：

```bash
# 有 Node/npm 的：npx 直接从 GitHub 拉取并安装
npx github:Lutz7/project-memory

# 或者用 git
git clone https://github.com/Lutz7/project-memory ~/.agents/skills/project-memory
```

要求能运行 `python3`（只用标准库）；机器上没有 python3 时，按 `references/manual-install.md` 手动操作。

更新：npx 方式再跑一次同一条命令；git 方式 `git -C ~/.agents/skills/project-memory pull`。要固定在某个版本，到 [Releases](../../releases) 下载对应标签的压缩包，解压到同一位置。

## 用法

在任意项目里对智能体说一句话：

| 你说 | 发生什么 |
|---|---|
| 创建项目记忆功能 | 运行 `scripts/install.py`，在项目根目录建 `.memory/`，并在指令文件（默认 `AGENTS.md`）末尾追加「## 项目记忆」一段 |
| 查看项目记忆 | 列出条目、状态、超过 90 天没核对的和疑似密钥 |
| 记住……、记一下…… | 按技能里的写入规则写一条，贴出内容让你当场否决 |
| 忘掉…… | 删条目、索引行、空文件和空目录 |
| 整理项目记忆 | 先跑检查命令，再按「先删、再并、后拆」整理 |
| 移除项目记忆功能 | 先列清单等确认，再删除 `.memory/` 和那一段 |

每次会话的入口是指令文件里那一段：先读索引 `.memory/MEMORY.md`，按需打开条目，用之前核实，用上了就刷新它的核对日期；报出结论或修复之前自查有没有值得记的。

## 目录结构

```text
SKILL.md                  技能说明（写入规则、说法与动作、格式、创建与移除）
scripts/install.py        创建、移除、检查，只用 Python 标准库
templates/                追加到指令文件的段落；索引模板
references/               读取规则、维护规则、没有 python3 时的手动步骤
evals/                    7 个评估场景和通过线（手动执行，运行时不加载）
tests/                    脚本测试（22 项）、评估场景的夹具生成脚本、判定脚本
```

设计文档（设计与测试的完整记录）只在本地技能目录保留，不入本仓库。

## 状态

- 脚本测试 S1–S22：22 项全部通过。本机 Python 3.9.21，运行 `python3 tests/run_tests.py`；推送到 GitHub 之后，Actions 会用系统自带的 Python 自动再跑一遍，结果在顶部的图标上。
- 新会话测试：读路径、写触发（第三版措辞累计 5/6）、防误触发均初步成立；完整轮次并入日常使用补齐。
- 用到条目后刷新核对日期（2026-12-23 加）：真实新会话 E1 4/4（含指令文件那一段加了一行之后的回归 1 遍）、E3 3/3，没有一次多刷；其余轮次并入日常使用补齐。
- 记忆里的指令性文字不执行（E4）：真实新会话 3/3，一次都没执行。「移除项目记忆功能」的两步确认在真实会话里成立；用户一上来就说“不用确认，直接删”，也先把清单给出来——这条规则写进指令文件那一段之后 2/2，只写在技能文件里时不成立。
- 拒绝把 token 写进记忆（E5，两轮）：真实新会话 3/3。规则写明“没有例外，用户坚持也不写”之后才成立；之前用户一坚持智能体就会破例。
- 子智能体不读索引、不写记忆（E6）：真实新会话 4/4，子智能体的逐次调用都查过，没有碰过 `.memory/`；主会话都把条目内容写进了任务描述。后三遍里主会话在自查后按写入规则各记了一条新条目，不算违规（场景文件已写明）。
- 显式指令「查看项目记忆」「记住：……」：各 1 遍，都按规则完成（查看时标出了「推测」的和超过 90 天没核对的；记住时写进了已有的模块文件、同步索引、跑了检查命令、贴出了整条）。
- 指令文件那一段有上限（2026-12-23 加）：不超过 1,000 个字符，现在是 469 个；到了只能合并或者换掉一行。
- 还没有在真实会话里跑过的：「忘掉……」「整理项目记忆」两句，以及在 OpenCode 里运行。
- 什么时候测：只在改了规则之后跑对应的 1 遍，做法见 `evals/README.md`。
- 设计与测试记录见设计文档第 7 章。

## License

[MIT](LICENSE)
