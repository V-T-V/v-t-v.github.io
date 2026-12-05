# -*- coding: utf-8 -*-
"""经纬系列 · 循读栏探针（六轮，2026-12-05）——循读态下循读栏与面板 / 左栏 / 底栏的几何关系，只量不看不判美丑，
每档宽度逐条断言，证据落盘（--facts 的 JSON 与 --shots 的截图）。

python tools/probe_readerbar.py SITE [W1,W2,...] [--h 740] [--assert] [--shots DIR] [--tag NAME] [--facts FILE] [--port N]

六站有循读栏（水道 / 霞客 / 西域 / 伽蓝 / 梦华 / 寰宇；旗舰与汉志 / 元和没有），逐站登记：开到「循读态」的深链哈希、
手机断点 bp、底栏高 foot、贴靠上界 bound（≤ bound 时栏贴在面板正下方、面板让出栏高；更宽的窗口栏在左栏与面板之间放得下，照旧）。
不加 --assert 只量不断言（给旧代码取基线）；默认 18 档：手机 320 360 390 480 600 720 900 + 桌面 901 960 1100 1200
1279 1280 1299 1300 1359 1360 1440（各站贴靠上界的两侧都在其中），窗高默认 740。

**窗高也是一维**：手机横过来（宽 568–932、高 320–430）顶栏 + 底栏 + 面板头 + 栏把面板挤到装不下自己的内容，740 高的矩阵够不到。
横屏矮窗另跑几遍（--h 320 / 375 / 390 / 412 / 430 / 500 / 501，档位见各轮链条）：高 ≤ 500 且在贴靠范围内是紧凑排版
（栏通栏一行、贴着底栏；面板不留卷次行、正文内边距减半），探针只认结果。500 是量出来的：不紧凑时栏折得最多的梦华
（390 宽五行 143px）窗高 481–485 正文不足一行，上界再低就留着一段读不了字的窗高。

  R1  栏与面板不相交
  R2  正文从顶滚到底扫 12 个滚位，任何滚位都没有文字行被栏压住——按行盒数（Range.getClientRects），不依赖各站的正文标签
      （寰宇的正文块是 div.rpara，按标签名数会漏）；跨在正文视口下沿上的那半行是被裁掉的，不算
  R3  栏整只在窗口内，不压页签 / 检索框 / 「纲目」开关 / 缩放控件 / 底栏 / 左栏；栏里的按钮与下拉框中心点命中自身
  R4  贴靠时（手机与窄桌面）面板上沿不动、高度不小于窗口的四成
  R5  关面板后 .rb-on 与栏的显示状态一致
  R6  贴靠时栏的竖中线落在面板的竖中线上（±2px）
  R7  全程无 pageerror
  R8  贴靠（≤ 上界）：面板底沿不低于栏的上沿；--rbh 等于栏高
  R9  宽桌面（> 上界）：面板底沿仍在底栏上沿（贴靠规则不起作用）
  R10 同一页内把窗口改到 390 / 1440 / 本档（窗高不变），贴靠状态与 --rbh 跟着变
  R11 面板装得下自己的内容：正文底沿不越出面板底沿（正文最小是上下内边距，装不下就溢出去、栏又盖回正文上）
  R12 正文可视高（去内边距）不小于一行字

本地服务缺则自起、跑完即杀（端口沿用系列约定，10000 与 10011–10110 永不碰）；--port 改测别处（旧代码的临时 worktree 起
serve_one.py，探针只认已应答的端口、不自起）——旧新两侧同一支探针量，A/B 的数才可比。
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)   # 后台重定向到文件时 Python 退回本地编码（GBK），日志须恒为 UTF-8
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # PORTAL
W = os.path.dirname(ROOT)                                           # 系列工作区根
PORTS = {"SDJW": 9300, "XXK": 9400, "LYGL": 9500, "YHJZ": 9600,
         "TPHY": 9700, "HSDZ": 9800, "MHJH": 9900, "XYJ": 10010}       # 10000 = 百度网盘，永不碰；10011–10110 是 Windows 保留段
# 每站：hash 开到循读态的深链 / bp 手机断点 / foot 底栏高 / bound 贴靠上界 / top 手机上面板上沿
CFG = {
    "SDJW": dict(port=9300, hash="#r=sjz-001", bp=900, foot=44, bound=1299, top=92),
    "XXK":  dict(port=9400, hash="#trip=t01&d=0", bp=900, foot=44, bound=1279, top=92),
    "XYJ":  dict(port=10010, hash="#r=1.0", bp=900, foot=44, bound=1279, top=92),
    "LYGL": dict(port=9500, hash="#m=read", bp=900, foot=44, bound=1279, top=92),
    "MHJH": dict(port=9900, hash="#m=read", bp=900, foot=44, bound=1359, top=92),
    "TPHY": dict(port=9700, hash="#read=jiangnanxi", bp=900, foot=52, bound=1359, top=64),
}
DEFAULT_W = "320,360,390,480,600,720,900,901,960,1100,1200,1279,1280,1299,1300,1359,1360,1440"
JS = """(pos) => {
  const R = e => { if (!e) return null; const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    return { x: r.left, y: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height, disp: cs.display }; };
  const $ = s => document.querySelector(s);
  const rb = $('#readerbar'), pb = $('#pbody');
  const rr = R(rb), pr = R($('#panel')), fr = R($('#fbar')), rl = R($('#rail')), pbR = R(pb);
  const inter = (p, q) => p && q ? Math.max(0, Math.min(p.r, q.r) - Math.max(p.x, q.x)) * Math.max(0, Math.min(p.b, q.b) - Math.max(p.y, q.y)) : 0;
  const covered = () => { if (!pb || !rr || !rr.w) return [];
    const box = pb.getBoundingClientRect(), tw = document.createTreeWalker(pb, NodeFilter.SHOW_TEXT), lines = new Map();
    for (let n; n = tw.nextNode();) {                       // 先按父元素的盒子粗筛（碰到栏的才逐行量），否则上千个文本节点逐个量行盒太慢
      const pe = n.parentElement, t = n.textContent.trim();
      if (!t || !pe || /^(SCRIPT|STYLE)$/.test(pe.tagName) || pe.dataset.rbDone) continue;
      pe.dataset.rbDone = "1";
      const er = pe.getBoundingClientRect();
      if (er.bottom <= box.top + 0.5 || er.top >= box.bottom - 0.5 || inter(er, rr) <= 0) continue;
      const rg = document.createRange(); rg.selectNodeContents(pe);
      for (const q of rg.getClientRects()) {
        if (q.width < 2 || q.height < 2 || q.bottom <= box.top + 0.5 || q.top >= box.bottom - 0.5) continue;   // 滚出正文视口的不算
        const v = { x: Math.max(q.left, box.left), y: Math.max(q.top, box.top), r: Math.min(q.right, box.right), b: Math.min(q.bottom, box.bottom) };
        if (inter(v, rr) > 0) lines.set(String(Math.round(q.top)), t.slice(0, 10));   // 行盒先裁到正文视口内，同一行的父子行盒只记一次
      }
    }
    pb.querySelectorAll("[data-rb-done]").forEach(e => delete e.dataset.rbDone);
    return [...lines.values()]; };
  const st0 = pb.scrollTop;
  if (pos >= 0) pb.scrollTop = pos;
  const cov = covered();
  const kids = rb ? [...rb.querySelectorAll('button, select')].filter(e => e.getBoundingClientRect().width > 0) : [];
  const hit = kids.map(k => { const q = k.getBoundingClientRect(), el = document.elementFromPoint(q.left + q.width / 2, q.top + q.height / 2);
    return el === k || k.contains(el); });
  const rows = rb ? new Set([...rb.children].filter(e => e.getBoundingClientRect().width > 0).map(e => Math.round(e.getBoundingClientRect().top / 8))).size : 0;
  const tg = $('#railtoggle'), pcs = getComputedStyle(pb);
  const res = { vw: innerWidth, vh: innerHeight, rb: rr, pr, fr, pb: pbR, rows, hit,
    rbPanel: inter(rr, pr), rbFoot: inter(rr, fr),
    rbRail: rl && rl.disp !== 'none' && rl.r > 0.5 ? inter(rr, rl) : 0,
    rbTabs: inter(rr, R($('#modes'))), rbSearch: inter(rr, R($('#searchwrap'))), rbZoom: inter(rr, R($('#map .leaflet-control-zoom'))),
    rbTog: tg && getComputedStyle(tg).display !== 'none' ? inter(rr, R(tg)) : 0,
    inWin: !!rr && rr.x >= -0.5 && rr.r <= innerWidth + 0.5 && rr.y >= -0.5 && rr.b <= innerHeight + 0.5,
    cov, rbHidden: rb ? rb.classList.contains('hidden') : null,
    ovf: pbR && pr ? Math.max(0, pbR.b - pr.b) : 0,                       // 正文底沿越出面板底沿多少（面板装不下自己的内容）
    textH: pb ? pb.clientHeight - parseFloat(pcs.paddingTop) - parseFloat(pcs.paddingBottom) : 0,
    lh: parseFloat(pcs.lineHeight) || parseFloat(pcs.fontSize) * 1.5,
    rbOn: document.body.classList.contains('rb-on'), rbh: parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--rbh')) || 0 };
  if (pos >= 0) pb.scrollTop = st0;
  return res;
}"""
AFTER = """() => { const r = document.getElementById('readerbar'); return { hidden: r.classList.contains('hidden'), w: r.getBoundingClientRect().width,
  rbOn: document.body.classList.contains('rb-on'), rbh: parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--rbh')) || 0,
  panel: document.getElementById('panel').classList.contains('open') }; }"""


def port_open(p):
    s = socket.socket()
    s.settimeout(0.6)
    try:
        return s.connect_ex(("127.0.0.1", p)) == 0
    finally:
        s.close()


def ensure_server(site, port, spawned):
    if port_open(port):
        return
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", os.path.join(W, site)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    spawned.append(proc)
    for _ in range(40):
        if port_open(port):
            return
        time.sleep(0.25)
    raise SystemExit("本地服务未起：%s:%d" % (site, port))


def bad_state(x, dock, h, foot):
    """一个状态下贴靠是否自洽（R1 / R8 / R9 / R11 / R12 的几何部分）——首测与 R10 改窗口后共用。"""
    if x["rbPanel"] > 0 or x["ovf"] > 0.5 or abs(x["rbh"] - x["rb"]["h"]) > 1 or x["cov"]:
        return True
    if dock:
        return x["pr"]["b"] > x["rb"]["y"] + 0.5 or x["textH"] < x["lh"] - 0.5
    return abs(x["pr"]["b"] - (h - foot)) > 0.5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("site")
    ap.add_argument("widths", nargs="?", default=DEFAULT_W)
    ap.add_argument("--h", type=int, default=740)
    ap.add_argument("--assert", action="store_true", dest="do_assert")
    ap.add_argument("--shots", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--facts", default="", help="逐档量数落成 JSON（提交说明与方法论里的数字从这里抄，不手算）")
    ap.add_argument("--port", type=int, default=0, help="改测别处（旧代码的临时 worktree）；给了就要求端口上已有服务在应答，不自起")
    a = ap.parse_args()
    c = CFG[a.site]
    bad_total = 0
    facts = []
    spawned = []
    try:
        if a.port:
            # 临时端口会被别的进程占（五轮：旧代码的服务绑不上、静默退出，请求打到人家那里吃了 4xx）——先确认应答的是自己这份
            import urllib.request
            try:
                code = urllib.request.urlopen("http://127.0.0.1:%d/index.html" % a.port, timeout=5).status
            except Exception as e:
                raise SystemExit("端口 %d 上没有应答：%s" % (a.port, str(e)[:100]))
            if code != 200:
                raise SystemExit("端口 %d 应答 %d，不是本站的入口页" % (a.port, code))
        else:
            ensure_server(a.site, c["port"], spawned)
        with sync_playwright() as p:
            br = p.chromium.launch(channel="chrome", headless=True, args=["--enable-unsafe-swiftshader"])
            for w in [int(x) for x in a.widths.split(",")]:
                ctx = br.new_context(viewport={"width": w, "height": a.h})
                pg = ctx.new_page()
                errs = []
                pg.on("pageerror", lambda e: errs.append(str(e)[:160]))
                rec = dict(site=a.site, w=w, h=a.h, port=a.port or c["port"])
                try:
                    pg.goto("http://127.0.0.1:%d/index.html%s" % (a.port or c["port"], c["hash"]), wait_until="domcontentloaded", timeout=60000)
                    pg.wait_for_timeout(1500)
                    pg.evaluate("document.querySelector('#boot .go').click()")
                    pg.wait_for_function("() => { const b = document.getElementById('panel'), r = document.getElementById('readerbar');"
                                         " return b && b.classList.contains('open') && r && !r.classList.contains('hidden'); }", timeout=12000)
                    pg.wait_for_timeout(2500)
                    phone, dock = w <= c["bp"], w <= c["bound"]
                    m = pg.evaluate(JS, -1)
                    top0 = m["pr"]["y"]
                    sh = pg.evaluate("() => { const b = document.getElementById('pbody'); return b.scrollHeight - b.clientHeight; }")
                    scan = [pg.evaluate(JS, round(sh * i / 11)) for i in range(12)]
                    worst = max(scan, key=lambda x: len(x["cov"]))
                    if a.shots:
                        os.makedirs(a.shots, exist_ok=True)
                        pg.evaluate("() => { document.getElementById('pbody').scrollTop = 0; }")
                        pg.wait_for_timeout(200)
                        rec["shot"] = os.path.join(a.shots, "%s%s-%d-read.png" % (a.site, a.tag, w))
                        pg.screenshot(path=rec["shot"])
                    rz_bad = []                     # R10：同一页内改窗口，贴靠状态须跟着变。矮窗一遍改到横屏常见的 844 宽（390 宽配矮窗不成比例）
                    for w2 in ((844, 1440, w) if a.h <= 500 else (390, 1440, w)) if a.do_assert else ():
                        pg.set_viewport_size({"width": w2, "height": a.h})
                        pg.wait_for_timeout(600)
                        x = pg.evaluate(JS, -1)
                        if bad_state(x, w2 <= c["bound"], a.h, c["foot"]):
                            rz_bad.append(w2)
                    pg.evaluate("document.querySelector('#pclose').click()")
                    pg.wait_for_timeout(900)
                    after = pg.evaluate(AFTER)
                    note = []
                    if a.do_assert and rz_bad:
                        note.append("R10 改窗口后贴靠状态不符（宽度 %s）" % rz_bad)
                    if a.do_assert and not m["rbHidden"]:
                        if m["rbPanel"] > 0:
                            note.append("R1 栏与面板相交 %.0fpx²" % m["rbPanel"])
                        if any(len(x["cov"]) for x in scan):
                            note.append("R2 有滚位压住文字行（最多 %d 行：%s）" % (len(worst["cov"]), json.dumps(worst["cov"][:2], ensure_ascii=False)))
                        if not m["inWin"]:
                            note.append("R3 栏越出窗口")
                        for k, v in (("底栏", m["rbFoot"]), ("左栏", m["rbRail"]), ("页签", m["rbTabs"]), ("检索框", m["rbSearch"]),
                                     ("缩放控件", m["rbZoom"]), ("纲目开关", m["rbTog"])):
                            if v:
                                note.append("R3 压%s %.0fpx²" % (k, v))
                        if not all(m["hit"]):
                            note.append("R3 按钮中心点未命中自身 %s" % m["hit"])
                        if phone and abs(top0 - c["top"]) > 0.5:
                            note.append("R4 面板上沿 %.0f 不是常值" % top0)
                        if dock and m["pr"]["h"] < 0.4 * a.h:
                            note.append("R4 面板高度 %.0f 不足窗口四成" % m["pr"]["h"])
                        if after["rbOn"] != (not after["hidden"] and after["w"] > 0):
                            note.append("R5 .rb-on 与栏的显示状态不一致")
                        if dock and m["rb"]["w"] and m["pr"]["w"]:      # 宽桌面的栏在面板左侧，本就不在面板正下方
                            off = (m["rb"]["x"] + m["rb"]["r"]) / 2 - (m["pr"]["x"] + m["pr"]["r"]) / 2
                            if abs(off) > 2:                             # 只核中线：栏可以比面板宽（寰宇 320 宽栏 316px、面板 288px）
                                note.append("R6 栏中线偏离面板中线 %.1fpx" % off)
                        if dock:
                            if m["pr"]["b"] > m["rb"]["y"] + 0.5:
                                note.append("R8 面板底沿 %.0f 低于栏上沿 %.0f" % (m["pr"]["b"], m["rb"]["y"]))
                            if abs(m["rbh"] - m["rb"]["h"]) > 1:
                                note.append("R8 --rbh %.0f ≠ 栏高 %.0f" % (m["rbh"], m["rb"]["h"]))
                            if m["textH"] < m["lh"] - 0.5:
                                note.append("R12 正文可视高 %.0fpx 不足一行（行高 %.1f）" % (m["textH"], m["lh"]))
                        else:
                            if abs(m["pr"]["b"] - (a.h - c["foot"])) > 0.5:
                                note.append("R9 宽桌面面板底沿 %.0f 不在底栏上沿 %d" % (m["pr"]["b"], a.h - c["foot"]))
                        if m["ovf"] > 0.5:
                            note.append("R11 正文底沿越出面板底沿 %.0fpx（面板装不下自己的内容）" % m["ovf"])
                        if errs:
                            note.append("R7 脚本错误 " + json.dumps(errs[:2], ensure_ascii=False))
                    rec.update(rb=m["rb"], panel=m["pr"], foot=m["fr"], pbody=m["pb"], rows=m["rows"], rbPanel=round(m["rbPanel"]),
                               rbRail=round(m["rbRail"]), rbFoot=round(m["rbFoot"]), covered=len(worst["cov"]), coveredEx=worst["cov"][:3],
                               hit=sum(m["hit"]), n=len(m["hit"]), textH=round(m["textH"], 1), lh=round(m["lh"], 1), ovf=round(m["ovf"], 1),
                               rbOn=m["rbOn"], rbh=m["rbh"], after=after, resizeBad=rz_bad, errors=errs[:3],
                               result=("FAIL" if note else "PASS") if a.do_assert else "量", note=note)
                    bad_total += bool(note)
                    f = lambda o: "[%d,%d → %d,%d]" % (o["x"], o["y"], o["r"], o["b"]) if o else "无"   # noqa: E731
                    print("%-5s %4d %s 栏%s 行%d 高%.0f | 面板%s 高%.0f | 栏∩面板 %.0f ∩左栏 %.0f px² | 12 滚位压文字行 最多 %d%s | 按钮 %d/%d | "
                          "rb-on %s --rbh %.0f | 正文可视高 %.0fpx 溢出 %.0f | 关面板后 栏%s rb-on %s%s" % (
                        a.site, w, rec["result"], f(m["rb"]), m["rows"], m["rb"]["h"], f(m["pr"]), m["pr"]["h"],
                        m["rbPanel"], m["rbRail"], len(worst["cov"]), ("（" + json.dumps(worst["cov"][:2], ensure_ascii=False) + "）") if worst["cov"] else "",
                        sum(m["hit"]), len(m["hit"]), m["rbOn"], m["rbh"], m["textH"], m["ovf"],
                        "隐去" if after["hidden"] or after["w"] == 0 else "仍显示", after["rbOn"],
                        ("  ← " + "；".join(note)) if note else ""), flush=True)
                except Exception as e:
                    bad_total += 1
                    rec.update(result="ERR", error=str(e)[:300])
                    print("%-5s %4d 探针异常：%s" % (a.site, w, str(e)[:200]), flush=True)
                facts.append(rec)
                ctx.close()
            br.close()
    finally:
        for proc in spawned:
            proc.terminate()
        if a.facts:
            os.makedirs(os.path.dirname(os.path.abspath(a.facts)), exist_ok=True)
            with open(a.facts, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(facts, fh, ensure_ascii=False, indent=1)
    print("%s %d 档宽度，不符 %d 条" % (a.site, len(facts), bad_total))
    sys.exit(1 if bad_total else 0)


if __name__ == "__main__":
    main()
