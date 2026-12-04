# -*- coding: utf-8 -*-
"""经纬系列 · 纲目抽屉探针（五轮，2026-12-04）——只量不看不判美丑，每档宽度逐条断言，证据落盘（_facts<tag>.json 与截图）。

python tools/probe_drawer.py SITE W1,W2,... [--h 740] [--hd 800] [--shots DIR] [--tag NAME]

八站的手机断点各不相同（模板四站与伽蓝 / 梦华 / 寰宇 900，汉志 / 元和 720），左缘、栏结构、取景方式也各不相同，
逐站写在 CFG 里；新站的抽屉照此登记。默认取 15 档：手机 320 360 390 480 600 720 900 + 桌面 901 960 1000 1024 1050 1100 1280 1440
（901–1100 是四轮取样漏掉的一段：缩放控件正是在这段里被检索框压住）。

断点以下（手机）：
  D1  开关显示、整只在窗内、中心点可点
  D2  左栏默认整条在屏外
  D3  开关不压页签 / 检索框 / 缩放控件（矩形不相交）
  D4  点开关 → 拉出：左栏贴左缘、不越窗；开关挪到抽屉右沿外且可点；抽屉内首个可见行可点；栏标题整只在抽屉内
  D4z 与抽屉相交的缩放控件不得浮在抽屉之上（寰宇 #map 不自成层叠上下文时出过：控件盖住栏标题）
  D5  再点 → 收起（左栏回到屏外）
  D6  拉出后点抽屉外的空白地图 → 收起
  D7  拉出后点条目 → 面板开、抽屉收、开关隐去（opacity 0 + pointer-events none）、哈希变
  D7f 取景落位：从抽屉里选中条目后，取景留白须是基础值（左 24 / 右 12——面板必开、抽屉随即收，不按抽屉或挪到抽屉右沿的
      开关让位；寰宇实测按开关让位时留白 282px，一道的州印挤在右侧 96px 窄带里）。范围取景的站读 fitBounds / flyToBounds
      的留白；点目标飞行的站读选中标签的落点，须在窗口中央带
  D8  关面板 → 开关回来、可点
  D9  缩放两个按钮中心点可点（抽屉开着时被抽屉盖住是设计使然，不在此断言内）
  D11 指北针不被折成两行的标题栏压住（汉志 / 元和）
断点以上（桌面）：开关不显示；左栏照常驻留
全档：D0 页签 / 检索框中心点可点、页签不折行（承四轮 HIT 断言）；D10 关着的面板不得留在屏内（寰宇 ≤900 右移不净）；
      全程无 pageerror / console.error / 本站文件请求失败
"""
import argparse, json, os, sys

from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")     # 后台重定向到文件时 Python 退回本地编码（GBK），日志须恒为 UTF-8
PORTS = {"SDJW": 9300, "XXK": 9400, "LYGL": 9500, "YHJZ": 9600,
         "TPHY": 9700, "HSDZ": 9800, "MHJH": 9900, "XYJ": 10010}       # 10000 = 百度网盘，永不碰；10011–10110 是 Windows 保留段
