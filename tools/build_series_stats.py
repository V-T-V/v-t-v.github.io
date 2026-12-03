# -*- coding: utf-8 -*-
"""经纬系列门户 · 系列账本（数字唯一来源 = 各站脚本产物）

python tools/build_series_stats.py          # 读各站产物 → docs/series-stats.json
python tools/build_series_stats.py --check  # 校验 README/index.html 的卡片数字、桥网数字、标题站数与产物一致，漂移即 exit 1

门户卡片第二行的风味短语（如「盘江考溯江纪源俱在」）保持手写——本脚本只锁数字 token，
因为数字才会因各站数据演进而漂移，短语不会。
"""
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = os.path.join(os.path.dirname(ROOT))  # D:/W_A_W


def load(rel):
    return io.open(os.path.join(W, rel), encoding="utf-8").read()


def loadj(rel):
    return json.loads(load(rel))


def fmt_wan(n):  # 461590 → "46.2 万"
    return "%.1f 万" % (n / 10000.0)


def thousands(n):  # 24631 → "24,631"
    return "{:,}".format(n)


# ── 各站提取器（读各站自己的脚本产物；任一站缺件即响，不静默跳过）──

def ext_fangyu():
    t = load("HHH/data/site_data.js")
    sd = json.loads(t[t.find("{"): t.rfind("}") + 1])
    fus = counties = 0
    for p in sd["provinces"]:
        for f in p["fu"]:
            fus += 1 + len(f.get("zhou", []))          # 府 + 属州 = 府州 380（check_stats 口径）
            counties += len(f.get("xian", []))
            for z in f.get("zx", []):                   # 县总数 = xian + zx[].x = 1111（check_stats 口径）
                counties += len(z.get("x", []))
    return {"fus": fus, "counties": counties}


def ext_shuidao():
    t = load("SDJW/data/river_data.js")
    sjz = json.loads(t[t.find("const SJZ = ") + len("const SJZ = "):].rstrip().rstrip(";"))
    cites = loadj("SDJW/data/intermediate/citations.json")
    x = load("SDJW/data/crossref.js")
    m = re.search(r'"total"\s*:\s*(\d+)', x)
    return {"waterways": sjz["meta"]["waterways"], "cites": len(cites["counts"]),
            "crossref_total": int(m.group(1)) if m else 0}


def ext_xiake():
    s = loadj("XXK/docs/stats.json")["meta"]
    return {"pieces": s["pieces"], "days": s["days"], "anchored": s["anchored"],
            "km": int(round(s["kmTotal"])), "chars": s["charsOrig"]}


def ext_qielan():
    st = loadj("LYGL/docs/stats.json")
    t = load("LYGL/data/site_data.js")
    sd = json.loads(t[t.find("{"): t.rfind("}") + 1])
    wall_gates = [g for g in sd["gates"] if g.get("wall") in ("东", "南", "西", "北")]
    return {"temples": len(sd["temples"]), "gates": len(wall_gates), "wards": len(sd["wards"]),
            "chars": st["total_chars"]}


def ext_yuanhe():
    s = loadj("YHJZ/data/stats.json")
    return {"states": s["states"], "counties": s["counties_listed"], "chars": s["fetch"]["total_chars"]}


def ext_huanyu():
    s = loadj("TPHY/docs/stats.json")
    return {"prefects": s["zhou_count"], "counties": s["xian_count"],
            "chars": s["total_chars"], "mapped": s["xian_coord"]}


def ext_hanzhi():
    s = loadj("HSDZ/docs/stats.json")
    return {"states": s["states"], "counties": s["counties_parsed"], "chars": s["corpus_chars"]}


def ext_menghua():
    st = loadj("MHJH/docs/stats.json")
    t = load("MHJH/data/site_data.js")
    sd = json.loads(t[t.find("{"): t.rfind("}") + 1])
    return {"gates": len(sd["gates"]), "rivers": len(sd["rivers"]), "places": len(sd["places"]),
            "suishi": len(sd["suishi"]), "chars": st["total_chars"]}


def ext_xiyu():
    m = loadj("XYJ/docs/stats.json")["meta"]
    return {"countries": m["countries"], "anchors": m["anchors"], "chars": m["chars"], "km": m["liKm"]}


EXTRACTORS = {"fangyu": ext_fangyu, "shuidao": ext_shuidao, "xiake": ext_xiake,
              "qielan": ext_qielan, "yuanhe": ext_yuanhe, "huanyu": ext_huanyu,
              "hanzhi": ext_hanzhi, "menghua": ext_menghua, "xiyu": ext_xiyu}


