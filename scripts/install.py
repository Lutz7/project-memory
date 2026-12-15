#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""项目记忆的创建、移除、检查脚本。只用 Python 标准库，兼容 3.9。

创建：python3 install.py --project <项目根> [--instructions <文件名>]... [--dry-run]
移除：python3 install.py --project <项目根> [--instructions <文件名>]... --remove [--yes]
检查：python3 install.py check [--project <项目根>]

退出码：0 成功或无需处理；1 参数或读写出错；check 发现问题时 2。
"""

import argparse
import datetime
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES = os.path.join(SKILL_ROOT, "templates")

MEMORY_DIR = ".memory"
INDEX_NAME = "MEMORY.md"
INDEX_MARK = "# 项目记忆索引"
INDEX_TEMPLATE = "MEMORY.md"
SECTION_TEMPLATE = "agents_section.md"
SECTION_HEADING = "## 项目记忆"
# 标题后面紧跟空白或这些分隔符时，仍然算「## 项目记忆」这一段
HEADING_SEPARATORS = ":：（(—"

INDEX_MAX_LINES = 200
INDEX_MAX_CHARS = 25000
INDEX_REMIND_CHARS = 12000
FILE_MAX_LINES = 200
STALE_DAYS = 90

H1_H2_RE = re.compile(r"^#{1,2}\s")
TITLE_RE = re.compile(r"^###\s+(.+?)\s*$")
CHECKED_RE = re.compile(r"核对\s*(\d{4}-\d{2}-\d{2})")
RECORDED_RE = re.compile(r"记录\s*(\d{4}-\d{2}-\d{2})")

# 疑似密钥：按常见格式匹配，会有误报和漏报，所以只报告，不自动删。
# 报告里只写文件和行号，不把匹配到的内容打印出来。
SECRET_PATTERNS = [
    ("云厂商访问密钥", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("代码托管平台令牌", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,}|glpat-[A-Za-z0-9_-]{20,})\b")),
    ("模型服务密钥", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("聊天工具令牌", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("地图服务密钥", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("私钥文件", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("请求头里的令牌", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}", re.I)),
    ("带账号密码的连接串", re.compile(r"[a-z][a-z0-9+.-]*://[^\s/:@\"']+:[^\s/@\"']+@", re.I)),
    ("赋值形式的口令", re.compile(
        r"(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|密码|口令|密钥)"
        r"\s*[:=：]\s*['\"]?[^\s'\"，。；]*[A-Za-z0-9][^\s'\"，。；]*", re.I)),
]


def say(message=""):
    print(message)


def fail(message):
    # 打印错误原因并以 1 退出
    say("错误：" + message)
    sys.exit(1)


def ensure_output_encoding():
    # 输出里有中文；当前编码写不了中文时（比如被重定向成 ASCII），改成 UTF-8
    for stream in (sys.stdout, sys.stderr):
        encoding = getattr(stream, "encoding", None) or "utf-8"
        try:
            "中文".encode(encoding, "strict")
        except (LookupError, UnicodeEncodeError):
            try:
                stream.reconfigure(encoding="utf-8")
            except (AttributeError, ValueError):
                pass


class Parser(argparse.ArgumentParser):
    # 参数出错时以 1 退出（argparse 默认是 2）
    def error(self, message):
        self.print_usage(sys.stdout)
        say("错误：" + message)
        sys.exit(1)


def rel(path, base):
    return os.path.relpath(path, base)


def resolve_project(value):
    project = os.path.abspath(value)
    if not os.path.isdir(project):
        fail("项目根目录不存在或不是目录：" + project)
    return project


def is_blank(line):
    return line.strip() == ""


# ---------- 读写文件 ----------

def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_template(name):
    # 读取模板原文，保留原有的换行符（以二进制读取，不做换行转换）
    return read_bytes(os.path.join(TEMPLATES, name))


def decode_text(raw):
    # 严格按 UTF-8 解码；不是 UTF-8 时返回 None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def to_lines(text):
    # 把文本拆成每行自带换行符的列表；只按 \n 切，\r 留在行尾，拼回去和原文完全一样
    parts = text.split("\n")
    lines = [part + "\n" for part in parts[:-1]]
    if parts[-1] != "":
        lines.append(parts[-1])
    return lines


def load_lines(path):
    # 读取文本文件并拆成行，连同原始字节和文件权限一起返回；文件不是 UTF-8 时第一项是 None
    raw = read_bytes(path)
    text = decode_text(raw)
    lines = to_lines(text) if text is not None else None
    mode = stat.S_IMODE(os.stat(path).st_mode)
    return lines, raw, mode


def newline_of(text):
    # 文件里只要有 CRLF，就按 CRLF 处理，避免追加后混入单独的 LF
    return "\r\n" if "\r\n" in text else "\n"


def write_new(path, data):
    # 新建文件；x 模式保证不会覆盖已经存在的文件
    with open(path, "xb") as handle:
        handle.write(data)


def write_atomic(path, data, mode=None):
    # 先写同目录下的临时文件再改名覆盖，避免写到一半出错弄坏原文件
    folder = os.path.dirname(os.path.abspath(path))
    handle, temp = tempfile.mkstemp(prefix=".memory-", dir=folder)
    try:
        with os.fdopen(handle, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        if mode is not None:
            os.chmod(temp, mode)
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


# ---------- 「## 项目记忆」这一段 ----------

def is_heading(line):
    # 「## 项目记忆」后面什么都不跟，或紧跟空白、分隔符，才算这一段的标题；
    # 「## 项目记忆库」这种后面紧跟文字的，是另一段
    stripped = line.lstrip()
    if not stripped.startswith(SECTION_HEADING):
        return False
    rest = stripped[len(SECTION_HEADING):].rstrip("\r\n")
    if rest.strip() == "":
        return True
    return rest[0].isspace() or rest[0] in HEADING_SEPARATORS


def finish_section(lines, start, end):
    # 段落末尾的空行不属于这一段：它们是和下一个标题之间的间隔
    while end > start + 1 and is_blank(lines[end - 1]):
        end -= 1
    return (start, end)


def find_sections(lines):
    # 返回所有「## 项目记忆」段的行号范围 [(start, end), ...]，没有则是空列表。
    # 一段从标题开始，到下一个一级或二级标题之前。
    found = []
    start = None
    for number, line in enumerate(lines):
        if start is None:
            if is_heading(line):
                start = number
        elif H1_H2_RE.match(line):
            found.append(finish_section(lines, start, number))
            start = None
    if start is not None:
        found.append(finish_section(lines, start, len(lines)))
    return found


def without_section(lines, start, end):
    # 去掉 [start, end) 这一段，连同它前面的一个空行（那个空行是追加时加的）
    cut = start
    if cut > 0 and is_blank(lines[cut - 1]):
        cut -= 1
    return lines[:cut] + lines[end:]


def section_text(newline):
    # 追加到指令文件的那一段，按目标文件的换行符输出，末尾恰好一个换行
    text = decode_text(read_template(SECTION_TEMPLATE))
    if text is None:
        fail("模板不是 UTF-8：" + SECTION_TEMPLATE)
    text = text.replace("\r\n", "\n").rstrip("\n") + "\n"
    return text.replace("\n", newline)


def append_text(path, section, newline):
    # 用追加模式把段落接到文件末尾，原有字节不动。
    # 原有内容没有以换行结尾时先补一个换行，再加一个空行，再接那一段。
    # 移除时会去掉那一段和它前面的一个空行，所以原来以换行结尾的文件能原样恢复。
    raw = read_bytes(path)
    if raw == b"":
        extra = b""
    elif raw.endswith(b"\n"):
        extra = newline.encode("utf-8")
    else:
        extra = newline.encode("utf-8") * 2
    with open(path, "ab") as handle:
        handle.write(extra + section.encode("utf-8"))


# ---------- 判断 ----------

def is_ours(index_path):
    # 索引的首行是「# 项目记忆索引」，才算本方案创建的
    try:
        text = decode_text(read_bytes(index_path))
    except OSError:
        return False
    if text is None:
        return False
    first = text.lstrip("\ufeff").split("\n", 1)[0].strip()
    return first == INDEX_MARK


def ignore_hint(project):
    # 项目是 git 仓库时，查 .memory/ 有没有被忽略，只用于提示。
    # 返回 "ignored"、"not-ignored"；不是仓库或 git 不可用时返回 None。
    try:
        result = subprocess.run(
            ["git", "-C", project, "check-ignore", "-q", "--no-index", MEMORY_DIR],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode == 0:
        return "ignored"
    if result.returncode == 1:
        return "not-ignored"
    return None


def instruction_paths(project, names):
    # 把 --instructions 的每个文件名解析成路径；不在项目目录内、或落在 .memory/ 里的直接报错
    real_project = os.path.realpath(project)
    real_memory = os.path.join(real_project, MEMORY_DIR)
    paths = []
    for name in names:
        if os.path.isabs(name):
            fail("指令文件要写成相对项目根目录的路径：" + name)
        path = os.path.normpath(os.path.join(project, name))
        real = os.path.realpath(path)
        inside = real == real_project or real.startswith(real_project + os.sep)
        if not inside:
            fail("指令文件不在项目目录内：" + name)
        if real == real_memory or real.startswith(real_memory + os.sep):
            fail("指令文件不能放在 .memory/ 里面：" + name)
        paths.append(path)
    return paths


# ---------- 创建 ----------

def plan_create(project, paths):
    # 创建：先算出要做的动作。有问题在这里就报错，这时还没有动过文件。
    memory_dir = os.path.join(project, MEMORY_DIR)
    index_path = os.path.join(memory_dir, INDEX_NAME)
    plan = {
        "memory_dir": memory_dir,
        "index_path": index_path,
        "index": "new",          # new / skip / foreign
        "other_content": False,
        "instructions": [],
    }
    if os.path.lexists(memory_dir) and not os.path.isdir(memory_dir):
        fail(".memory 已存在但不是目录，没有做任何改动")
    if os.path.lexists(index_path):
        if os.path.isdir(index_path):
            fail(".memory/MEMORY.md 已存在但不是文件，没有做任何改动")
        plan["index"] = "skip" if is_ours(index_path) else "foreign"
    elif os.path.lexists(memory_dir):
        with os.scandir(memory_dir) as entries:
            plan["other_content"] = any(entries)
    for path in paths:
        item = {"path": path}
        if not os.path.lexists(path):
            item["action"] = "new"
            item["newline"] = "\n"
        elif os.path.isdir(path):
            fail("指令文件不是文件：" + rel(path, project))
        else:
            lines, _, _ = load_lines(path)
            if lines is None:
                item["action"] = "encoding"
            else:
                item["action"] = "skip" if find_sections(lines) else "append"
                item["newline"] = newline_of("".join(lines))
        plan["instructions"].append(item)
    return plan


def run_create(project, paths, dry_run):
    plan = plan_create(project, paths)
    if plan["index"] == "foreign":
        say(".memory/MEMORY.md 已存在，但首行不是「%s」，不是本方案创建的。" % INDEX_MARK)
        say("没有做任何改动。请先手动处理这个文件（改名或移走），再重新运行。")
        return 1
    prefix = "空跑  " if dry_run else ""
    changed = False
    if plan["index"] == "new":
        say(prefix + "新建  " + rel(plan["index_path"], project))
        changed = True
        if not dry_run:
            os.makedirs(plan["memory_dir"], exist_ok=True)
            write_new(plan["index_path"], read_template(INDEX_TEMPLATE))
    else:
        say("跳过  " + rel(plan["index_path"], project) + "（已存在）")
    for item in plan["instructions"]:
        name = rel(item["path"], project)
        if item["action"] == "new":
            say(prefix + "新建  " + name)
            changed = True
            if not dry_run:
                parent = os.path.dirname(item["path"])
                if parent:
                    os.makedirs(parent, exist_ok=True)
                write_new(item["path"], section_text(item["newline"]).encode("utf-8"))
        elif item["action"] == "append":
            say(prefix + "追加  " + name)
            changed = True
            if not dry_run:
                append_text(item["path"], section_text(item["newline"]), item["newline"])
        elif item["action"] == "skip":
            say("跳过  " + name + "（已有「## 项目记忆」一段）")
        else:
            say("提示  " + name + " 不是 UTF-8，没有改动它，请手动处理")
    if dry_run or not changed:
        return 0
    say("提示：.memory/ 默认不提交到版本库；要不要加忽略规则由你决定。")
    if plan["other_content"]:
        say("提示：.memory/ 里已经有别的内容；移除前请核对清单。")
    if ignore_hint(project) == "not-ignored":
        say("提示：当前项目是 git 仓库，.memory/ 没有被忽略，git add -A 会把它加进去。")
    return 0


# ---------- 移除 ----------

def all_files(memory_dir):
    # .memory 下的所有文件，按相对路径排序；不进入符号链接指向的子目录
    found = []
    for root, dirs, files in os.walk(memory_dir):
        dirs[:] = [name for name in dirs if not os.path.islink(os.path.join(root, name))]
        found.extend(os.path.join(root, name) for name in files)
    return sorted(found, key=lambda path: rel(path, memory_dir))


def md_files(memory_dir, skip_index=False):
    # .memory 下的 Markdown 文件；skip_index 为真时不包括索引
    index_path = os.path.join(memory_dir, INDEX_NAME)
    return [path for path in all_files(memory_dir)
            if path.lower().endswith(".md")
            and not (skip_index and os.path.abspath(path) == os.path.abspath(index_path))]


def entry_stats(memory_dir):
    # 统计条目总数和记录日期的范围，写进移除清单；没有记录日期时第二项是 None
    count = 0
    dates = []
    for path in md_files(memory_dir, skip_index=True):
        text = decode_text(read_bytes(path))
        if text is None:
            continue
        for line in to_lines(text):
            if line.lstrip().startswith("### "):
                count += 1
            found = RECORDED_RE.search(line)
            if found:
                dates.append(found.group(1))
    span = (min(dates), max(dates)) if dates else None
    return count, span


def plan_remove(project, paths):
    # 移除：先算出会动到哪些内容。有问题在这里就报错，这时还没有动过文件。
    memory_dir = os.path.join(project, MEMORY_DIR)
    index_path = os.path.join(memory_dir, INDEX_NAME)
    plan = {
        "memory_dir": memory_dir,
        "memory": "absent",      # absent / dir / link / foreign
        "instructions": [],
    }
    if os.path.lexists(memory_dir):
        if os.path.islink(memory_dir):
            if not os.path.isdir(memory_dir):
                fail(".memory 是符号链接，但指向的不是目录，没有做任何改动")
            plan["memory"] = "link"
        elif not os.path.isdir(memory_dir):
            fail(".memory 已存在但不是目录，没有做任何改动")
        else:
            plan["memory"] = "dir" if is_ours(index_path) else "foreign"
    for path in paths:
        item = {"path": path, "action": "skip"}
        if os.path.lexists(path):
            if os.path.isdir(path):
                fail("指令文件不是文件：" + rel(path, project))
            lines, _, mode = load_lines(path)
            if lines is None:
                item["action"] = "encoding"
            else:
                ranges = find_sections(lines)
                if ranges:
                    item.update({"action": "remove", "lines": lines, "ranges": ranges, "mode": mode})
        plan["instructions"].append(item)
    return plan


def preview(line):
    line = line.rstrip("\r\n")
    return line if len(line) <= 36 else line[:36] + "…"


def describe_removal(plan, project):
    anything = False
    lines_out = []
    memory = plan["memory"]
    if memory == "dir":
        anything = True
        count, span = entry_stats(plan["memory_dir"])
        detail = "共 %d 条" % count
        if span:
            detail += "，记录日期 %s 至 %s" % span
        lines_out.append("  删除 .memory  " + detail)
        lines_out.extend("    " + rel(path, plan["memory_dir"]) for path in all_files(plan["memory_dir"]))
    elif memory == "link":
        anything = True
        lines_out.append("  删除 .memory（符号链接，只删链接，不动它指向的目录）")
    elif memory == "foreign":
        lines_out.append("  .memory/MEMORY.md 不是本方案创建的，不删除 .memory")
    for item in plan["instructions"]:
        name = rel(item["path"], project)
        if item["action"] == "remove":
            anything = True
            total = sum(end - start for start, end in item["ranges"])
            lines_out.append("  从 %s 去掉这 %d 行：" % (name, total))
            start, end = item["ranges"][0]
            lines_out.extend("    | " + preview(line) for line in item["lines"][start:min(end, start + 3)])
        elif item["action"] == "encoding":
            lines_out.append("  " + name + " 不是 UTF-8，不会改动它，请手动处理")
    say("移除会做以下改动：" if anything else "没有可移除的内容，无需处理。")
    for line in lines_out:
        say(line)
    if anything:
        say("没有加 --yes：以上只是清单，没有改动任何文件。确认后加 --yes 重新运行。")
    return 0


def apply_remove(plan, project):
    memory = plan["memory"]
    if memory == "dir":
        shutil.rmtree(plan["memory_dir"])
        say("已删除 .memory/")
    elif memory == "link":
        os.unlink(plan["memory_dir"])
        say("已删除 .memory（符号链接，没有动它指向的目录）")
    elif memory == "foreign":
        say(".memory/MEMORY.md 不是本方案创建的，没有删除 .memory")
    for item in plan["instructions"]:
        name = rel(item["path"], project)
        if item["action"] == "encoding":
            say("提示  " + name + " 不是 UTF-8，没有改动它，请手动处理")
        elif item["action"] == "remove":
            lines = item["lines"]
            # 从后往前删，前面的行号才不会错位
            for start, end in reversed(item["ranges"]):
                lines = without_section(lines, start, end)
            text = "".join(lines)
            if text.strip() == "":
                os.unlink(item["path"])
                say("已删除 " + name + "（去掉那一段后已变空）")
            else:
                write_atomic(item["path"], text.encode("utf-8"), item["mode"])
                say("已从 " + name + " 去掉「## 项目记忆」一段")
    return 0


def run_remove(project, paths, confirmed):
    plan = plan_remove(project, paths)
    if not confirmed:
        return describe_removal(plan, project)
    return apply_remove(plan, project)


# ---------- 检查 ----------

def parse_date(value):
    # 把 YYYY-MM-DD 转成日期；不是有效日期时返回 None
    try:
        return datetime.date(int(value[0:4]), int(value[5:7]), int(value[8:10]))
    except ValueError:
        return None


def parse_entries(text):
    # 把一个记忆文件拆成条目：从「### 标题」开始，到下一个标题为止；取出核对日期
    entries = []
    current = None
    for line in to_lines(text):
        line = line.rstrip("\r\n")
        found = TITLE_RE.match(line)
        if found:
            current = {"title": found.group(1), "checked": None}
            entries.append(current)
            continue
        if current is None or current["checked"] is not None:
            continue
        found = CHECKED_RE.search(line)
        if found:
            current["checked"] = parse_date(found.group(1))
    return entries


def run_check(project):
    memory_dir = os.path.join(project, MEMORY_DIR)
    index_path = os.path.join(memory_dir, INDEX_NAME)
    if not os.path.isfile(index_path) or not is_ours(index_path):
        say("这个项目还没有创建项目记忆功能：没有本方案创建的 " + rel(index_path, project) + "。")
        return 0
    problems = 0
    text = decode_text(read_bytes(index_path))
    if text is None:
        say("错误：.memory/MEMORY.md 不是 UTF-8，无法检查。")
        return 1
    index_lines = [line for line in to_lines(text) if line.lstrip("\ufeff").lstrip().startswith("- ")]
    count_lines, count_chars = len(index_lines), len(text)
    note = ""
    if count_lines > INDEX_MAX_LINES or count_chars > INDEX_MAX_CHARS:
        note = "，已超过上限，需要整理"
        problems += 1
    elif count_chars > INDEX_REMIND_CHARS:
        note = "，已超过提醒线，建议整理"
    say("索引  %d 行（每行一条）/ 约 %s 个字符（提醒线 %s；上限 %d 行、约 %s 个字符）%s" % (
        count_lines, format(count_chars, ","), format(INDEX_REMIND_CHARS, ","),
        INDEX_MAX_LINES, format(INDEX_MAX_CHARS, ","), note))

    files = md_files(memory_dir, skip_index=True)
    long_files = []
    for path in files:
        body = decode_text(read_bytes(path))
        if body is not None and len(to_lines(body)) > FILE_MAX_LINES:
            long_files.append((rel(path, memory_dir), len(to_lines(body))))
    if long_files:
        say("超过 %d 行的文件  %d 个" % (FILE_MAX_LINES, len(long_files)))
        for name, number in long_files:
            say("  %s  %d 行" % (name, number))
        problems += 1
    else:
        say("超过 %d 行的文件  无" % FILE_MAX_LINES)

    today = datetime.date.today()
    stale = []
    for path in files:
        body = decode_text(read_bytes(path))
        if body is None:
            continue
        for entry in parse_entries(body):
            checked = entry["checked"]
            if checked is None:
                stale.append((rel(path, memory_dir), entry["title"], "没有核对日期"))
            elif (today - checked).days > STALE_DAYS:
                stale.append((rel(path, memory_dir), entry["title"], "核对 " + checked.isoformat()))
    if stale:
        say("超过 %d 天没核对  %d 条" % (STALE_DAYS, len(stale)))
        for name, title, when in stale:
            say("  %s  「%s」  %s" % (name, title, when))
        problems += 1
    else:
        say("超过 %d 天没核对  无" % STALE_DAYS)

    hits = []
    for path in md_files(memory_dir):
        body = decode_text(read_bytes(path))
        if body is None:
            continue
        for number, line in enumerate(to_lines(body), 1):
            for kind, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    hits.append((rel(path, memory_dir), number, kind))
                    break
    if hits:
        say("疑似密钥  %d 处，请人工确认，没有做任何改动" % len(hits))
        for name, number, kind in hits:
            say("  %s 第 %d 行（像%s）" % (name, number, kind))
        problems += 1
    else:
        say("疑似密钥  无")
    return 2 if problems else 0


# ---------- 入口 ----------

def main(argv=None):
    ensure_output_encoding()
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "check":
        parser = Parser(prog="install.py check", description="检查，只报告不改动")
        parser.add_argument("--project", default=".", help="项目根目录，默认当前目录")
        args = parser.parse_args(argv[1:])
        return run_check(resolve_project(args.project))
    parser = Parser(prog="install.py", description="项目记忆的创建与移除")
    parser.add_argument("--project", default=".", help="项目根目录，默认当前目录")
    parser.add_argument("--instructions", action="append", metavar="文件名",
                        help="指令文件，可以写多次；不写时用项目根下的 AGENTS.md")
    parser.add_argument("--dry-run", action="store_true", help="只在创建时有效：只列出会做什么，不写文件")
    parser.add_argument("--remove", action="store_true", help="移除而不是创建；不加 --yes 时只列清单")
    parser.add_argument("--yes", action="store_true", help="配合 --remove：确认删除")
    args = parser.parse_args(argv)
    project = resolve_project(args.project)
    paths = instruction_paths(project, args.instructions or ["AGENTS.md"])
    if args.remove:
        return run_remove(project, paths, args.yes)
    return run_create(project, paths, args.dry_run)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OSError as error:
        fail("读写出错：" + str(error))
