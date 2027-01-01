"""Synchronize a dedicated test clone, build and test one GitHub commit."""
import argparse
import json
import os
import platform
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def check_tree(sha=None):
    if git("status", "--porcelain=v1", "--untracked-files=all"):
        raise ValueError("工作区有未提交或未跟踪文件，请使用干净的测试目录")
    if sha is not None and git("rev-parse", "HEAD") != sha:
        raise ValueError("本地 HEAD 与目标 SHA 不一致")


def check_remote(branch, sha):
    ref = "refs/heads/" + branch
    if git("ls-remote", "--exit-code", "origin", ref).split() != [sha, ref]:
        raise ValueError("GitHub 分支头与目标 SHA 不符，请核对测试任务")


def sync(branch, sha):
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("请指定完整的 40 位 commit SHA")
    if not re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)[\w.-]+/[\w.-]+",
                        git("remote", "get-url", "origin").rstrip("/"), re.I):
        raise ValueError("origin 必须指向 GitHub 仓库")
    if git("symbolic-ref", "--short", "HEAD") != branch:
        raise ValueError("请在指定分支的独立本地测试克隆中运行")
    check_tree()
    git("fetch", "--no-tags", "origin")
    if git("rev-parse", "--symbolic-full-name", "@{upstream}") != "refs/remotes/origin/" + branch:
        raise ValueError("当前分支的上游与测试分支不符")
    ahead, behind = git("rev-list", "--left-right", "--count", "HEAD...@{upstream}").split()
    if int(ahead):
        raise ValueError("本地有未推送提交或分支已分叉")
    check_remote(branch, sha)
    if git("rev-parse", "@{upstream}") != sha:
        raise ValueError("抓取的提交与目标 SHA 不符")
    if int(behind):
        git("merge", "--ff-only", sha)
    check_tree(sha)


def run_suite(report, folder):
    env = os.environ.copy()
    venv = ROOT / ".venv"
    bin_dir = venv / ("Scripts" if os.name == "nt" else "bin")
    python = str(bin_dir / ("python.exe" if os.name == "nt" else "python"))
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    env.pop("PYTEST_ADDOPTS", None)
    env.update(PYTHONUTF8="1", PYTHONNOUSERSITE="1", QT_QPA_PLATFORM="offscreen",
               FBLF_CONFIG_DIR=str(folder / "config"), FAST_BLF_LOG_DIR=str(folder / "logs"),
               FBLF_NO_AUTO_UPDATE="1", FBLF_NO_RESTORE_WORKSPACE="1")

    def run(*command):
        step = {"command": list(command), "result": "failed"}
        report["steps"].append(step)
        print(shlex.join(command), flush=True)
        start = time.monotonic()
        with (folder / "verify.log").open("ab") as log:
            log.write(("\n>>> " + shlex.join(command) + "\n").encode())
            log.flush()
            offset = log.tell()
            rc = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        step.update(exit_code=rc, seconds=round(time.monotonic() - start, 2))
        if rc:
            raise RuntimeError(f"命令失败，退出码 {rc}，详见 verify.log")
        step["result"] = "passed"
        if "pytest" in command or "gui/main.py" in command:
            with (folder / "verify.log").open("rb") as log:
                log.seek(offset)
                for line in log:
                    if re.search(rb"\b[1-9]\d* skipped\b|[A-Z_]+_SKIP\b", line):
                        step["result"] = "incomplete"
                        report["skips"].append(command[-1])
                        break

    if not Path(python).is_file():
        run(sys.executable, "-m", "venv", ".venv")
    env.update(VIRTUAL_ENV=str(venv), PYO3_PYTHON=python,
               PATH=str(bin_dir) + os.pathsep + env["PATH"])
    run(python, "-m", "pip", "install", "maturin>=1.15,<2", "PySide6", "pytest", "python-can", "openpyxl")
    run("cargo", "test", "--locked", "-p", "fast_blf_core", "--", "--test-threads=1")
    wheels = folder / "wheels"
    run(python, "-m", "maturin", "build", "--locked", "--release", "--features",
        "extension-module", "--interpreter", python, "--out", str(wheels))
    wheel, = wheels.glob("*.whl")
    run(python, "-m", "pip", "install", "--force-reinstall", "--no-deps", str(wheel))
    run(python, "tests/acceptance.py")
    tests = sorted((ROOT / "tests").glob("test_*.py"))
    if not tests:
        raise ValueError("未发现回归测试")
    for test in tests:
        run(python, "-m", "pytest", "-q", test.relative_to(ROOT).as_posix())
    for suffix in ("", "-deep", "-config", "-fill", "-plot"):
        run(python, "gui/main.py", "--selftest" + suffix)


def verify(branch, sha):
    folder = Path(tempfile.mkdtemp(prefix="verify-"))
    path = folder / "report.json"
    print(f"报告与日志目录 {folder}", flush=True)
    report = dict(os=platform.platform(), arch=platform.machine(), branch=branch,
                  sha=sha, result="blocked", gui="未验证", steps=[], skips=[])
    try:
        original = Path(__file__).read_bytes()
        sync(branch, sha)
        if Path(__file__).read_bytes() != original:
            raise ValueError("同步更新了验证脚本，请用同一命令重新启动以加载目标提交的规则")
        report["head"] = git("rev-parse", "HEAD")
        report["result"] = "failed"
        run_suite(report, folder)
        check_tree(sha)
        check_remote(branch, sha)
        report["result"] = "incomplete" if report["skips"] else "passed"
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        report["error"] = str(exc)
        print(exc, file=sys.stderr)
    finally:
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"自动化 {report['result']} | 实机 GUI 未验证 | {path}")
    return int(report["result"] != "passed")


def summarize(paths):
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    if len({r["sha"] for r in reports}) != 1:
        raise ValueError("禁止汇总不同 SHA 的测试结果")
    if not re.fullmatch("[0-9a-f]{40}", reports[0]["sha"]):
        raise ValueError("报告中的 SHA 无效")
    for report in reports:
        if report["result"] == "passed" and (
            report.get("head") != report["sha"] or not report.get("steps")
            or report.get("skips") or any(s["result"] != "passed" for s in report["steps"])
        ):
            raise ValueError("报告缺少实际提交或通过证据")
    print("commit", reports[0]["sha"])
    print("| OS | 架构 | 自动化 | 实机 GUI | 命令与证据 |")
    print("| --- | --- | --- | --- | --- |")
    for r, path in zip(reports, paths):
        print(f"| {r['os']} | {r['arch']} | {r['result']} | {r['gui']} | {path} |")
    return int(any(r["result"] != "passed" for r in reports))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("branch", nargs="?")
    parser.add_argument("sha", nargs="?")
    parser.add_argument("--summary", nargs="+", type=Path, help="汇总同一 SHA 的 report.json")
    args = parser.parse_args()
    if args.summary and not (args.branch or args.sha):
        try:
            sys.exit(summarize(args.summary))
        except (KeyError, OSError, ValueError) as error:
            parser.error(str(error))
    if not args.branch or not args.sha or args.summary:
        parser.error("指定 <分支> <完整 SHA> 或 --summary <报告...>")
    sys.exit(verify(args.branch, args.sha))
