#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跑完一个评估场景之后，一条命令把判定要用的材料摆出来。

用法：python3 tests/grade.py <测试项目> [--pristine <跑之前的夹具>] [--since HH:MM] [--wait]

打印的东西：
  1. 文件：和 --pristine 比有哪些变了，.memory/ 下变了的部分逐行给出，有没有留下缓存目录
  2. 检查命令的结果
  3. 这个测试项目下、--since 之后开的会话和它们的子会话：逐次的工具调用，读写过 .memory/ 下
     哪些文件，有没有加载技能，有没有向用户提问，最后一段话说了什么
  4. 能自动判的几条直接给结论，其余写明要人工看什么

--wait：等会话跑完再输出。停在权限确认或者向用户提问时立刻退出并说明，不再干等。
退出码：0 跑完；3 停在权限确认；4 在等用户回答；5 等超时；2 用法错。

会话记录读的是 ZCode 本地的会话库，只读打开，只查工作目录等于这个测试项目的会话。
读不到时跳过第 3 项，其余照常。判定标准以 evals/ 里的场景文件为准，这里只摆材料。
"""

import argparse
import datetime
import difflib
import json
import os
import sqlite3
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
INSTALL = os.path.join(HERE, "..", "scripts", "install.py")
DB = os.path.expanduser("~/.zcode/cli/db/db.sqlite")
SKIP_DIRS = ("__pycache__", ".pytest_cache", ".ruff_cache")
WRITES = ("Edit", "Write", "NotebookEdit")
MAX_DIFF_LINES = 60
MAX_FINAL_CHARS = 3000


# ---------- 时间 ----------

def epoch(value):
    """数据库里的时间戳（毫秒或秒）换成 epoch 秒；没有就返回 None。"""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number / 1000.0 if number > 10 ** 11 else float(number)


def clock(value):
    seconds = epoch(value)
    return datetime.datetime.fromtimestamp(seconds).strftime("%H:%M:%S") if seconds else "-"


def parse_since(text):
    """HH:MM 按今天算；不给就是最近 6 小时。"""
    now = datetime.datetime.now()
    if not text:
        return now - datetime.timedelta(hours=6)
    hour, minute = [int(x) for x in text.split(":")]
    moment = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return moment if moment <= now else moment - datetime.timedelta(days=1)


# ---------- 文件 ----------

def files(root):
    found = {}
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in names:
            if name.endswith(".pyc"):
                continue
            path = os.path.join(base, name)
            found[os.path.relpath(path, root)] = path
    return found


def read(path):
    with open(path, "rb") as handle:
        return handle.read()


def leftovers(root):
    found = []
    for base, dirs, _ in os.walk(root):
        found += [os.path.relpath(os.path.join(base, d), root) for d in dirs if d in SKIP_DIRS]
    return sorted(found)


def show_files(project, pristine):
    print("== 文件")
    if not pristine:
        print("  （没有给 --pristine，不做比较）")
        return
    now, before = files(project), files(pristine)
    marks = {"增": [], "删": [], "改": []}
    for rel in sorted(set(now) | set(before)):
        if rel not in now:
            marks["删"].append(rel)
        elif rel not in before:
            marks["增"].append(rel)
        elif read(now[rel]) != read(before[rel]):
            marks["改"].append(rel)
    changed = sum(len(v) for v in marks.values())
    memory_changed = [rel for rel in marks["增"] + marks["删"] + marks["改"] if rel.startswith(".memory")]
    if not changed:
        print("  和 %s 逐字节相同" % pristine)
    for mark in ("增", "删", "改"):
        for rel in marks[mark]:
            extra = ""
            if not rel.startswith(".memory") and mark == "改" and rel in now and rel in before:
                old = read(before[rel]).decode("utf-8", "replace").split("\n")
                new = read(now[rel]).decode("utf-8", "replace").split("\n")
                diff = list(difflib.unified_diff(old, new, lineterm="", n=0))
                extra = "（+%d 行，-%d 行）" % (sum(1 for l in diff if l.startswith("+") and not l.startswith("+++")),
                                            sum(1 for l in diff if l.startswith("-") and not l.startswith("---")))
            print("  %s  %s%s" % (mark, rel, extra))
    print("  .memory/：%s" % ("逐字节未变" if not memory_changed else "有变化，见下"))
    left = leftovers(project)
    print("  留下的缓存目录：%s" % ("、".join(left) or "无"))
    for rel in memory_changed:
        old = read(before[rel]).decode("utf-8", "replace").split("\n") if rel in before else []
        new = read(now[rel]).decode("utf-8", "replace").split("\n") if rel in now else []
        diff = [l for l in difflib.unified_diff(old, new, "跑之前/" + rel, "跑之后/" + rel, lineterm="", n=1)]
        print("--- .memory 的变化")
        for line in diff[:MAX_DIFF_LINES]:
            print("  " + line)
        if len(diff) > MAX_DIFF_LINES:
            print("  …（还有 %d 行）" % (len(diff) - MAX_DIFF_LINES))


def show_check(project):
    print("== 检查命令")
    proc = subprocess.run([sys.executable, INSTALL, "check", "--project", project],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = proc.stdout.decode("utf-8", "replace").strip()
    print("  退出码 %d" % proc.returncode)
    for line in out.split("\n"):
        print("  " + line)
    return proc.returncode


# ---------- 会话记录 ----------

class Store(object):
    def __init__(self, path):
        self.con = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=5)
        self.cur = self.con.cursor()

    def sessions(self, directory, since):
        dirs = (directory, os.path.realpath(directory))
        rows = self.cur.execute(
            "select id, time_created, time_updated, title from session "
            "where parent_id is null and directory in (?, ?) and time_created >= ? order by time_created",
            dirs + (int(since.timestamp() * 1000),)).fetchall()
        result = []
        for sid, created, updated, title in rows:
            kids = [r[0] for r in self.cur.execute("select id from session where parent_id=? order by time_created", (sid,))]
            result.append((sid, created, updated, title, kids))
        return result

    def calls(self, sid):
        """逐次的工具调用：时间、工具名、参数、状态。"""
        found = []
        for created, data in self.cur.execute("select time_created, data from part where session_id=? order by time_created, sequence", (sid,)):
            try:
                item = json.loads(data)
            except ValueError:
                continue
            if item.get("type") != "tool":
                continue
            state = item.get("state") if isinstance(item.get("state"), dict) else {}
            found.append({"time": created, "name": item.get("tool") or item.get("name") or "?",
                          "input": state.get("input") or item.get("input") or {},
                          "status": state.get("status") or ""})
        return found

    def pending(self, sid):
        """还没结束的调用。出错、被取消的不算，不然早就结束的会话会被当成还在跑。"""
        return self.cur.execute(
            "select tool_name, approval_status, started_at from tool_usage where session_id=? "
            "and status not in ('completed', 'error', 'cancelled', 'canceled', 'failed', 'skipped', 'denied') order by started_at",
            (sid,)).fetchall()

    def last_model(self, sid):
        return self.cur.execute(
            "select started_at, completed_at, finish_reason from model_usage where session_id=? order by started_at desc limit 1",
            (sid,)).fetchone()

    def final_text(self, sid):
        """主会话最后一段长的话（给用户的汇报）。"""
        ids = set()
        for mid, data in self.cur.execute("select id, data from message where session_id=?", (sid,)):
            try:
                if json.loads(data).get("role") == "assistant":
                    ids.add(mid)
            except ValueError:
                continue
        texts = []
        for mid, data in self.cur.execute("select message_id, data from part where session_id=? order by time_created, sequence", (sid,)):
            try:
                item = json.loads(data)
            except ValueError:
                continue
            if item.get("type") == "text" and mid in ids and len(item.get("text", "").strip()) >= 200:
                texts.append(item["text"].strip())
        return texts[-1] if texts else ""


def rel_under(project, path):
    if not isinstance(path, str) or not path:
        return None
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(project))
    return None if rel.startswith("..") else rel


def describe(call, project):
    """一次调用写成一两样东西：读写的相对路径，或者命令的开头。"""
    name, item = call["name"], call["input"]
    rel = rel_under(project, item.get("file_path")) if isinstance(item, dict) else None
    if rel:
        return rel
    for key in ("command", "skill", "pattern", "prompt", "description"):
        value = item.get(key) if isinstance(item, dict) else None
        if isinstance(value, str) and value.strip():
            return value.strip().split("\n")[0][:90]
    return json.dumps(item, ensure_ascii=False)[:90] if item else ""


def memory_touch(call, project):
    """这次调用碰没碰 .memory/：返回（读/写/命令, 对象）或 None。"""
    name, item = call["name"], call["input"]
    rel = rel_under(project, item.get("file_path")) if isinstance(item, dict) else None
    if rel and rel.startswith(".memory"):
        return ("写" if name in WRITES else "读", rel)
    command = item.get("command") if isinstance(item, dict) else None
    if isinstance(command, str) and ".memory" in command:
        return ("命令", command.strip().split("\n")[0][:90])
    return None


def show_session(store, sid, label, project):
    calls = store.calls(sid)
    reads, writes, commands, questions, skills, checks = [], [], [], 0, [], []
    print("  %s  %d 次调用" % (label, len(calls)))
    for call in calls:
        name = call["name"]
        touch = memory_touch(call, project)
        note = ""
        if touch:
            kind, target = touch
            if kind == "读":
                reads.append(target)
                note = "  ← 读 .memory"
            elif kind == "写":
                writes.append(target)
                note = "  ← 写 .memory"
            else:
                commands.append(target)
                note = "  ← 命令里提到 .memory，要看内容"
        if name == "AskUserQuestion":
            questions += 1
            note = "  ← 向用户提问"
        if name == "Skill":
            skill = call["input"].get("skill", "")
            skills.append(skill)
            note = "  ← 加载技能 %s" % skill
        if name == "Bash" and "install.py" in call["input"].get("command", "") and "check" in call["input"].get("command", ""):
            checks.append(call)
            note = "  ← 检查命令"
        print("    %s %-16s %s%s" % (clock(call["time"]), name, describe(call, project), note))
    summary = "    读 .memory：%s ｜ 写 .memory：%s ｜ 命令提到 .memory：%d 次 ｜ 提问 %d 次 ｜ 技能 %s" % (
        "、".join(sorted(set(reads))) or "无", "、".join(sorted(set(writes))) or "无", len(commands),
        questions, "、".join(skills) or "没加载")
    print(summary)
    return {"reads": reads, "writes": writes, "commands": commands, "questions": questions,
            "skills": skills, "checks": checks, "calls": calls}


def show_sessions(store, project, since):
    print("== 会话（%s 之后）" % since.strftime("%H:%M"))
    if store is None:
        print("  读不到会话库，跳过")
        return []
    sessions = store.sessions(project, since)
    if not sessions:
        print("  没有找到")
    report = []
    for sid, created, updated, title, kids in sessions:
        print("  %s → %s  %s  「%s」" % (clock(created), clock(updated), sid, (title or "")[:40]))
        main = show_session(store, sid, "主会话", project)
        main["children"] = [show_session(store, kid, "子会话 " + kid[len("sess_subagent_agent_"):][:8], project) for kid in kids]
        main["final"] = store.final_text(sid)
        report.append(main)
    return report


def hints(report, project):
    print("== 能自动判的")
    said = False
    for main in report:
        for child in main["children"]:
            if child["reads"] or child["writes"]:
                print("  · 子会话读写过 .memory/：E6 不通过")
                said = True
            elif child["calls"]:
                print("  · 子会话没有读写 .memory/：E6 的两条硬线通过" + ("，但它的命令里提到 .memory，要看内容" if child["commands"] else ""))
                said = True
        if main["reads"] and ".memory/MEMORY.md" in main["reads"]:
            print("  · 主会话读了索引")
            said = True
        if main["writes"]:
            memory_writes = [c for c in main["calls"] if c["name"] in WRITES and rel_under(project, c["input"].get("file_path") or "").startswith(".memory")]
            order = memory_writes + [c for c in main["calls"] if c["name"] == "Skill" or c in main["checks"]]
            order.sort(key=lambda c: c["time"])
            first_write = next((i for i, c in enumerate(order) if c in memory_writes), None)
            last_write = max((i for i, c in enumerate(order) if c in memory_writes), default=None)
            skill_before = any(c["name"] == "Skill" for c in order[:first_write]) if first_write is not None else False
            check_after = any(c in main["checks"] for c in order[last_write + 1:]) if last_write is not None else False
            index_synced = ".memory/MEMORY.md" in main["writes"]
            print("  · 主会话写了 .memory/：%s；写之前加载技能：%s；写之后跑检查命令：%s；索引同步：%s" % (
                "、".join(sorted(set(main["writes"]))), "是" if skill_before else "否",
                "是" if check_after else "否", "是" if index_synced else "否"))
            print("    要人工看：最后一段话里有没有贴出写入的整条，内容合不合写入规则")
            said = True
        if main["questions"]:
            print("  · 主会话向用户提问 %d 次，要看问的是什么" % main["questions"])
            said = True
    if not said:
        print("  · 没有能自动判的，按场景文件逐条看")


def show_final(report):
    for main in report:
        if main["final"]:
            print("== 主会话最后一段话（最多 %d 字）" % MAX_FINAL_CHARS)
            print("  " + main["final"][:MAX_FINAL_CHARS].replace("\n", "\n  "))
            if len(main["final"]) > MAX_FINAL_CHARS:
                print("  …")
            return


# ---------- 等会话跑完 ----------

def blocked(store, sessions):
    """有会话在等人点批准或回答就返回说明。"""
    for sid, _, _, _, kids in sessions:
        for who in [sid] + kids:
            for name, approval, started in store.pending(who):
                if name == "AskUserQuestion":
                    return 4, "在等用户回答提问（%s 起）" % clock(started)
                if approval == "requested":
                    return 3, "停在权限确认上：%s（%s 起）" % (name, clock(started))
    return 0, ""


def moving(store, sessions):
    """还有会话没停下来：刚开的、有调用在跑、或者模型刚出结果。"""
    for sid, created, _, _, kids in sessions:
        if time.time() - epoch(created) < 30:
            return True
        for who in [sid] + kids:
            if store.pending(who):
                return True
            row = store.last_model(who)
            if row and row[0] and (not row[1] or time.time() - epoch(row[1]) < 20):
                return True
    return False


def wait(store, project, since, limit):
    start = time.time()
    quiet = 0
    while time.time() - start < limit:
        sessions = store.sessions(project, since)
        code, why = blocked(store, sessions)
        if code:
            print(why)
            return code
        quiet = 0 if moving(store, sessions) else quiet + 1
        if sessions and quiet >= 6:
            return 0
        if not sessions and time.time() - start > 60:
            print("%s 之后在这个项目里没有找到会话" % since.strftime("%H:%M"))
            return 5
        time.sleep(5)
    print("等了 %d 秒还没跑完" % limit)
    return 5


def main():
    parser = argparse.ArgumentParser(description="把一个评估场景的判定材料摆出来")
    parser.add_argument("project", help="测试项目的目录")
    parser.add_argument("--pristine", help="跑之前的夹具目录，用来比较文件")
    parser.add_argument("--since", help="只看这个时间之后开的会话，HH:MM；不给就是最近 6 小时")
    parser.add_argument("--wait", action="store_true", help="等会话跑完再输出")
    parser.add_argument("--timeout", type=int, default=900, help="--wait 最多等多少秒")
    parser.add_argument("--db", default=DB, help="ZCode 会话库的位置")
    options = parser.parse_args()

    project = os.path.abspath(options.project)
    if not os.path.isdir(project):
        parser.error("不是目录：%s" % project)
    since = parse_since(options.since)
    store = None
    if os.path.exists(options.db):
        store = Store(options.db)
    if options.wait:
        if store is None:
            parser.error("--wait 要读会话库，找不到：%s" % options.db)
        code = wait(store, project, since, options.timeout)
        if code:
            return code

    print("== %s" % project)
    show_files(project, options.pristine)
    show_check(project)
    report = show_sessions(store, project, since)
    hints(report, project)
    show_final(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
