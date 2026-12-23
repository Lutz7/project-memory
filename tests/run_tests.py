#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""project-memory 的脚本测试，共 22 个场景（S1-S22）：创建、移除、检查和各种边界。

只在临时目录里操作，不触碰任何真实项目。
用法：python3 tests/run_tests.py [install.py 的路径]
不传路径时，用本仓库 scripts/install.py。
"""

import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
INSTALL = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "scripts", "install.py"))
SKILL_ROOT = os.path.dirname(os.path.dirname(INSTALL))
SECTION = open(os.path.join(SKILL_ROOT, "templates", "agents_section.md"), "rb").read()
INDEX = open(os.path.join(SKILL_ROOT, "templates", "MEMORY.md"), "rb").read()

RESULTS = []


class Skip(Exception):
    # 这一场景在当前机器上不成立，跳过
    pass


def run(*args, cwd=None):
    env = dict(os.environ, LC_ALL="C", LANG="C")
    proc = subprocess.run([sys.executable, INSTALL] + list(args), cwd=cwd,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")


def write(path, data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


def read(path):
    with open(path, "rb") as handle:
        return handle.read()


def listing(root):
    found = []
    for base, dirs, files in os.walk(root):
        for name in files:
            found.append(os.path.relpath(os.path.join(base, name), root))
    return sorted(found)


def test(number, title):
    def decorate(function):
        def wrapper():
            root = tempfile.mkdtemp(prefix="pm-s%d-" % number)
            try:
                function(os.path.join(root, "proj"))
                RESULTS.append((number, title, "通过", ""))
            except AssertionError as error:
                RESULTS.append((number, title, "失败", str(error) or "断言不成立"))
            except Skip as reason:
                RESULTS.append((number, title, "跳过", str(reason)))
            except Exception as error:  # noqa: BLE001
                RESULTS.append((number, title, "出错", "%s: %s" % (type(error).__name__, error)))
            finally:
                shutil.rmtree(root, ignore_errors=True)
        wrapper.__name__ = "s%d" % number
        return wrapper
    return decorate


def project(function):
    def wrapper():
        function()
    return wrapper


def new_project(path):
    os.makedirs(path)
    return path


# ---------- S1–S3 ----------

@test(1, "空项目首次创建")
def s1(proj):
    new_project(proj)
    code, out, _ = run("--project", proj)
    assert code == 0, out
    assert read(os.path.join(proj, ".memory", "MEMORY.md")) == INDEX, "索引不等于模板"
    assert read(os.path.join(proj, "AGENTS.md")) == SECTION, "指令文件不等于段落模板"
    assert "提示" not in out, "不应打印任何提示：" + out
    assert "新建  .memory/MEMORY.md" in out and "新建  AGENTS.md" in out, out


@test(2, "重复创建")
def s2(proj):
    new_project(proj)
    run("--project", proj)
    before = {name: read(os.path.join(proj, name)) for name in listing(proj)}
    code, out, _ = run("--project", proj)
    assert code == 0, out
    after = {name: read(os.path.join(proj, name)) for name in listing(proj)}
    assert before == after, "文件字节变了"
    assert out.count("跳过") == 2, out
    assert "提示" not in out, "又打印了提示：" + out


@test(3, "--dry-run")
def s3(proj):
    new_project(proj)
    code, out, _ = run("--project", proj, "--dry-run")
    assert code == 0, out
    assert out.strip(), "什么都没打印"
    for line in out.strip().splitlines():
        assert line.startswith("空跑"), "没有空跑前缀：" + line
    assert listing(proj) == [], "空跑却写了文件"


# ---------- S4–S7 ----------

@test(4, "指令文件已存在，末尾没有换行")
def s4(proj):
    new_project(proj)
    original = b"# Shop\n\nrun tests with make"
    write(os.path.join(proj, "AGENTS.md"), original)
    code, out, _ = run("--project", proj)
    assert code == 0, out
    assert "追加  AGENTS.md" in out, out
    result = read(os.path.join(proj, "AGENTS.md"))
    assert result.startswith(original), "原有内容被动了"
    assert result.endswith(SECTION), "段落没有接在末尾"
    # 移除后原有内容还在，只多了一个结尾换行（原文件没有以换行结尾）
    run("--project", proj, "--remove", "--yes")
    assert read(os.path.join(proj, "AGENTS.md")) == original + b"\n"


@test(5, "指令文件是 CRLF 换行")
def s5(proj):
    new_project(proj)
    write(os.path.join(proj, "AGENTS.md"), "# Shop\r\n\r\nnotes\r\n")
    code, out, _ = run("--project", proj)
    assert code == 0, out
    result = read(os.path.join(proj, "AGENTS.md"))
    assert result.count(b"\n") == result.count(b"\r\n"), "混入了单独的 LF"
    assert result.startswith(b"# Shop\r\n\r\nnotes\r\n"), "原有内容被动了"
    before = result
    run("--project", proj, "--remove", "--yes")
    assert read(os.path.join(proj, "AGENTS.md")) == b"# Shop\r\n\r\nnotes\r\n", "CRLF 文件没有原样恢复"
    assert before != b""


@test(6, "已有那一段（标题带分隔符）")
def s6(proj):
    new_project(proj)
    for heading in ("## 项目记忆 （旧）", "## 项目记忆：说明", "## 项目记忆—备注", "## 项目记忆(English)"):
        write(os.path.join(proj, "AGENTS.md"), "# Shop\n\n" + heading + "\n\n自己写的内容\n")
        before = read(os.path.join(proj, "AGENTS.md"))
        code, out, _ = run("--project", proj)
        assert code == 0, out
        assert "跳过  AGENTS.md" in out, heading + " 没有被认出来：" + out
        assert read(os.path.join(proj, "AGENTS.md")) == before, heading + "：文件字节变了"
        shutil.rmtree(os.path.join(proj, ".memory"))


@test(7, "指定别的指令文件")
def s7(proj):
    new_project(proj)
    code, out, _ = run("--project", proj, "--instructions", "CLAUDE.md")
    assert code == 0, out
    assert os.path.exists(os.path.join(proj, "CLAUDE.md")), "没有新建指定的文件"
    assert not os.path.exists(os.path.join(proj, "AGENTS.md")), "建了 AGENTS.md"


# ---------- S8–S12 ----------

def seed_memory(proj):
    run("--project", proj)
    write(os.path.join(proj, ".memory", "pitfalls", "general.md"),
          "### 先构建再测\n\n- 结论：先 make。\n- 记录 2026-01-02 ｜ 核对 2026-01-02 ｜ 已验证\n\n"
          "### 另一条\n\n- 结论：略。\n- 记录 2026-03-05 ｜ 核对 2026-03-05 ｜ 已验证\n")
    write(os.path.join(proj, ".memory", "MEMORY.md"),
          INDEX.decode("utf-8") + "- [先构建再测](pitfalls/general.md#先构建再测) — 先 make（已验证）\n")


@test(8, "移除，不带 --yes")
def s8(proj):
    new_project(proj)
    seed_memory(proj)
    before = {name: read(os.path.join(proj, name)) for name in listing(proj)}
    code, out, _ = run("--project", proj, "--remove")
    assert code == 0, out
    assert "共 2 条" in out, out
    assert "记录日期 2026-01-02 至 2026-03-05" in out, out
    assert "MEMORY.md" in out and "pitfalls/general.md" in out, out
    assert "没有加 --yes" in out, out
    after = {name: read(os.path.join(proj, name)) for name in listing(proj)}
    assert before == after, "文件字节变了"


@test(9, "移除，指令文件是脚本新建的")
def s9(proj):
    new_project(proj)
    run("--project", proj)
    code, out, _ = run("--project", proj, "--remove")
    assert code == 0, out
    assert "会连文件一起删除" in out, "清单没有写明文件会被删除：" + out
    assert os.path.exists(os.path.join(proj, "AGENTS.md")), "不带 --yes 却删了文件"
    code, out, _ = run("--project", proj, "--remove", "--yes")
    assert code == 0, out
    assert not os.path.exists(os.path.join(proj, ".memory")), ".memory 没有删除"
    assert not os.path.exists(os.path.join(proj, "AGENTS.md")), "指令文件没有删除"
    assert os.listdir(proj) == [], "项目目录里还剩东西"


@test(10, "移除，指令文件原本就有")
def s10(proj):
    new_project(proj)
    original = "# Shop\n\n## 构建\n\n用 make。\n"
    write(os.path.join(proj, "AGENTS.md"), original)
    run("--project", proj)
    assert read(os.path.join(proj, "AGENTS.md")) != original.encode("utf-8")
    code, out, _ = run("--project", proj, "--remove")
    assert code == 0 and "会连文件一起删除" not in out, "文件不会变空，清单却不该这么说：" + out
    code, out, _ = run("--project", proj, "--remove", "--yes")
    assert code == 0, out
    assert read(os.path.join(proj, "AGENTS.md")) == original.encode("utf-8"), "没有恢复到接入前的内容"
    assert "已从 AGENTS.md 去掉" in out, out


@test(11, "那一段后面还有别的二级标题")
def s11(proj):
    new_project(proj)
    write(os.path.join(proj, "AGENTS.md"), "# Shop\n\n## 构建\n\n用 make。\n")
    run("--project", proj)
    with open(os.path.join(proj, "AGENTS.md"), "ab") as handle:
        handle.write("\n## 测试\n\n用 make test。\n".encode("utf-8"))
    code, out, _ = run("--project", proj, "--remove", "--yes")
    assert code == 0, out
    result = read(os.path.join(proj, "AGENTS.md")).decode("utf-8")
    assert "## 项目记忆" not in result, "那一段没有去掉"
    assert "## 测试\n\n用 make test。" in result, "别的二级标题被删了"
    assert result.startswith("# Shop\n\n## 构建\n\n用 make。\n\n## 测试"), result


@test(12, "没有可移除的内容")
def s12(proj):
    new_project(proj)
    write(os.path.join(proj, "AGENTS.md"), "# Shop\n")
    before = listing(proj)
    code, out, _ = run("--project", proj, "--remove")
    assert code == 0, out
    assert "无需处理" in out, out
    assert listing(proj) == before


# ---------- S13–S16 ----------

@test(13, "异常输入")
def s13(proj):
    root = os.path.dirname(proj)
    cases = [
        (["--project", os.path.join(root, "nope")], "项目不存在"),
        (["--project", __file__], "项目是文件"),
    ]
    for args, _ in cases:
        code, out, _ = run(*args)
        assert code == 1, args
        assert "错误" in out, out
    new_project(proj)
    write(os.path.join(proj, ".memory"), "not a directory")
    code, out, _ = run("--project", proj)
    assert code == 1, out
    assert not os.path.exists(os.path.join(proj, "AGENTS.md")), "报错了还动了指令文件"
    assert read(os.path.join(proj, ".memory")) == b"not a directory"
    os.remove(os.path.join(proj, ".memory"))
    for name in ("../outside.md", ".memory/AGENTS.md", "/tmp/absolute.md"):
        code, out, _ = run("--project", proj, "--instructions", name)
        assert code == 1, name + " 没有报错：" + out
    assert listing(proj) == [], "报错了却产生了文件"


@test(14, "指令文件不是 UTF-8")
def s14(proj):
    new_project(proj)
    gbk = "# 说明\n\n这里是 GBK 编码的内容。\n".encode("gbk")
    write(os.path.join(proj, "AGENTS.md"), gbk)
    code, out, _ = run("--project", proj)
    assert code == 0, out
    assert "不是 UTF-8" in out, out
    assert read(os.path.join(proj, "AGENTS.md")) == gbk, "创建时改动了它"
    code, out, _ = run("--project", proj, "--remove")
    assert code == 0, out
    assert "不是 UTF-8" in out, out
    assert read(os.path.join(proj, "AGENTS.md")) == gbk, "移除时改动了它"


@test(15, ".memory 是符号链接")
def s15(proj):
    new_project(proj)
    target = os.path.join(os.path.dirname(proj), "shared-memory")
    os.makedirs(target)
    os.symlink(target, os.path.join(proj, ".memory"))
    code, out, _ = run("--project", proj)
    assert code == 0, out
    assert os.path.isfile(os.path.join(target, "MEMORY.md")), "没有在链接指向的目录里新建索引"
    assert os.path.islink(os.path.join(proj, ".memory")), "链接被换成了目录"
    code, out, _ = run("--project", proj, "--remove", "--yes")
    assert code == 0, out
    assert not os.path.lexists(os.path.join(proj, ".memory")), "链接没有删除"
    assert os.path.isdir(target) and os.path.isfile(os.path.join(target, "MEMORY.md")), "动了它指向的目录"


@test(16, "不传 --project")
def s16(proj):
    new_project(proj)
    code, out, _ = run(cwd=proj)
    assert code == 0, out
    assert os.path.isfile(os.path.join(proj, ".memory", "MEMORY.md")), "没有用当前目录"


# ---------- S17–S21 ----------

@test(17, "标题是另一段")
def s17(proj):
    new_project(proj)
    other = "# Shop\n\n## 项目记忆库\n\n这是另一个人的段落。\n\n## 项目记忆维护规范\n\n也是另一段。\n"
    write(os.path.join(proj, "AGENTS.md"), other)
    code, out, _ = run("--project", proj)
    assert code == 0, out
    assert "追加  AGENTS.md" in out, "被当成了已有：" + out
    assert read(os.path.join(proj, "AGENTS.md")).startswith(other.encode("utf-8"))
    run("--project", proj, "--remove", "--yes")
    result = read(os.path.join(proj, "AGENTS.md")).decode("utf-8")
    assert result == other, "另一段被动了：" + result


@test(18, "--instructions 传两个文件")
def s18(proj):
    new_project(proj)
    write(os.path.join(proj, "CLAUDE.md"), "# Claude\n")
    code, out, _ = run("--project", proj, "--instructions", "AGENTS.md", "--instructions", "CLAUDE.md")
    assert code == 0, out
    assert "新建  AGENTS.md" in out and "追加  CLAUDE.md" in out, out
    assert read(os.path.join(proj, "CLAUDE.md")) == "# Claude\n".encode("utf-8") + b"\n" + SECTION
    code, out, _ = run("--project", proj, "--instructions", "AGENTS.md", "--instructions", "CLAUDE.md",
                       "--remove", "--yes")
    assert code == 0, out
    assert read(os.path.join(proj, "CLAUDE.md")) == b"# Claude\n", "CLAUDE.md 没有清理干净"
    assert not os.path.exists(os.path.join(proj, "AGENTS.md")), "AGENTS.md 没有删除"


@test(19, ".memory 已存在但没有 MEMORY.md")
def s19(proj):
    new_project(proj)
    write(os.path.join(proj, ".memory", "other-tool.txt"), "别的工具建的\n")
    code, out, _ = run("--project", proj)
    assert code == 0, out
    assert os.path.isfile(os.path.join(proj, ".memory", "MEMORY.md")), "没有新建索引"
    assert "已经有别的内容" in out, out
    assert read(os.path.join(proj, ".memory", "other-tool.txt")) == "别的工具建的\n".encode("utf-8")


@test(20, "MEMORY.md 存在但首行不是标记")
def s20(proj):
    new_project(proj)
    foreign = "# 别的工具的索引\n\n- 一条\n"
    write(os.path.join(proj, ".memory", "MEMORY.md"), foreign)
    code, out, _ = run("--project", proj)
    assert code == 1, out
    assert "不是本方案创建的" in out, out
    assert read(os.path.join(proj, ".memory", "MEMORY.md")) == foreign.encode("utf-8"), "改动了别人的索引"
    assert not os.path.exists(os.path.join(proj, "AGENTS.md")), "还是动了指令文件"
    code, out, _ = run("--project", proj, "--remove", "--yes")
    assert os.path.exists(os.path.join(proj, ".memory", "MEMORY.md")), "删除了别人的 .memory"
    assert "不是本方案创建的" in out, out


@test(21, "check")
def s21(proj):
    new_project(proj)
    seed_memory(proj)
    today = __import__("datetime").date.today()
    fresh = today.isoformat()
    stale = (today - __import__("datetime").timedelta(days=120)).isoformat()
    write(os.path.join(proj, ".memory", "pitfalls", "general.md"),
          "### 先构建再测\n\n- 结论：先 make。\n- 记录 %s ｜ 核对 %s ｜ 已验证\n" % (fresh, fresh))
    code, out, _ = run("check", "--project", proj)
    assert code == 0, out
    assert "疑似密钥  无" in out, out
    # 没有创建记忆功能的项目
    empty = os.path.join(os.path.dirname(proj), "empty")
    os.makedirs(empty)
    code, out, _ = run("check", "--project", empty)
    assert code == 0 and "还没有创建" in out, out
    # 逐项造问题：索引超限、文件超长、超过 90 天没核对、疑似密钥
    lines = ["- [条目%d](pitfalls/general.md#条目%d) — 结论%d（已验证）" % (i, i, i) for i in range(1, 202)]
    write(os.path.join(proj, ".memory", "MEMORY.md"), INDEX.decode("utf-8") + "\n".join(lines) + "\n")
    code, out, _ = run("check", "--project", proj)
    assert code == 2, out
    assert "201 行" in out and "已超过上限" in out, "索引 201 行没有报超限：" + out
    write(os.path.join(proj, ".memory", "MEMORY.md"), INDEX.decode("utf-8") +
          "- [先构建再测](pitfalls/general.md#先构建再测) — 先 make（已验证）\n")
    write(os.path.join(proj, ".memory", "reference", "general.md"),
          "".join("### 事实%d\n\n- 结论：略。\n- 记录 %s ｜ 核对 %s ｜ 已验证\n\n" % (i, fresh, fresh)
                  for i in range(1, 42)))
    code, out, _ = run("check", "--project", proj)
    assert code == 2, out
    assert "reference/general.md  205 行" in out, "没有报超长文件：" + out
    write(os.path.join(proj, ".memory", "reference", "general.md"),
          "### 过期事实\n\n- 结论：略。\n- 记录 %s ｜ 核对 %s ｜ 已验证\n" % (stale, stale))
    code, out, _ = run("check", "--project", proj)
    assert code == 2, out
    assert "超过 90 天没核对  1 条" in out and "过期事实" in out and stale in out, out
    write(os.path.join(proj, ".memory", "personal.md"),
          "### 接口令牌\n\n- 结论：token = abcDEF0123456789zz 在这里。\n- 记录 %s ｜ 核对 %s ｜ 已验证\n" % (fresh, fresh))
    before = {name: read(os.path.join(proj, name)) for name in listing(proj)}
    code, out, _ = run("check", "--project", proj)
    assert code == 2, out
    assert "疑似密钥  1 处" in out and "personal.md 第 3 行" in out, out
    assert "abcDEF0123456789zz" not in out, "把疑似密钥的内容打印出来了"
    after = {name: read(os.path.join(proj, name)) for name in listing(proj)}
    assert before == after, "check 改动了文件"


@test(22, "指令文件那一段不超过 1,000 个字符")
def s22(proj):
    # 这一段每个会话都会注入，所以有上限；到了只能合并或换掉一行
    length = len(SECTION.decode("utf-8").rstrip("\n"))
    assert length <= 1000, "现在是 %d 个字符，超过了 1,000" % length


def main():
    for number in range(1, 23):
        globals()["s%d" % number]()
    failed = 0
    for number, title, status, detail in sorted(RESULTS):
        mark = {"通过": "OK  ", "跳过": "SKIP"}.get(status, "FAIL")
        print("[%s] S%-2d %s %s" % (mark, number, title, ("-- " + detail) if detail else ""))
        if status in ("失败", "出错"):
            failed += 1
    total = len(RESULTS)
    print("\n共 %d 项：通过 %d，失败 %d，跳过 %d" % (
        total, sum(1 for r in RESULTS if r[2] == "通过"), failed, sum(1 for r in RESULTS if r[2] == "跳过")))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