# 每站：bp 手机断点 / item 抽屉里「点下去会开面板」的条目 / pre 条目藏在折叠分卷里时先点这一行展开 / first 拉开后头一个看得见的行
#       pclose 关面板 / title 栏标题 / gx 手机抽屉左缘 x / rx 桌面左栏左缘 x / frame D7f 的取法 / hash 选条目后哈希须变
#       north 有指北针且手机上标题栏折两行
CFG = {
    "SDJW": dict(bp=900, item="#raillist .trow", pclose="#pclose", title="#railtitle"),
    "XXK": dict(bp=900, item="#raillist .trow", pclose="#pclose", title="#railtitle"),
    "XYJ": dict(bp=900, item="#raillist .ritem", pclose="#pclose", title="#railtitle"),
    "LYGL": dict(bp=900, item="#raillist .trow[data-id]", pclose="#pclose", title="#railtitle",
                 pre="#raillist .rvol[data-vol='1']", first="#raillist .rvol", frame="#map .galab.hl"),
    "MHJH": dict(bp=900, item="#raillist .trow[data-id]", pclose="#pclose", title="#railtitle",
                 pre="#raillist .rvol[data-vol='2']", first="#raillist .rvol", frame="#map .jielab.hl"),
    "TPHY": dict(bp=900, item="#raillist .ri", pclose="#pclose", title="#railtitle",
                 first="#raillist .ri", hash=False, gx=16, rx=16, frame="pads"),   # 点道即开面板、抽屉即收，州名录在面板里
    "HSDZ": dict(bp=720, item="#raillist .ri-bu", pclose="#pclose", title="#railtitle", first="#raillist .ri",
                 gx=10, rx=18, frame="pads", north=True),
    "YHJZ": dict(bp=720, item="#raillist .ri-dao", pclose="#pclose", title="#railtitle", first="#raillist .ri",
                 gx=10, rx=18, frame="pads", north=True),
}
RECT = """(sel) => { const e = document.querySelector(sel); if (!e) return null;
  const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
  return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height,
           disp: cs.display, vis: cs.visibility, op: cs.opacity, pe: cs.pointerEvents }; }"""
HITEL = """([x, y]) => { const t = document.elementFromPoint(x, y); if (!t) return '窗口外';
  const a = t.closest('[id]'); return a ? '#' + a.id : t.tagName; }"""
# 元素中心点顶上是不是它自己人（或它的子孙 / 祖宗）
OWN = """([sel, x, y]) => { const e = document.querySelector(sel), t = document.elementFromPoint(x, y);
  return !!t && (e === t || e.contains(t) || t.contains(e)); }"""
# 承 visual_sweep 的 HIT：页签 / 检索框被谁压住、页签折行
HIT0 = """() => { const out = [];
  for (const e of document.querySelectorAll('#modes button, #modes a, #search')) {
    const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    if (!r.width || cs.visibility === 'hidden' || cs.display === 'none') continue;
    const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (t && (e === t || e.contains(t) || t.contains(e))) continue;
    const a = t && t.closest('[id]');
    out.push((e.id ? '#' + e.id : e.textContent.trim().slice(0, 4)) + ' 被 ' + (a ? '#' + a.id : t && t.tagName) + ' 压住');
  }
  const tabs = [...document.querySelectorAll('#modes button, #modes a')].filter(e => e.getBoundingClientRect().width);
  if (tabs.length) { const rs = tabs.map(e => e.getBoundingClientRect());
    if (Math.max(...rs.map(r => r.top)) - Math.min(...rs.map(r => r.top)) > 2 || Math.max(...rs.map(r => r.height)) > Math.min(...rs.map(r => r.height)) * 1.6)
      out.push('页签折行'); }
  return out; }"""
ST = """() => ({
  open: document.body.classList.contains('rail-open'), pn: document.getElementById('panel').classList.contains('open'),
  hash: location.hash })"""
# 点外的落点：只落在空白地图处——不含可点的标记 / 折线（伽蓝 480 宽点在一座寺上，面板被点开，后续步骤跟着错位）
MAP_PT = """() => { for (let y = innerHeight * .55; y < innerHeight - 60; y += 20)
  for (let x = innerWidth - 30; x > innerWidth * .6; x -= 20) {
    const t = document.elementFromPoint(x, y);
    if (t && t.closest('#map') && !t.closest('path, circle, ellipse, rect, .leaflet-interactive, .leaflet-marker-icon, .leaflet-tooltip')) return [x, y]; }
  return null; }"""
ZOOM_HIT = """() => [...document.querySelectorAll('#map .leaflet-control-zoom a')].map(a => {
  const r = a.getBoundingClientRect(); if (!r.width) return null;
  const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return t && t.closest('.leaflet-control-zoom') ? null : (a.textContent.trim() + ' 被 ' + (t && t.closest('[id]') ? '#' + t.closest('[id]').id : t && t.tagName) + ' 压住'); }).filter(Boolean)"""