def collect():
    out = {}
    for k, fn in EXTRACTORS.items():
        out[k] = fn()
    return out


# ── 门户卡片数字 token 期望（模板与 index.html 卡片逐一对应）──

def card_tokens(d):
    fy, sd, xk, ql, yh, hy, hz, mh, xy = (d["fangyu"], d["shuidao"], d["xiake"],
                                           d["qielan"], d["yuanhe"], d["huanyu"], d["hanzhi"],
                                           d["menghua"], d["xiyu"])
    return {
        "fangyu-jingwei": ["府州 %d" % fy["fus"], "县 %d" % fy["counties"]],
        "shuidao-jingwei": ["水道 %d" % sd["waterways"], "引书考古 %d 种" % sd["cites"],
                            "引水经注 %d 次" % sd["crossref_total"]],
        "xiake-jingwei": ["日条 %d" % xk["days"], "锚点 %d" % xk["anchored"],
                          "里程 %s km" % thousands(xk["km"]), "原文 %s" % fmt_wan(xk["chars"])],
        "qielan-jingwei": ["伽蓝 %d" % ql["temples"], "墙门 %d" % ql["gates"], "里坊 %d" % ql["wards"],
                           "白文 %s" % fmt_wan(ql["chars"])],
        "yuanhe-jingwei": ["州府 %d" % yh["states"], "县 %d" % yh["counties"], "语料 %s" % fmt_wan(yh["chars"])],
        "huanyu-jingwei": ["府州军监 %d" % hy["prefects"], "县 %d" % hy["counties"],
                           "全文 %s" % fmt_wan(hy["chars"]), "县上图 %d" % hy["mapped"]],
        "hanzhi-jingwei": ["郡国 %d" % hz["states"], "县 %d" % hz["counties"],
                           "语料 %s" % fmt_wan(hz["chars"])],
        "menghua-jingwei": ["城门 %d" % mh["gates"], "街市 %d" % mh["places"],
                            "河道 %d" % mh["rivers"], "语料 %s" % fmt_wan(mh["chars"])],
        "xiyu-jingwei": ["国 %d" % xy["countries"], "锚点 %d" % xy["anchors"],
                         "里程 %s km" % thousands(xy["km"]), "净文 %s" % fmt_wan(xy["chars"])],
    }


# ── 站际互查桥：门户「桥网」一节与 README 桥清单共用同一批 token。
#    各桥数据文件皆其站 tools/build_xref_*.py 的产物——门户只许转抄，不许手算
#    （伽蓝↔水经注曾手写「57 次」，脚本产物实为 59，上线十余日无人察觉）──

def load_js_json(rel):  # data/xref_*.js 形如 `window.X = {…};` / `var YHXREF = {…};`——取首尾花括号间的 JSON
    t = load(rel)
    return json.loads(t[t.find("{"): t.rfind("}") + 1])


def bridge_tokens():
    xk_fy, xk_sjz = load_js_json("XXK/data/xref_fy.js"), load_js_json("XXK/data/xref_sjz.js")
    ql_sjz, yh_hy = load_js_json("LYGL/data/xref_sjz.js"), load_js_json("YHJZ/data/xref_hy.js")
    hy_fy, hz_yh = load_js_json("TPHY/data/xref_fy.js"), load_js_json("HSDZ/data/xref_yh.js")
    return [
        "汉志(汉) ↔ 元和(唐)：%d 郡州对应" % hz_yh["meta"]["matched"],
        "元和(唐) ↔ 寰宇(宋)：同名 %d 州" % yh_hy["meta"]["same_name"],
        "寰宇(宋) ↔ 方舆(明)：对应 %d 府" % hy_fy["stats"]["matched"],
        "霞客 ↔ 方舆：%d 锚匹配 %d 府县" % (xk_fy["total"], xk_fy["matched"]),
        "霞客 ↔ 水经注：%d 水道 %d 提及" % (xk_sjz["totals"]["watersMatched"], xk_sjz["totals"]["waterMentions"]),
        "伽蓝 ↔ 水经注：%d 名物 %d 次" % (ql_sjz["totals"]["placesHit"], sum(p["n"] for p in ql_sjz["places"])),
    ]


def stale_writing(token, text):
    """token 的数字换成通配后在 text 里找近似写法——报错时点出旧账（「写作 57 次」比「缺 token」好查）"""
    m = re.search(re.sub(r"\d+", lambda _m: r"(\d+)", re.escape(token)), text)
    return m.group(0) if m else ""


