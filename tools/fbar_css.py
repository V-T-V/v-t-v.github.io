# -*- coding: utf-8 -*-
"""底栏响应式 CSS 生成器（只取数）：量 #fbar 各子元素自然宽度 → 算分档预算 → 打印 CSS 块。
思路照旗舰 css/main.css「页脚单行预算」：子项不收缩、不折行；视口越窄越先让位装饰性信息
（模式说明 → 收紧间距 → 计量 → 文本出处 → 手机档只剩功能按钮）；整条可横向滚动兜底。
第 k 档在第 k−1 档放不下时启用：断点 = 上一档预算 + 40px 余量（字体回退）。
用法：python tools/fbar_css.py SITE PORT    （SITE 为站目录名；该端口上需已有本站服务）
产出：stdout 即 CSS 块（含实测数字的注释），贴进 <站>/css/main.css 的 #fbar 规则之后。
适用：#fbar 结构 = 若干 .ftool + sep + #modelabel + [#modenote] + #bookstat + .right（五个模板站）；寰宇/元和/汉志结构不同，另论。
"""
import json, math, sys
from playwright.sync_api import sync_playwright

site, port = sys.argv[1], int(sys.argv[2])
MARGIN = 40
with sync_playwright() as p:
    br = p.chromium.launch(channel="chrome", headless=True)
    ctx = br.new_context(viewport={"width": 1700, "height": 900})
    page = ctx.new_page()
    page.goto("http://127.0.0.1:%d/index.html" % port, wait_until="load", timeout=60000)
    page.wait_for_timeout(1500)
    gone = page.evaluate("""() => { const b = document.getElementById('boot'); if (!b) return true;
      const s = getComputedStyle(b); return s.display === 'none' || parseFloat(s.opacity) < .05; }""")
    if not gone:
        page.evaluate("document.querySelector('#boot .go').click()")
        page.wait_for_timeout(3500)
    m = page.evaluate("""() => {
      const f = document.getElementById('fbar'), cs = getComputedStyle(f);
      const px = s => parseFloat(s) || 0;
      const kids = Array.from(f.children).filter(e => getComputedStyle(e).display !== 'none').map(e => ({
        id: e.id, cls: e.className, w: e.getBoundingClientRect().width, btn: e.classList.contains('ftool') }));
      const btn = f.querySelector('.ftool'), bs = btn ? getComputedStyle(btn) : null;
      const right = f.querySelector('.right');
      const prov = right ? Array.from(right.children).filter(e => e.id !== 'swstate' && e !== right.lastElementChild)
        .map(e => e.getBoundingClientRect().width) : [];
      return { gap: px(cs.columnGap), padL: px(cs.paddingLeft), padR: px(cs.paddingRight),
               kids, btnPad: bs ? px(bs.paddingLeft) + px(bs.paddingRight) : 0,
               rightGap: right ? px(getComputedStyle(right).columnGap) : 0, prov };
    }""")
    br.close()

G0, PAD0, BP0 = m["gap"], m["padL"] + m["padR"], m["btnPad"]
kids = m["kids"]
is_sep = lambda k: not k["id"] and "sep" in k["cls"]
names = " ".join("%s=%d" % (k["id"] or k["cls"], round(k["w"])) for k in kids)


def total(ks, g=G0, pad=PAD0, bp=BP0 / 2):     # bp = 每侧内边距（BP0 是左右合计）
    return sum(k["w"] - (BP0 - 2 * bp if k["btn"] else 0) for k in ks) + g * (len(ks) - 1) + pad   # bp = 每侧内边距


T = [total(kids)]
cur = list(kids)


def drop(k):
    cur.remove(k)


# 档 1：模式说明 + 其后的分隔线
sel1 = []
for i, k in enumerate(kids):
    if k["id"] == "modenote":
        drop(k)
        sel1 = ["#modenote"]
        if i + 1 < len(kids) and is_sep(kids[i + 1]):
            drop(kids[i + 1]); sel1.append("#modenote + .sep")
        T.append(total(cur))