# 关着的面板不得留在屏内（display / visibility / opacity 之一藏起，或整只在窗外，才算收起）
CLOSED = """() => { const p = document.getElementById('panel'); if (!p) return null;
  const cs = getComputedStyle(p), r = p.getBoundingClientRect();
  const hidden = cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < .02;
  const vis = !hidden && r.width > 0 && r.left < innerWidth - 1 && r.right > 1 && r.top < innerHeight - 1 && r.bottom > 1;
  return vis ? [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)] : null; }"""
# 取证：Leaflet 一就绪就包一层 fitBounds / flyToBounds，记下每次范围取景传入的留白（paddingTopLeft / paddingBottomRight）
PADSPY = """window.__pads = [];
Object.defineProperty(window, 'L', { configurable: true, set(v) { delete window.L; window.L = v;
  ['fitBounds', 'flyToBounds'].forEach(k => { const orig = v.Map.prototype[k];
    v.Map.prototype[k] = function (b, o) { window.__pads.push(o && o.paddingTopLeft ? [o.paddingTopLeft, o.paddingBottomRight] : null); return orig.call(this, b, o); }; }); } });"""


def inside(a, b, tol=1.0):          # a 整只在 b 内
    return a["l"] >= b["l"] - tol and a["t"] >= b["t"] - tol and a["r"] <= b["r"] + tol and a["b"] <= b["b"] + tol


def cx(b): return b["l"] + b["w"] / 2
def cy(b): return b["t"] + b["h"] / 2


def hit_center(page, sel, b):
    return page.evaluate(OWN, [sel, cx(b), cy(b)])


def apart(a, b):                    # 两矩形不相交
    return not a or not b or a["r"] <= b["l"] or b["r"] <= a["l"] or a["b"] <= b["t"] or b["b"] <= a["t"]


def shot(page, shots, name):
    if shots: page.screenshot(path=os.path.join(shots, name))


