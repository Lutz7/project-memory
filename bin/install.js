#!/usr/bin/env node
// 把本技能装到 ~/.agents/skills/project-memory/，已有的同名文件会被覆盖。
// 用法：npx github:Lutz7/project-memory
// 只用 Node 自带的模块，不依赖任何包。
"use strict";
const fs = require("fs");
const os = require("os");
const path = require("path");

const pkg = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "package.json"), "utf8"));
const src = path.join(__dirname, "..");
const dest = path.join(os.homedir(), ".agents", "skills", "project-memory");

// 运行时要用的文件。evals/ 和 tests/ 不装——那是维护者用的。
const entries = ["SKILL.md", "CHANGELOG.md", "README.md", "LICENSE", "scripts", "templates", "references"];
const SKIP = new Set(["__pycache__", ".pytest_cache", ".ruff_cache"]);

function copy(name, from, to) {
  const s = path.join(from, name);
  const stat = fs.statSync(s);
  if (stat.isDirectory()) {
    if (SKIP.has(name)) return;
    fs.mkdirSync(path.join(to, name), { recursive: true });
    for (const child of fs.readdirSync(s)) copy(child, s, path.join(to, name));
  } else {
    if (name.endsWith(".pyc")) return;
    fs.copyFileSync(s, path.join(to, name));
  }
}

fs.mkdirSync(dest, { recursive: true });
for (const item of entries) {
  fs.statSync(path.join(src, item)); // 缺了就直接报错退出，不静默装一半
  copy(item, src, dest);
}
console.log("project-memory " + pkg.version + " 已装到 " + dest);
console.log("在项目里对智能体说「创建项目记忆功能」即可开始使用。");