# 档 2：收紧（间距 6 / 按钮左右内边距各 6 / 栏内边距各 10）
G2, BP2, P2 = 6, 6, 10
t2 = total(cur, G2, 2 * P2, BP2)
if t2 < T[-1] - 1:
    T.append(t2)
# 档 3：计量 + 其前的分隔线
sel3 = []
for i, k in enumerate(kids):
    if k["id"] == "bookstat":
        drop(k); sel3 = ["#bookstat"]
        if i - 1 >= 0 and is_sep(kids[i - 1]) and kids[i - 1] in cur:
            drop(kids[i - 1]); sel3.append("#modelabel + .sep")
        T.append(total(cur, G2, 2 * P2, BP2))
# 档 4：文本出处（.right 内除离线徽标、末项底图署名之外的 span）
if m["prov"]:
    T.append(T[-1] - sum(m["prov"]) - m["rightGap"] * len(m["prov"]))
# 档 5（手机）：署名组、分隔线、「舆图」标签全隐，只剩功能按钮；按钮内边距各 4 / 间距 4 / 栏内边距各 8
G5, BP5, P5 = 4, 4, 8
btns = [k for k in kids if k["btn"]]
T.append(total(btns, G5, 2 * P5, BP5))

bp = [int(math.ceil(t + MARGIN)) - 1 for t in T[:-1]]
print("实测自然宽：%s；间距 %g，栏内边距 %g+%g，按钮内边距 %g" % (names, G0, m["padL"], m["padR"], BP0))
print("档位预算: " + " → ".join("%.0f" % t for t in T) + "   断点: " + ", ".join(str(b) for b in bp))
print("手机档 %.0f（390 视口可用 374：%s）" % (T[-1], "放得下" if T[-1] <= 374 else "需横滚约 %.0fpx" % (T[-1] - 374)))
print("-----8<-----")
out = []
out.append("/* 底栏单行预算（旗舰「页脚单行预算」同法）。此前没有任何一档规则：CJK 逐字可断，宽度不够时按钮被压成竖排，390 整条溢出。")
out.append("   子项不收缩、不折行；视口越窄越先让位装饰性信息。断点取自实测自然宽度（2026-12-04，离线徽标已显示），各留 %dpx 给字体回退：" % MARGIN)
out.append("   全部可见需视口 ≥%.0f；藏模式说明 ≥%.0f；再收紧间距 ≥%.0f；再藏计量 ≥%.0f；再藏文本出处 ≥%.0f。" % tuple(math.ceil(t) for t in T[:5]))
out.append("   生成器：经纬门户 tools/fbar_css.py（量 → 算 → 出此块）；改底栏版式后按同法重量 */")
out.append("#fbar > *{flex:none;white-space:nowrap}")
out.append("#fbar{overflow-x:auto;scrollbar-width:none}      /* 手机档最后兜底：整条可横向滚动，不出滚动条 */")
out.append("#fbar::-webkit-scrollbar{display:none}")
if sel1:
    out.append("@media (max-width:%dpx){ %s{display:none} }" % (bp[0], ",".join(sel1)))
out.append("@media (max-width:%dpx){ #fbar{gap:%dpx;padding:0 %dpx} #fbar .ftool{padding-left:%dpx;padding-right:%dpx} }" % (
    bp[1], G2, P2, BP2, BP2))
out.append("@media (max-width:%dpx){ %s{display:none} }" % (bp[2], ",".join(sel3)))
out.append("@media (max-width:%dpx){ #fbar .right > span:not(#swstate):not(:last-child){display:none} }" % bp[3])
out.append("/* 手机档：署名组、分隔线、「舆图」标签全隐，只留功能按钮（旗舰 1140 以下署名组同此整组隐去） */")
out.append("@media (max-width:%dpx){ #fbar .right,#fbar .sep,#fbar #modelabel{display:none} #fbar{gap:%dpx;padding:0 %dpx} #fbar .ftool{padding-left:%dpx;padding-right:%dpx} }" % (
    bp[4], G5, P5, BP5, BP5))
print("\n".join(out))
print("-----8<-----")