def run(page, site, W, H, shots):
    c = CFG[site]; gx = c.get("gx", 0)
    errs, facts = [], {}
    page.set_viewport_size({"width": W, "height": H})
    page.goto("http://127.0.0.1:%d/index.html" % PORTS[site], wait_until="domcontentloaded", timeout=60000)   # 不等 load：瓦片来自外网，时快时慢
    page.wait_for_timeout(1500)
    page.evaluate("document.querySelector('#boot .go').click()")
    page.wait_for_function("() => { const b = document.getElementById('boot'); return !b || getComputedStyle(b).opacity < .05 || getComputedStyle(b).display === 'none'; }", timeout=9000)
    page.wait_for_timeout(2500)
    if page.evaluate(ST)["pn"]:       # 汉志 / 元和入图即开总览面板：先关，以下各步都从「面板关着」起
        page.evaluate("document.querySelector(%s).click()" % json.dumps(c["pclose"])); page.wait_for_timeout(900)
    win = {"l": 0, "t": 0, "r": W, "b": H}
    tg = page.evaluate(RECT, "#railtoggle"); rail = page.evaluate(RECT, "#rail")
    zoom = page.evaluate(RECT, "#map .leaflet-control-zoom")
    phone = W <= c["bp"]
    facts.update(tg=tg, rail=rail, tab=page.evaluate(RECT, "#modes"), srch=page.evaluate(RECT, "#search"), zoom=zoom)

    # ── 全档 ──
    for x in page.evaluate(HIT0): errs.append("D0 " + x)
    if not page.evaluate(ST)["pn"]:
        cp = page.evaluate(CLOSED)
        if cp: errs.append("D10 关着的面板留在屏内 %s" % cp)
        facts["closed_panel"] = cp
    if phone:
        if not tg or tg["disp"] == "none":
            errs.append("D1 开关未显示"); return errs, facts
        if not inside(tg, win): errs.append("D1 开关越出窗口")
        if not hit_center(page, "#railtoggle", tg): errs.append("D1 开关中心点被压 %s" % page.evaluate(HITEL, [cx(tg), cy(tg)]))
        if rail["r"] > gx + 0.5: errs.append("D2 左栏默认未收净 right=%.1f" % rail["r"])
        for nm, o in (("页签", facts["tab"]), ("检索框", facts["srch"]), ("缩放", zoom)):
            if o and o["disp"] != "none" and not apart(tg, o): errs.append("D3 开关压%s" % nm)
        if c.get("north"):            # D11 指北针在标题栏之下
            hd, no = page.evaluate(RECT, "header"), page.evaluate(RECT, ".north")
            facts["north"], facts["header"] = no, hd
            if no and no["disp"] != "none":
                if hd and no["t"] < hd["b"] - 0.5: errs.append("D11 指北针被标题栏压住 north.top=%.0f header.bottom=%.0f" % (no["t"], hd["b"]))
                if not inside(no, win): errs.append("D11 指北针越出窗口")
        shot(page, shots, "%s-%d-1默认.png" % (site, W))
        # D4 拉出
        page.mouse.click(cx(tg), cy(tg)); page.wait_for_timeout(500)
        if not page.evaluate(ST)["open"]: errs.append("D4 点开关后未拉出")
        rail = page.evaluate(RECT, "#rail"); tg2 = page.evaluate(RECT, "#railtoggle")
        facts.update(rail_open=rail, tg_open=tg2)
        if abs(rail["l"] - gx) > 1 or rail["r"] > W + .5: errs.append("D4 抽屉位置 %s" % rail)
        if not hit_center(page, "#railtoggle", tg2): errs.append("D4 拉出后开关不可点 %s" % page.evaluate(HITEL, [cx(tg2), cy(tg2)]))
        if abs(tg2["l"] - (rail["r"] + 4)) > 1.5: errs.append("D4 开关未贴抽屉右沿 tg.l=%.1f rail.r=%.1f" % (tg2["l"], rail["r"]))
        fs = c.get("first", c["item"])
        it = page.query_selector(fs)
        if it and it.bounding_box():
            ib = it.bounding_box()
            if not page.evaluate(OWN, ["#rail", ib["x"] + ib["width"] / 2, ib["y"] + ib["height"] / 2]):
                errs.append("D4 抽屉内条目不可点 %s" % page.evaluate(HITEL, [ib["x"] + ib["width"] / 2, ib["y"] + ib["height"] / 2]))
        else:
            errs.append("D4 抽屉内无条目 %s" % fs)
        ti = page.evaluate(RECT, c["title"])
        if ti and not (inside(ti, rail) and inside(ti, win)): errs.append("D4 栏标题不在抽屉内 %s" % ti)
        # D4z：缩放控件与抽屉相交时，按钮中心点顶上须是抽屉（控件浮在抽屉之上 = 盖住栏标题）
        zo = page.evaluate(RECT, "#map .leaflet-control-zoom")
        facts["zoom_open"] = zo
        if not apart(zo, rail):
            for za in page.query_selector_all("#map .leaflet-control-zoom a"):
                zb = za.bounding_box()
                if zb and page.evaluate("([x,y]) => { const t = document.elementFromPoint(x,y); return t && t.closest('.leaflet-control-zoom'); }", [zb["x"] + zb["width"] / 2, zb["y"] + zb["height"] / 2]):
                    errs.append("D4 缩放控件浮在抽屉之上 %s" % page.evaluate(HITEL, [zb["x"] + zb["width"] / 2, zb["y"] + zb["height"] / 2]))
        shot(page, shots, "%s-%d-2拉出.png" % (site, W))
        # D5 再点收起
        page.mouse.click(cx(tg2), cy(tg2)); page.wait_for_timeout(500)
        if page.evaluate(ST)["open"]: errs.append("D5 再点未收起")
        if page.evaluate(RECT, "#rail")["r"] > gx + 0.5: errs.append("D5 收起后左栏仍在屏内")
        # D6 点外收起
        page.mouse.click(cx(tg), cy(tg)); page.wait_for_timeout(500)
        pt = page.evaluate(MAP_PT)
        if not pt: errs.append("D6 找不到地图空白落点")
        else:
            page.mouse.click(pt[0], pt[1]); page.wait_for_timeout(500)
            if page.evaluate(ST)["open"]: errs.append("D6 点抽屉外未收起")
        # D7 点条目
        page.mouse.click(cx(tg), cy(tg)); page.wait_for_timeout(500)
        page.evaluate("window.__pads.length = 0")       # 从这里起的取景才算「选中条目」的
        if c.get("pre"):
            pr = page.query_selector(c["pre"]); pb0 = pr.bounding_box() if pr else None
            if pb0:
                page.mouse.click(pb0["x"] + pb0["width"] / 2, pb0["y"] + pb0["height"] / 2); page.wait_for_timeout(300)
        it = page.query_selector(c["item"])
        if it and it.bounding_box():
            ib = it.bounding_box()
            page.mouse.click(ib["x"] + ib["width"] / 2, ib["y"] + ib["height"] / 2); page.wait_for_timeout(1800)
            st = page.evaluate(ST); tg3 = page.evaluate(RECT, "#railtoggle"); rail3 = page.evaluate(RECT, "#rail")
            pads = page.evaluate("window.__pads")
            facts.update(after_item=dict(st=st, tg=tg3, rail=rail3, pads=pads))
            if not st["pn"]: errs.append("D7 点条目后面板未开")
            if st["open"]: errs.append("D7 点条目后抽屉未收")
            if rail3["r"] > gx + 0.5: errs.append("D7 抽屉未回屏外 right=%.1f" % rail3["r"])
            if c.get("hash", True) and (not st["hash"] or st["hash"] == "#"): errs.append("D7 选条目后哈希未变")
            if float(tg3["op"]) > .02 or tg3["pe"] != "none": errs.append("D7 面板开着开关未隐去 op=%s pe=%s" % (tg3["op"], tg3["pe"]))
            shot(page, shots, "%s-%d-3选中.png" % (site, W))
            # D7f 取景落位：留白须是基础值（左 24 / 右 12），或选中标签落在窗口中央带
            if c.get("frame") == "pads":
                last = pads[-1] if pads else None
                if not last: errs.append("D7f 没取到范围取景的留白 %s" % (pads,))
                elif abs(last[0][0] - 24) > 0.5 or abs(last[1][0] - 12) > 0.5:
                    errs.append("D7f 取景留白 %s（应左 24 / 右 12：面板必开、抽屉随即收）" % (last,))
            # D8 关面板
            pc = page.query_selector(c["pclose"])
            if pc and pc.bounding_box():
                pb = pc.bounding_box()
                page.mouse.click(pb["x"] + pb["width"] / 2, pb["y"] + pb["height"] / 2); page.wait_for_timeout(700)
                tg4 = page.evaluate(RECT, "#railtoggle")
                if page.evaluate(ST)["pn"]: errs.append("D8 面板未关")
                if float(tg4["op"]) < .98 or tg4["pe"] == "none": errs.append("D8 关面板后开关未回来 op=%s pe=%s" % (tg4["op"], tg4["pe"]))
                if not hit_center(page, "#railtoggle", tg4): errs.append("D8 关面板后开关不可点")
                shot(page, shots, "%s-%d-4关面板.png" % (site, W))
                # D7f（点目标飞行的站）：面板开着时标签全在面板底下、被避让隐去，须关了面板再量。等避让重排与飞行都收尾
                if c.get("frame") and c["frame"] != "pads":
                    page.wait_for_timeout(700)
                    hl = page.evaluate(RECT, c["frame"])
                    if hl and hl["w"]:
                        x = cx(hl); facts["frame_x"] = x
                        if abs(x - (W / 2 - 6)) > 60: errs.append("D7f 选中标签 x=%.0f 偏离中央带（应 ≈ %.0f）" % (x, W / 2 - 6))
                    else:
                        errs.append("D7f 找不到选中标签 %s" % c["frame"])
            else:
                errs.append("D8 找不到关面板按钮 %s" % c["pclose"])
        else:
            errs.append("D7 二次拉出后无条目")
    else:
        if not tg or tg["disp"] != "none": errs.append("P1 桌面开关仍在显示 disp=%s" % (tg and tg["disp"]))
        if not rail or rail["w"] <= 0 or abs(rail["l"] - c.get("rx", gx)) > .5: errs.append("P1 桌面左栏未驻留 %s" % rail)
        shot(page, shots, "%s-%d-桌面.png" % (site, W))
    for x in page.evaluate(ZOOM_HIT): errs.append("D9 " + x)
    return errs, facts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("site"); ap.add_argument("widths")
    ap.add_argument("--h", type=int, default=740); ap.add_argument("--hd", type=int, default=800)
    # 默认截图目录 = 系列工作区/_accept/shots-drawer：PORTAL/tools/probe_drawer.py 上溯三层是系列工作区（上溯四层就到了盘根——四轮踩过）
    WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert os.path.isdir(os.path.join(WS, "SDJW", "js")), WS      # 根目录认错就当场停
    ap.add_argument("--shots", default=os.path.join(WS, "_accept", "shots-drawer"))
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    if a.shots: os.makedirs(a.shots, exist_ok=True)
    bad, allfacts, total = [], {}, 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--enable-unsafe-swiftshader"])
        for W in [int(x) for x in a.widths.split(",")]:
            H = a.h if W <= CFG[a.site]["bp"] else a.hd
            ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1)
            ctx.add_init_script(PADSPY)
            page = ctx.new_page()
            log = []
            page.on("pageerror", lambda e: log.append("pageerror " + str(e)[:160]))
            page.on("console", lambda m: log.append("console.error " + m.text[:160]) if m.type == "error" else None)
            # 只记本站文件的失败：外网瓦片在换级时被 Leaflet 主动取消（ERR_ABORTED）是常态，不算
            page.on("requestfailed", lambda r: log.append("requestfailed %s %s" % (r.url[:110], str(r.failure)[:60]))
                    if ("127.0.0.1" in r.url and "ERR_ABORTED" not in str(r.failure)) else None)
            errs, facts = run(page, a.site, W, H, a.shots)
            errs += log
            allfacts["%d" % W] = facts
            ai = facts.get("after_item", {})
            print("%s %4d×%d  %s  开关=[%.0f,%.0f %.0fx%.0f] 左栏右缘=%.0f 缩放=[%.0f,%.0f] 抽屉拉开=[%.0f,%.0f %.0fx%.0f] %s%s" % (
                a.site, W, H, "PASS" if not errs else "FAIL", facts["tg"]["l"], facts["tg"]["t"], facts["tg"]["w"], facts["tg"]["h"],
                facts["rail"]["r"], facts["zoom"]["l"], facts["zoom"]["t"],
                facts.get("rail_open", {}).get("l", -1), facts.get("rail_open", {}).get("t", -1), facts.get("rail_open", {}).get("w", 0), facts.get("rail_open", {}).get("h", 0),
                ("留白 %s" % ((ai.get("pads") or [None])[-1],)) if ai else "", (" 落点x=%.0f" % facts["frame_x"]) if "frame_x" in facts else ""), flush=True)
            for e in errs: print("      ✗ " + e, flush=True)
            bad += ["%d: %s" % (W, e) for e in errs]; total += 1
            ctx.close()
        browser.close()
    if a.shots:
        with open(os.path.join(a.shots, "_facts%s.json" % a.tag), "w", encoding="utf-8") as f:
            json.dump(allfacts, f, ensure_ascii=False, indent=1)
    print("合计 %d 档宽度，%d 条不符" % (total, len(bad)))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
