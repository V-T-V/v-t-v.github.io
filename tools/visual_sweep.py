# -*- coding: utf-8 -*-
"""经纬系列 · 主会话亲验扫视——只「取图」，不「看图」。

python tools/visual_sweep.py [--out DIR] [--only HHH,XXK] [--shots boot,map,read,xref,reader] [--vp WxH]

每站五屏（默认 1440×900，PNG 落盘不入库；--vp 换视口时文件名与日志键带 -WxH 后缀）：
  boot   序幕页（不点入图）
  map    入图主屏（点 #boot .go 后静置）
  read   详情深链（哈希格式逐站读自各站源码，不猜——METHOD「深链实测铁律」）
  xref   互查 / 桥页签
  reader 循读态（六轮起：循读栏浮在面板正文上的缺陷就藏在这一屏，详情深链够不到；没有循读栏的站不出这一屏）
同时采集每屏的 pageerror / console.error / 序幕门状态（进屏前；点击后须消隐否则记错）/ 被截文字 /
可点元素核对（缩放按钮 · 页签 · 检索框被谁压住、页签折行；五轮起另核手机「纲目」开关与「关着的面板留在屏内」；
六轮起循读栏不得压着面板、栏里的按钮与下拉框同列核对）到 <out>/_log.json
（多次运行按屏合并）——确定性旁证，与看图互证。抽屉开合本身的状态机另见 tools/probe_drawer.py，
循读栏贴靠的逐档断言另见 tools/probe_readerbar.py。

看图与下结论一律由主会话用 Read 逐张完成（视觉铁律 2026-11-24：不走 MCP、不转述）。
本地服务缺则自起、跑完即杀；单屏失败只记日志，不拖垮全场。
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.parse

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # PORTAL
W = os.path.dirname(ROOT)                                           # 系列工作区根

# (目录, 端口, read 哈希, xref 哈希, xref 入图后点击的选择器, 点击文本, 滚动到, 循读态哈希——没有循读栏的站留空)
STATIONS = [
    ("HHH",  9200,  "#mode=舆图&p=huguang&fu=武昌府", "",                 "#xrevlink", "", "", ""),
    ("SDJW", 9300,  "#r=sjz-001",                    "",                 "",          "互文", "", "#r=sjz-001"),
    ("XXK",  9400,  "#trip=t01&d=0",                 "#m=fy",            "",          "", "", "#trip=t01&d=0"),
    ("LYGL", 9500,  "#gl=永宁寺",                    "#m=stats",         "",          "引水经注", "", "#m=read"),
    ("YHJZ", 9600,  "#dao=guannei&zhou=京兆府",      "#xref=han",        "",          "", "", ""),
    ("TPHY", 9700,  "#dao=jiangnanxi&zhou=洪州",     "#mode=duizhao&xr=yh", "",       "", "", "#read=jiangnanxi"),
    ("HSDZ", 9800,  "#bu=sili&jun=京兆尹",           "#xref=yh",         "",          "", "", ""),
    ("MHJH", 9900,  "#men=南薰門",                   "#m=stats",         "",          "", "#hybox", "#m=read"),
    ("XYJ",  10010, "#g=阿耆尼国",                   "#m=qg",            "",          "", "", "#r=1.0"),  # 10000 被百度网盘常驻占用
]

# 序幕门状态：gone 已移除 / hidden 或 transparent 已放行 / active 待点 /
# covered:xxx 按钮被 xxx 压住（真缺陷——用户同样点不到）
BOOT_STATE = """() => {
  const b = document.getElementById('boot');
  if (!b) return 'gone';
  const s = getComputedStyle(b);
  if (s.display === 'none' || s.visibility === 'hidden') return 'hidden';
  if (parseFloat(s.opacity) < 0.05) return 'transparent';
  const g = b.querySelector('.go');
  if (g) {
    const r = g.getBoundingClientRect();
    const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (el && !g.contains(el) && !b.contains(el))
      return 'covered:' + (el.id ? '#' + el.id : el.className || el.tagName);
  }
  return 'active';
}"""
BOOT_GONE = """() => {
  const b = document.getElementById('boot');
  if (!b) return true;
  const s = getComputedStyle(b);
  return s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) < 0.05;
}"""

CLICK_TEXT = """(t) => {
  const c = [...document.querySelectorAll('button, a, [role=tab], li, span')]
    .filter(e => e.children.length < 4)
    .map(e => [e, e.textContent.replace(/\\s+/g, '')])
    .filter(([e, s]) => s === t || s.endsWith(t))
    .sort((a, b) => a[0].textContent.length - b[0].textContent.length);
  if (c.length) { c[0][0].click(); return c[0][0].outerHTML.slice(0, 120); }
  return null;
}"""

# 被截文字：单行 nowrap + overflow 裁切且内容确实溢出
CLIPPED = """() => [...document.querySelectorAll('body *')]
  .filter(e => e.children.length === 0 && e.textContent.trim().length > 3
            && e.scrollWidth > e.clientWidth + 2 && e.clientWidth > 0 && !e.title
            && !getComputedStyle(e).textOverflow.includes('ellipsis')      // 带省略号/title 的是有意截断
            && ['hidden', 'clip'].includes(getComputedStyle(e).overflow.replace(/ visible.*$/, '')))
  .slice(0, 8)
  .map(e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + String(e.className).split(' ')[0])
            + ' 「' + e.textContent.trim().slice(0, 14) + '」')"""

FACTS = """() => ({
    title: document.title, hash: location.hash,
    leaflet: document.querySelectorAll('.leaflet-container').length,
    mlgl: document.querySelectorAll('.maplibregl-map').length
})"""

# 可点元素核对：被浮层整个盖住的元素，截图里只是「那里没有它」，看图不报警——八站的缩放按钮自建站起就点不到，
# 三轮整屏扫视全没看出来（2026-12-04）。缩放按钮 / 页签 / 检索框逐个取中心点 elementFromPoint，顶上须是自己人；
# 页签同一行顶边须齐、高度须匀（CJK 逐字可断，行宽一挤两字页签就被压成上下两行）。
# 已开面板盖住缩放按钮不算错（手机上面板本就是整幅）；盖住页签仍是错（一轮缺陷 1：面板通栏到顶）。
# 五轮（2026-12-04）再加三条：手机「纲目」抽屉开关同列核对、面板关着时开关必须在、关着的面板不得留在屏内
# （寰宇 ≤900 面板加宽后只右移 510px，窗宽 527–900 之间大半留在屏内压着地图——探针量出来的，看图也未必当回事）。
# bp = 该站的手机断点（旗舰没有抽屉，传 null 即不做开关两条）。
HIT = """(bp) => {
  const out = [], inside = (e, t) => t && (e === t || e.contains(t) || t.contains(e));
  const cover = t => { const a = t && t.closest('[id]'); return a ? '#' + a.id : (t ? t.tagName.toLowerCase() : '窗口外'); };
  const pn = document.getElementById('panel'), tg = document.getElementById('railtoggle'), rb = document.getElementById('readerbar');
  for (const e of document.querySelectorAll('#map .leaflet-control-zoom a, #modes button, #modes a, #search, #railtoggle, #readerbar button, #readerbar select')) {
    const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    // 开关在面板开着时按设计隐去（opacity 0）：不算「被压住」
    if (!r.width || cs.visibility === 'hidden' || cs.display === 'none' || (e.id === 'railtoggle' && parseFloat(cs.opacity) < .05)) continue;
    const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (inside(e, t)) continue;
    if ((e.closest('.leaflet-control-zoom') || e.id === 'railtoggle') && pn && pn.classList.contains('open') && t && pn.contains(t)) continue;
    out.push((e.closest('#readerbar') ? '循读栏 ' : '') + (e.id ? '#' + e.id : e.textContent.trim().slice(0, 4) || e.className) + ' 被 ' + cover(t) + ' 压住');
  }
  const closed = pn && !pn.classList.contains('open');
  if (bp && innerWidth <= bp && closed && (!tg || getComputedStyle(tg).display === 'none' || parseFloat(getComputedStyle(tg).opacity) < .05))
    out.push('手机上没有纲目开关');
  // 各屏都在动作走完之后才核对，面板不在滑动途中
  if (closed) {
    const pr = pn.getBoundingClientRect(), pcs = getComputedStyle(pn);
    const hidden = pcs.display === 'none' || pcs.visibility === 'hidden' || parseFloat(pcs.opacity) < .02;
    if (!hidden && pr.width > 0 && pr.left < innerWidth - 1 && pr.right > 1 && pr.top < innerHeight - 1 && pr.bottom > 1)
      out.push('关着的面板留在屏内 [' + [pr.left, pr.top, pr.right, pr.bottom].map(Math.round).join(',') + ']');
  }
  // 六轮（2026-12-05）再加一条：循读栏显示着时不得压着面板——手机上栏浮在整幅面板的正文上（建站起如此，五轮收尾记下「压约三行字」），
  // 整屏截图里只是面板下部多了一条控件，看图未必当回事；栏里的按钮 / 下拉框已并入上面的中心点核对。只有六个姊妹站有循读栏。
  if (rb && !rb.classList.contains('hidden') && pn && pn.classList.contains('open')) {
    const a = rb.getBoundingClientRect(), b = pn.getBoundingClientRect();
    if (a.width > 0 && Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0.5 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0.5)
      out.push('循读栏压着面板 [' + [a.left, a.top, a.right, a.bottom].map(Math.round).join(',') + ']');
  }
  const tabs = [...document.querySelectorAll('#modes button, #modes a')].filter(e => e.getBoundingClientRect().width);
  if (tabs.length) {
    const rs = tabs.map(e => e.getBoundingClientRect()), hs = rs.map(r => r.height);
    if (Math.max(...rs.map(r => r.top)) - Math.min(...rs.map(r => r.top)) > 2 || Math.max(...hs) > Math.min(...hs) * 1.6)
      out.push('页签折行（' + tabs.map(e => e.textContent.trim().slice(0, 4)).join('·') + '）');
  }
  return out;
}"""
# 各站手机断点（纲目收成抽屉的那一档）；旗舰不在表内
PHONE_BP = {"SDJW": 900, "XXK": 900, "LYGL": 900, "YHJZ": 720, "TPHY": 900, "HSDZ": 720, "MHJH": 900, "XYJ": 900}


def port_open(p):
    s = socket.socket()
    s.settimeout(0.6)
    try:
        return s.connect_ex(("127.0.0.1", p)) == 0
    finally:
        s.close()


def ensure_server(d, port, spawned):
    if port_open(port):
        return
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1",
                             "--directory", os.path.join(W, d)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    spawned.append(proc)
    for _ in range(40):
        if port_open(port):
            return
        time.sleep(0.25)
    raise SystemExit("本地服务未起：%s:%d" % (d, port))


def shoot(ctx, base, hsh, enter, click_sel, click_text, scroll_sel, settle, out, rec):
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)[:200]))
    page.on("console", lambda m: errs.append("console.error: " + m.text[:200]) if m.type == "error" else None)
    url = base + "index.html" + urllib.parse.quote(hsh, safe="#&=")
    page.goto(url, wait_until="load", timeout=60000)
    page.wait_for_timeout(1800)
    if enter:
        st = page.evaluate(BOOT_STATE)
        if st.startswith("covered"):
            errs.append("序幕门按钮被 %s 压住（用户点不到）" % st[8:])
        if st == "active" or st.startswith("covered"):
            page.evaluate("document.querySelector('#boot .go').click()")
            try:
                page.wait_for_function(BOOT_GONE, timeout=9000)
            except Exception:
                errs.append("序幕门点击后 9s 仍未消隐")
            page.wait_for_timeout(1500)
            if hsh:  # 序幕门之后重放哈希：各站 applyHash 监听 hashchange，重放幂等
                page.evaluate("window.dispatchEvent(new HashChangeEvent('hashchange'))")
        else:
            page.wait_for_timeout(1200)
        page.wait_for_timeout(settle)
        if click_sel:
            try:
                page.click(click_sel, timeout=3000)
            except Exception as e:
                errs.append("click_sel 失败 %s: %s" % (click_sel, str(e)[:120]))
            page.wait_for_timeout(2500)
        if click_text:
            hit = page.evaluate(CLICK_TEXT, click_text)
            if not hit:
                errs.append("click_text 未命中: %s" % click_text)
            page.wait_for_timeout(2500)
        if scroll_sel:
            page.evaluate("(s) => { const e = document.querySelector(s); if (e) e.scrollIntoView({block: 'start'}); }",
                          scroll_sel)
            page.wait_for_timeout(900)
    if enter:  # 可点元素核对（被整个盖住的元素在截图里是隐形的）
        for h in page.evaluate(HIT, PHONE_BP.get(rec["_tag"].split("/")[0].split("-")[0])):
            errs.append("可点元素：" + h)
    page.screenshot(path=out)
    facts = page.evaluate(FACTS)
    clipped = page.evaluate(CLIPPED)
    rec.update({"url": url, "facts": facts, "boot_state": st if enter else "boot-shot", "clipped": clipped})
    rec.setdefault("errors", [])
    rec["errors"] = rec["errors"][:0] + errs
    # gate = 进屏「前」的序幕门状态（active 可点 / covered 被压住 / 无门）；点击后是否消隐另由 BOOT_GONE 把关，
    # 不消隐会记进 errs——所以入图屏显示 gate=active 是常态，不是序幕没退
    print("%-14s errs=%d gate=%s clipped=%d %s" % (
        rec["_tag"], len(errs), rec["boot_state"], len(clipped), json.dumps(facts, ensure_ascii=False)), flush=True)
    for c in clipped:
        print("      clipped: " + c, flush=True)
    page.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(W, "_accept", "sweep"))
    ap.add_argument("--only", default="")
    ap.add_argument("--shots", default="boot,map,read,xref,reader")
    ap.add_argument("--channel", default="chrome")
    ap.add_argument("--vp", default="1440x900", help="视口 WxH；非默认值时文件名与日志键带后缀，如 -1100x800")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    only = set(x for x in a.only.split(",") if x)
    shots = [s for s in a.shots.split(",") if s]
    vw, vh = (int(x) for x in a.vp.lower().split("x"))
    vsfx = "" if (vw, vh) == (1440, 900) else "-%dx%d" % (vw, vh)
    logp = os.path.join(a.out, "_log.json")
    log = {}
    if os.path.exists(logp):
        with open(logp, encoding="utf-8") as f:
            log = json.load(f)
    spawned = []
    plan = []  # (tag, base, hash, enter, csel, ctx, scr, settle, out)
    for d, port, rh, xh, csel, ctx_, scr, rhash in STATIONS:
        if only and d not in only:
            continue
        base = "http://127.0.0.1:%d/" % port
        o = lambda s: os.path.join(a.out, "%s-%s%s.png" % (d, s, vsfx))  # noqa: E731
        if "boot" in shots:
            plan.append((d + "/boot" + vsfx, base, "", False, "", "", "", 2500, o("boot"), port))
        if "map" in shots:
            plan.append((d + "/map" + vsfx, base, "", True, "", "", "", 6500, o("map"), port))
        if "read" in shots and rh:
            plan.append((d + "/read" + vsfx, base, rh, True, "", "", "", 4500, o("read"), port))
        if "xref" in shots and (xh or csel or ctx_):
            plan.append((d + "/xref" + vsfx, base, xh, True, csel, ctx_, scr, 3500, o("xref"), port))
        if "reader" in shots and rhash:
            plan.append((d + "/reader" + vsfx, base, rhash, True, "", "", "", 4500, o("reader"), port))
    try:
        with sync_playwright() as p:
            browser = None
            for ch in (a.channel, "msedge", "chrome"):
                try:
                    browser = p.chromium.launch(channel=ch, headless=True, args=["--enable-unsafe-swiftshader"])
                    break
                except Exception as e:
                    print("启动 %s 失败：%s" % (ch, str(e)[:100]), flush=True)
            if not browser:
                raise SystemExit("无可用浏览器")
            cur = None
            for tag, base, hsh, enter, csel, ctx_, scr, settle, out, port in plan:
                d = tag.split("/")[0]
                if d != cur:
                    if cur is not None:
                        ctx.close()
                    ensure_server(d, port, spawned)
                    ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=1)
                    cur = d
                rec = log.setdefault(tag, {"_tag": tag})
                rec["_tag"] = tag
                try:
                    shoot(ctx, base, hsh, enter, csel, ctx_, scr, settle, out, rec)
                except Exception as e:  # 单屏失败只记日志
                    rec.setdefault("errors", []).append("SHOT FAILED: " + str(e)[:300])
                    print("%-14s SHOT FAILED: %s" % (tag, str(e)[:200]), flush=True)
            if cur is not None:
                ctx.close()
            browser.close()
    finally:
        for proc in spawned:
            proc.terminate()
        with open(logp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(log, f, ensure_ascii=False, indent=1, sort_keys=True)
    bad = {k: v for k, v in log.items() if v.get("errors")}
    clip = {k: v for k, v in log.items() if v.get("clipped")}
    print("\n合计 %d 屏：有报错/未命中 %d 屏，有被截文字 %d 屏" % (len(log), len(bad), len(clip)), flush=True)
    for k in sorted(bad):
        for e in bad[k]["errors"]:
            print("  [%s] %s" % (k, e), flush=True)


if __name__ == "__main__":
    main()