# ── 站数：标题/副题/页脚/README 首段里写明的站数须等于账本站数 ──
CN = "零一二三四五六七八九"


def cn2int(s):  # "9" / "九" / "十" / "二十一" → 整数（≤ 99）
    if s.isdigit():
        return int(s)
    if "十" in s:
        t, _, o = s.partition("十")
        return (CN.index(t) if t else 1) * 10 + (CN.index(o) if o else 0)
    return CN.index(s)


def count_problems(n, html, readme=None):
    """只查 headline 这几处——正文另有「宋云西行二十站」一类与系列站数无关的「数词+站」，不可全文件盲扫。
       写了站数就必须对；改成不带数目的措辞也算过。readme=None 时只查 html（本地门户没有 README）。"""
    out = []
    cards = html.count('<a class="card"')
    if cards != n:
        out.append("门户卡片 %d 张 ≠ 账本 %d 站" % (cards, n))
    lines = (readme or "").splitlines()
    if readme is not None:
        rows = sum(1 for l in lines if l.startswith("| ") and "-jingwei](" in l)
        if rows != n:
            out.append("README 站目 %d 行 ≠ 账本 %d 站" % (rows, n))
    spots = [" ".join(g) for g in re.findall(
        r"<title>(.*?)</title>|<div class=\"sub\">(.*?)</div>|<footer>(.*?)</footer>", html, re.S)]
    spots += [lines[0] if lines else ""] + [l for l in lines if "总入口" in l or "一页漫游" in l]
    for s in spots:
        for m in re.finditer(r"([一二三四五六七八九十\d]+)[座站]", s):
            if cn2int(m.group(1)) != n:
                out.append("站数写作「%s」，账本为 %d 站：…%s…"
                           % (m.group(1), n, s[max(0, m.start() - 8): m.end() + 8].strip()))
    return out


def verify(html, readme, d):
    """门户两份文本 vs 脚本产物 → 问题清单（空即全符）"""
    toks = card_tokens(d)
    problems = []
    for repo, want in toks.items():
        m = re.search(r'href="https://v-t-v\.github\.io/%s/".*?(?=<a class="card"|\Z)' % repo, html, re.S)
        if not m:
            problems.append("%s: 卡片未找到" % repo)
            continue
        card = m.group(0)
        for tk in want:
            if tk.replace(",", ",") not in card:
                # 千分位在 HTML 中亦为半角逗号，直接判
                problems.append("%s: 缺数字 token「%s」" % (repo, tk))
    bridges = bridge_tokens()
    for tk in bridges:
        for name, text in (("index.html", html), ("README.md", readme)):
            if tk not in text:
                old = stale_writing(tk, text)
                problems.append("桥网「%s」：%s %s" % (tk, name, ("写作「%s」" % old) if old else "缺此 token"))
    problems += count_problems(len(EXTRACTORS), html, readme)
    return problems, len(toks), sum(len(v) for v in toks.values()), len(bridges)


def local_portal_problems():
    """系列工作区根的本地门户（相对路径版 ../<repo>/，不在任何仓里，CI 看不见）：存在才查——
       桥网 token 与站数同样不得漂移；卡片走相对链接，数字以仓内 index.html 为准（两份须同步改）"""
    p = os.path.join(W, "index.html")
    if not os.path.exists(p):
        return []
    html = io.open(p, encoding="utf-8").read()
    return ["本地门户缺桥网 token「%s」" % tk for tk in bridge_tokens() if tk not in html] + \
           count_problems(len(EXTRACTORS), html)


def check():
    html = io.open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    readme = io.open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    problems, nstation, ntok, nbridge = verify(html, readme, collect())
    problems += local_portal_problems()
    for p in problems:
        print("✗ " + p)
    if problems:
        print("门户数字漂移 %d 处——改站数据后须同步 index.html/README.md 或调整提取器" % len(problems))
        sys.exit(1)
    print("门户数字与各站脚本产物全符（%d 站 × %d token · 桥 %d 座%s）"
          % (nstation, ntok, nbridge, " · 含工作区根本地门户" if os.path.exists(os.path.join(W, "index.html")) else ""))


def build():
    d = collect()
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    io.open(os.path.join(ROOT, "docs", "series-stats.json"), "w", encoding="utf-8", newline="\n").write(
        json.dumps(d, ensure_ascii=False, indent=2))
    print("docs/series-stats.json 写出（%d 站）" % len(d))
    for k, v in d.items():
        print("  %s: %s" % (k, json.dumps(v, ensure_ascii=False)[:120]))


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    else:
        build()
