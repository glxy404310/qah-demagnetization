"""Build the 12+4 defense and both scripts from the existing, read-only simulation outputs."""
from __future__ import annotations

import math
import re
from io import BytesIO
from itertools import combinations
from zipfile import ZipFile
from lxml import etree as ET
from pptx.enum.shapes import MSO_SHAPE_TYPE
from docx import Document
from docx.shared import Pt as WP, Cm, RGBColor as WC
from docx.oxml import OxmlElement
from docx.oxml.ns import qn as wqn

import csv
import json
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Inches, Pt


OUT = Path(__file__).resolve().parent
SIM = OUT.parent / "simulations"
ONE, TWO = SIM / "shape_comparison", SIM / "shape_design"
TITLE = "基于微磁学模拟探讨QAH薄膜退磁场与形状优化"
PPT = OUT / (TITLE + "_结题答辩_20261220.pptx")
SCRIPT = OUT / (TITLE + "_结题答辩讲稿_20261220")
if not __debug__:
    raise RuntimeError("Run without -O to enforce data and layout checks.")
WHITE = "FFFFFF"
INK = "111827"         # Deep charcoal-black for titles & primary text
NAVY = "1B365D"        # Restrained academic navy accent
NAVY_SOFT = "EBF0F6"   # Soft navy tint for highlight boxes
BODY = "2D3748"        # Readable dark slate for body text
MUTED = "5A6577"       # Captions, kickers, page numbers
PANEL = "F5F7FA"       # Subtle neutral gray for cards & table headers
TABLE_ALT = "FAFBFD"   # Faint alternating row tint
BORDER = "D5DCE4"      # Crisp hairline border
BAR_LIGHT = "C8D4E3"   # Secondary bar color

EA = "Microsoft YaHei"
LATIN = "Segoe UI"

W, H = 13.333, 7.5
L, R = 0.65, 0.65
CW = W - L - R  # 12.033 in
def rgb(hex_str: str) -> RGBColor:
    return RGBColor.from_string(hex_str)


def set_run_font(run, size_pt: float, color_hex: str = BODY, bold: bool = False, italic: bool = False,
                 latin: str = LATIN, ea: str = EA, baseline: int | None = None):
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = rgb(color_hex)
    run.font.name = latin
    rPr = run._r.get_or_add_rPr()
    for tag in ("a:latin", "a:ea", "a:cs"):
        old = rPr.find(qn(tag))
        if old is not None:
            rPr.remove(old)
    el_lat = parse_xml(f'<a:latin {nsdecls("a")} typeface="{latin}"/>')
    el_ea = parse_xml(f'<a:ea {nsdecls("a")} typeface="{ea}"/>')
    el_cs = parse_xml(f'<a:cs {nsdecls("a")} typeface="{latin}"/>')
    rPr.append(el_lat)
    rPr.append(el_ea)
    rPr.append(el_cs)
    if baseline is not None:
        rPr.set("baseline", str(baseline))


def sub(text: str, **kw):
    d = {"baseline": -25000}
    d.update(kw)
    return (text, d)


def sup(text: str, **kw):
    d = {"baseline": 30000}
    d.update(kw)
    return (text, d)


def new_slide(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = rgb(WHITE)
    return slide


def disable_shadow(sh):
    sh.shadow.inherit = False
    for ref in sh._element.iter(qn("a:effectRef")):
        ref.set("idx","0")
    spPr = sh._element.spPr
    old = spPr.find(qn("a:effectLst"))
    if old is not None:
        spPr.remove(old)
    spPr.append(parse_xml(f'<a:effectLst {nsdecls("a")}/>'))


def rect(slide, x: float, y: float, w: float, h: float, fill_hex: str | None = None,
         line_hex: str | None = None, line_pt: float = 0.75, rounded: bool = False):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    sh = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        sh.adjustments[0] = 0.04
    if fill_hex is not None:
        sh.fill.solid()
        sh.fill.fore_color.rgb = rgb(fill_hex)
    else:
        sh.fill.background()
    if line_hex is not None:
        sh.line.color.rgb = rgb(line_hex)
        sh.line.width = Pt(line_pt)
    else:
        sh.line.fill.background()
    disable_shadow(sh)
    return sh


def oval(slide, x: float, y: float, w: float, h: float, fill_hex: str, line_hex: str, line_pt: float = 1.5):
    sh = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = rgb(fill_hex)
    sh.line.color.rgb = rgb(line_hex)
    sh.line.width = Pt(line_pt)
    disable_shadow(sh)
    return sh


def textbox(slide, x: float, y: float, w: float, h: float, paragraphs: list,
            size: float = 12.0, color: str = BODY, bold: bool = False,
            align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
            line_spacing: float = 1.22, space_after: float = 3.0):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = False
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    tf.margin_left = Inches(0.03)
    tf.margin_right = Inches(0.03)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, para in enumerate(paragraphs):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after) if idx < len(paragraphs) - 1 else Pt(0)
        parts = [(para, {})] if isinstance(para, str) else para
        for text, style in parts:
            r = p.add_run()
            r.text = text
            set_run_font(
                r,
                size_pt=style.get("size", size),
                color_hex=style.get("color", color),
                bold=style.get("bold", bold),
                italic=style.get("italic", False),
                baseline=style.get("baseline"),
            )
    return tb


def set_cell_border(cell, top=None, bottom=None, left=None, right=None):
    tcPr = cell._tc.get_or_add_tcPr()
    for edge, spec in (("lnT", top), ("lnB", bottom), ("lnL", left), ("lnR", right)):
        old = tcPr.find(qn(f"a:{edge}"))
        if old is not None:
            tcPr.remove(old)
        if spec is None:
            el = parse_xml(f'<a:{edge} {nsdecls("a")} w="0"><a:noFill/></a:{edge}>')
        else:
            hex_c, pt_w = spec
            emu_w = int(pt_w * 12700)
            el = parse_xml(
                f'<a:{edge} {nsdecls("a")} w="{emu_w}" cap="flat" cmpd="sng" algn="ctr">'
                f'<a:solidFill><a:srgbClr val="{hex_c}"/></a:solidFill>'
                f'</a:{edge}>'
            )
        tcPr.append(el)


def add_table(slide, x: float, y: float, w: float, col_widths: list[float],
              headers: list, rows: list, header_size: float = 11.0, body_size: float = 11.0,
              row_heights: list[float] | None = None, aligns: list | None = None,
              highlight_rows: set[int] | None = None):
    nrows = 1 + len(rows)
    ncols = len(headers)
    if row_heights is None:
        row_heights = [0.40] + [0.42] * len(rows)
    total_h = sum(row_heights)
    tbl_shape = slide.shapes.add_table(nrows, ncols, Inches(x), Inches(y), Inches(w), Inches(total_h))
    tbl = tbl_shape.table
    tbl.first_row = False
    tbl.horz_banding = False
    for c, cw in enumerate(col_widths):
        tbl.columns[c].width = Inches(cw)
    for r, rh in enumerate(row_heights):
        tbl.rows[r].height = Inches(rh)

    all_rows = [headers] + rows
    for r_idx, row_data in enumerate(all_rows):
        is_hdr = r_idx == 0
        is_last = r_idx == nrows - 1
        is_hl = (not is_hdr) and bool(highlight_rows) and ((r_idx - 1) in highlight_rows)
        for c_idx, cell_val in enumerate(row_data):
            cell = tbl.cell(r_idx, c_idx)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.055)
            cell.margin_right = Inches(0.055)
            cell.margin_top = Inches(0.015)
            cell.margin_bottom = Inches(0.015)

            cell.fill.solid()
            if is_hdr:
                cell.fill.fore_color.rgb = rgb(PANEL)
            elif is_hl:
                cell.fill.fore_color.rgb = rgb(NAVY_SOFT)
            elif r_idx % 2 == 0:
                cell.fill.fore_color.rgb = rgb(TABLE_ALT)
            else:
                cell.fill.fore_color.rgb = rgb(WHITE)

            if is_hdr:
                set_cell_border(cell, top=(NAVY, 1.4), bottom=(NAVY, 1.0))
            elif is_last:
                set_cell_border(cell, bottom=(NAVY, 1.4))
            else:
                set_cell_border(cell, bottom=(BORDER, 0.5))

            tf = cell.text_frame
            tf.word_wrap = False
            p = tf.paragraphs[0]
            if aligns is not None:
                p.alignment = aligns[c_idx]
            else:
                p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.CENTER

            parts = [(cell_val, {})] if isinstance(cell_val, str) else cell_val
            for txt, st in parts:
                run = p.add_run()
                run.text = txt
                set_run_font(
                    run,
                    size_pt=st.get("size", header_size if is_hdr else body_size),
                    color_hex=st.get("color", NAVY if is_hdr else (NAVY if is_hl else BODY)),
                    bold=st.get("bold", is_hdr or is_hl),
                    italic=st.get("italic", False),
                    baseline=st.get("baseline"),
                )
    return tbl_shape



# Source validation. Only the source values (never the regression targets) feed the deck.
def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def csv_rows(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def run(name, file="config.json"):
    return read(TWO / "runs" / f"{name}_2nm_Ku80k_eps0.001_tol0.01" / file)


def group(name, count):
    path = TWO / "analysis" / f"group_{name}_summary.json"
    rows, flat = read(path), csv_rows(path.with_suffix(".csv"))
    assert len(rows) == len(flat) == count
    for row, line in zip(rows, flat):
        assert {k: "" if v is None else str(v) for k, v in row.items()} == line, (name, row["shape"])
        if name != "e":
            assert row["Hc_mid_mT"] == (row["Hc_lo_mT"] + row["Hc_hi_mT"]) / 2
    data = {(r["shape"], r["Ku_1e4"]) if name == "d" else r["shape"]: r for r in rows}
    assert len(data) == count
    return data


def span(pair):
    return "–".join(f"{x:g}" for x in sorted(map(abs, pair)))


def hc(row):
    return span((row["Hc_lo_mT"], row["Hc_hi_mT"]))


def mid(row):
    return row["Hc_mid_mT"]


res = read(ONE/"analysis/results.json")
audit = read(ONE/"validation/final_audit.json")
details = read(ONE/"verification_details.json")
local = read(ONE/"analysis/local_reversal.json")
nz = {(x["shape"],int(x["cell_nm"]),x["axis"]):float(x["N_field"])
      for x in csv_rows(ONE/"analysis/demag_factors.csv")}
assert len(nz) == 18 and all(nz[x["shape"],x["cell_nm"],x["axis"]] == x["N_field"]
                            for x in res["volume_demag_factors"])
assert res["completed_runs"] == audit["audited_directories"] == 488
assert audit["output_checks"] == 3118 and res["numerical_acceptance_complete"]
assert not res["failed_checks"] and not res["pending"] and len(res["checks"]) == 82 and all(res["checks"].values())
assert details == res["verification"] and len(details) == audit["branches"] == 12
assert local["fields"] == res["uniform_z_local_demag"]["fields"]
assert len(res["metrics"]) == 6 and min(abs(v) for m in res["metrics"] for v in m["remanence"]) > .999999
assert len(local["first_reverse"]) == 3 and all(r["x_min_nm"] == -r["x_max_nm"] and
    r["y_min_nm"] == -r["y_max_nm"] for r in local["first_reverse"])
snapshot = -1000 * res["reversal_trajectories"][0]["b_T"]
assert snapshot == 200 and all(-r["b_T"]*1000 == snapshot for r in res["reversal_trajectories"])
cn = {"circle":"圆形","square":"方形","rectangle":"长方形"}
fields = {r["shape"]:r for r in local["fields"] if r["cell_nm"]==1}
edge = {k:100*r["edge"]["cells"]/r["all"]["cells"] for k,r in fields.items()}
whole,core = [fields["rectangle"][k]["B_mT"]-fields["circle"][k]["B_mT"] for k in ("all","core")]
assert [round(x,2) for x in (whole,core,edge["rectangle"],edge["circle"])] == [5.70,3.27,21.69,15.99]
energy = {r["shape"]:r for r in res["domain_energy_comparison"]}
for r in energy.values():
    assert r["delta_total_J_m3"] > 0 > r["delta_demag_J_m3"]
    assert math.isclose(r["delta_total_J_m3"],sum(r["delta_"+k+"_J_m3"] for k in ("exchange","anisotropy","demag")))
refined = {(x["shape"],x["cell_nm"],x["branch"],x["stop"]):x for x in audit["refined_reversal"]}
assert len(refined)==24
branch_rows = []
for v in sorted(details, key=lambda r:(r["shape"],-r["cell_nm"],r["branch"])):
    k,cell,d = v["shape"],v["cell_nm"],v["branch"]
    assert v["bracket_T"] == v["tight_bracket_T"] == [[-.18,-.185],[.18,.185]][d]
    for tol in (.01,.005):
        r = refined[k,cell,d,tol]
        assert r["final_rate"] <= tol and r["pre_mz"]*r["post_mz"]<0 and r["min_norm"]<.6
    r = refined[k,cell,d,.01]
    branch_rows.append([f"{cn[k]} / {cell}",["降","返"][d],
                        " 至 ".join(f"{x*1000:+g}".replace("-","−") for x in v["bracket_T"]),
                        f"{r['min_norm']:.4f}",f"{r['iteration_end']:,}",f"{r['final_rate']:.5f}"])
coarse = span([x*1000 for x in details[0]["bracket_T"]])
trough = min(r["min_norm"] for r in refined.values())
total = len(details)
A,B,C,D,E = (group(g,n) for g,n in zip("abcde",(7,12,3,26,4)))
sq,rect4,strip,thin = (A[k] for k in ("ref_square","ref_rect4","strip_w40","strip_w20"))
ring,frame,disk = (B[k] for k in ("ring_w40","slotted_frame","ref_circle"))
sharp,fillet,hall = (C[k] for k in ("hallbar_sharp","hallbar_fillet","hallbar_narrow_probe"))
designs = [sq,hall,ring,thin]
names = ["方片","窄探针 Hall bar","圆环","窄条带"]
ids = [x["shape"] for x in designs]
report = (TWO/"DESIGN_RESULTS.md").read_text(encoding="utf-8")
cfg = run(hall["shape"])
mat,geo = cfg["material"],cfg["geometry"]
assert cfg["dtype"]=="float64" and "RTX 5070" in cfg["gpu"]
solver = read(ONE/"env-spec.json")["solver"].split(" 2022")[0]
assert solver=="OOMMF 2.0b0" and "magnum.np "+cfg["magnumnp_version"] in report
area,thick = geo["target_area_nm2"],geo["box_nm"][2]
lex,bk = local["exchange_length_nm"],local["B_K_T"]*1000
crit = 2*math.pi*1e-7*mat["Ms"]**2
assert math.isclose(lex,mat["l_ex_nm"]) and math.isclose(bk,2e3*mat["Ku"]/mat["Ms"])
assert [round(lex,2),round(bk,2),round(crit/1e4,3),thick,area] == [9.40,533.33,5.655,4,40000]
widths = sorted(A.values(),key=lambda x:-x["w_nm"])
assert all(r["area_nm2"]==area and r["llg_flipped"] for r in widths)
assert all(mid(x)<mid(y) and x["core_Hd_z_mT"]<y["core_Hd_z_mT"] for x,y in zip(widths,widths[1:]))
gain,drop = mid(thin)-mid(sq),thin["core_Hd_z_mT"]-sq["core_Hd_z_mT"]
assert (gain,round(drop,1),mid(rect4)-mid(sq)) == (51,55.4,1)
assert list(map(mid,designs)) == [180.5,196.5,207.5,231.5]
array_rows,plateaus,isos = [],{},[]
for n,dim in [(4,"200x50"),(5,"400x20")]:
    iso = B["iso_"+dim]
    isos.append(hc(iso))
    for gap in (10,20,40):
        k = f"array_{n}x{dim}_g{gap}"
        r = B[k]
        sweep = run(k,"refine_down_1mT.json")
        frac = sorted({x["reversed_frac"] for x in sweep})
        assert frac == ([0,.5,1] if n==4 else [0,.2,.6,1]) and r["multi_step"]
        plateaus[n] = " → ".join(f"{f:.0%}" for f in frac[1:])
        events = [r[u+"_down_mT"] for u in ("first_rev","bulk","full_flip")]
        for pair,cond in zip(events,(lambda x:x["reversed_frac"]>0, lambda x:x["mean_mz"]<0,
                                     lambda x:x["reversed_frac"]==1)):
            idx = next(i for i,x in enumerate(sweep) if cond(x))
            assert idx>0 and pair == [sweep[idx]["b_mT"],sweep[idx-1]["b_mT"]]
        assert all(sorted(map(abs,r[q+"_down_mT"])) == r[q+"_up_mT"] for q in ("first_rev","bulk"))
        assert abs(events[0][1])<mid(iso)<abs(events[2][0])
        array_rows.append([f"{n} 条",str(gap),*map(span,events),span(r["full_flip_up_mT"])])
assert array_rows[0][2:5]==["194–195","194–195","223–224"]
assert array_rows[3][2:5]==["217–218","227–228","265–266"]
assert mid(ring)-mid(strip)==5 and mid(frame)==mid(strip) and frame["box_nm"]=="220x220"
fr = run(frame["shape"],"summary.json")
fp = fr["geometry"]["params"]
frpos = fr["nucleation"]["snapshots"]["first_reverse"]["spatial_nm"]
assert max(abs(frpos[q]) for q in ("y_min","y_max")) < fp["l_slot_nm"]/2
assert [round(x["cross_minus_chan_mT"],2) for x in (sharp,fillet,hall)] == [6.91,7.16,3.97]
assert all(x["wc_nm"]==50 and math.isclose(x["chan_Hd_z_mT"]-x["cross_Hd_z_mT"],x["cross_minus_chan_mT"])
           and abs(sum(x["nuc_x_range_nm"]))<1e-6 for x in C.values())
assert mid(sharp)==mid(fillet)==mid(hall)-1
ku_ids = [ids[0],rect4["shape"],*ids[1:]]
def mr(k):
    return [f"{D[x,k]['Mr_pos']:.3f}" for x in ku_ids if (x,k) in D]
assert mr(5.2)==["0.653","0.538","1.000","1.000","1.000"] and mr(4.8)==["0.033","0.104","0.308","0.415","1.000"]
assert mr(4.4)==["0.067"]
variants = ["Hc_2nm_std","Hc_1nm","Hc_tol005","Hc_eps1e4","Hc_eps1e2"]
for key in variants:
    assert sorted(ids,key=lambda i:E[i][key])==ids
for i,row in zip(ids,designs):
    r = E[i]
    assert span(r["Hc_2nm_std"]) == hc(row) and r["Hc_tol005"]==r["Hc_eps1e2"]==r["Hc_2nm_std"]
    assert r["nuc_converged_sustained_1nm"] and r["dNz_mesh"]<1e-3 and r["dMr_mesh"]<.01
    assert abs(r["llg_field_1nm_mT"])-r["Hc_1nm"][1] == r["overdrive_1nm_mT"]
    cpu = r["Hc_oommf_2nm_down"]
    if row is hall:
        assert cpu is None
    else:
        assert cpu[1] == -r["llg_field_2nm_mT"] and cpu[0] == r["Hc_2nm_std"][0]+int(row is sq)
eh = E[hall["shape"]]
xp = geo["params"]["xp_nm"]
hx = max(map(abs,eh["nuc_x_range_1nm"]))
assert hx < xp-hall["wp_nm"]/2 and eh["llg_field_1nm_mT"] == -212
delta = [E[k]["Hc_eps1e4"][0]-E[k]["Hc_2nm_std"][0] for k in ids]
assert delta == [2,4,1,1]
assert max(abs(r["Hc_1nm"][0]-r["Hc_2nm_std"][0]) for r in E.values()) == 1
assert hc(A["strip_w50"]) == hc(sharp) == "195–196"
assert sum(v["Hc_oommf_2nm_down"] is not None for v in E.values()) == 3
radii = run(ids[2])["geometry"]["params"]
for mesh in (1,2):
    for key in ids:
        r = E[key]
        xx,yy,rr = [r[f"nuc_{axis}_range_{mesh}nm"] for axis in "xyr"]
        if key==ids[2]:
            assert radii["r_in_nm"]<=rr[0]<rr[1]<=radii["r_out_nm"]
        else:
            assert abs(sum(xx))<1e-6 and abs(sum(yy))<1e-6 and rr[0] <= mesh
            if key==ids[0]:
                assert rr[1]<sq["w_nm"]/10
            elif key==ids[1]:
                assert xx[1]<xp-hall["wp_nm"]/2 and yy[1]<hall["wc_nm"]/2
            else:
                assert xx[1]<thin["lx_nm"]/4 and yy[1]<thin["w_nm"]/2
assert "ε=10⁻³" in report and cfg["protocol"]["eps"]==1e-3
assert "0.005" in report and len({x["stop"] for x in refined.values()})==2
ia = read(TWO/"analysis/integrity_audit.json")
counts = ia["counts"]
assert ia["status"]=="PASS" and not ia["failures"] and counts["passed"] == 67
records,anchors,solves = (counts[x] for x in ("GPU_field_rows","reused_anchors","GPU_field_solves"))
assert records==9473 and records-anchors==solves==9217 and len(ia["retry_minus_1mT"])==5
assert ia["p_cutoff"]["all_passed"] and ia["p_cutoff"]["checked"]==ia["p_cutoff"]["required"]==10
assert ia["group_d_protocol"]["seed_drift"]==0 and ia["group_d_protocol"]["resolved_branches"]==52
fft = [ia["replays_1nm"][k]["fft"]["field_errors"] for k in (ring["shape"],hall["shape"])]
err = [max(x["max_abs_mu0H_T"] for x in group.values()) for group in fft]
assert max(err)<1e-15 and all(len(g)==5 for g in fft)
assert all(x["relative_inf"]<1e-12 for g in fft for x in g.values())
assert all(x["ulps"]<=2 for x in ia["positive_energy_steps"])
print("PASS: phase I 488 / 82 / 3118, 12 branches x 2 tolerances; phase II CSV=JSON A7 B12 C3 D26 E4, 67/67, 9473 rows, 9217 solves, p_cutoff 10/10, Group D 0 drift, FFT",err)


# Layout follows the approved stage-I deck. Bars, panel fills and insets are
# intentional backdrops. Diagrams use one colour and retain editable geometry.
def rich(t):
    return [(s,{}) if isinstance(s,str) else s for s in t] if isinstance(t,list) else t


def label(s,x,y,w,h,t,pt=13,color=BODY,bold=False,align=PP_ALIGN.LEFT,role=None):
    sh=textbox(s,x,y,w,h,[rich(t)],pt,color,bold,align,MSO_ANCHOR.MIDDLE,1.0,0)
    if role:
        sh.name=role
    return sh


def tab(s,x,y,cols,rows,heights,hl=(),pt=11.5,left=(0,)):
    data=[[rich(v) for v in row] for row in rows]
    assert len(data)==len(heights) and all(len(row)==len(cols) for row in data)
    return add_table(s,x,y,sum(cols),cols,data[0],data[1:],pt,pt,heights,
                     [PP_ALIGN.LEFT if i in left else PP_ALIGN.CENTER for i in range(len(cols))],set(hl))


def add_picture_fitted(s,name,x,y,w,h,clip=(0,0,0,0)):
    # Native crop windows isolate Group B's two panels at the white gutter.
    path=(TWO if name.startswith("group_") else ONE)/"figures"/(name+".png")
    l,t,r,b=clip
    with Image.open(path) as im:
        iw,ih=im.width*(1-l-r),im.height*(1-t-b)
    scale=min(w/iw,h/ih)
    pw,ph=scale*iw,scale*ih
    pic=s.shapes.add_picture(str(path),Inches(x+(w-pw)/2),Inches(y+(h-ph)/2),Inches(pw),Inches(ph))
    pic.crop_left,pic.crop_top,pic.crop_right,pic.crop_bottom=clip
    pic.name=path.name
    return pic


def point(s,x,y,w,title,*lines):
    label(s,x,y,w,.39,title,15,NAVY,True,role="Panel heading")
    for i,line in enumerate(lines):
        label(s,x,y+.49+.37*i,w,.35,line,13)


def head(prs,kicker,title,summary):
    s=new_slide(prs)
    i=len(prs.slides)
    label(s,L,.23,CW,.28,kicker,11,NAVY,True)
    label(s,L,.52,CW,.59,title,24,INK,True,role="Title")
    rect(s,L,1.20,CW,.015,BORDER)
    rect(s,L,1.19,1.25,.035,NAVY)
    rect(s,L,6.35,CW,.61,PANEL)
    rect(s,L,6.35,.065,.61,NAVY)
    label(s,L+.19,6.35,CW-.29,.61,summary,13,INK)
    label(s,W-R-1.6,7.02,1.6,.28,f"{i} / 12" if i<=12 else f"备份 B{i-12}",10,MUTED,True,PP_ALIGN.RIGHT)
    return s


def icon(s,kind,cx,cy):
    # Schematic masks on the same white background, individual scales.
    def block(dx,dy,w,h,col=NAVY):
        rect(s,cx+dx-w/2,cy+dy-h/2,w,h,col)
    if kind=="ref_square":
        block(0,0,.84,.84)
    elif kind=="ring_w40":
        rs=run(kind)["geometry"]["params"]
        for radius,col in ((.51,NAVY),(.51*rs["r_in_nm"]/rs["r_out_nm"],WHITE)):
            oval(s,cx-radius,cy-radius,2*radius,2*radius,col,col,0)
    elif kind=="hallbar_narrow_probe":
        scale=2.4/hall["lc_nm"]
        block(0,0,2.4,scale*hall["wc_nm"])
        for side in (-1,1):
            block(side*xp*scale,0,hall["wp_nm"]*scale,geo["box_nm"][1]*scale)
    elif kind=="slotted_frame":
        block(0,0,1.05,1.05)
        sc=1.05/fp["lx_nm"]
        for j in (-1,0,1):
            block(j*(fp["w_strip_nm"]+fp["w_slot_nm"])*sc,0,fp["w_slot_nm"]*sc,fp["l_slot_nm"]*sc,WHITE)
    else:
        block(0,0,2.44,.06)


def make_deck():
    prs=Presentation()
    prs.slide_width,prs.slide_height=Inches(W),Inches(H)
    prs.core_properties.title=TITLE
    prs.core_properties.author="孙煜凡、韦中天"
    prs.core_properties.subject="南京大学物理学院电磁学课程 / 大创结题汇报"
    s=new_slide(prs)
    label(s,L,.47,CW,.36,prs.core_properties.subject,14,NAVY,True)
    rect(s,L,1.19,.078,1.48,NAVY)
    label(s,.93,1.12,11.9,.85,TITLE,35,INK,True,role="Title")
    label(s,.95,2.09,11.4,.47,"从机制发现到面外磁化形状优化设计",15,BODY,role="Subtitle")
    rect(s,L,3.02,CW,.016,BORDER)
    label(s,L,3.28,CW,.32,"双支矫顽场区间中点（mT）    2 nm 网格，1 mT 步长，几何示意未按统一比例绘制",11,MUTED,False,PP_ALIGN.CENTER)
    for j,(r,n) in enumerate(zip(designs,names)):
        cx=L+CW*(j+.5)/4
        icon(s,r["shape"],cx,4.48)
        label(s,cx-1.27,5.17,2.54,.4,n,14,BODY,True,PP_ALIGN.CENTER)
        label(s,cx-1.21,5.65,2.42,.61,f"{mid(r):.1f}",26,NAVY,True,PP_ALIGN.CENTER)
        if j<3:
            label(s,cx+1.22,5.65,.57,.61,"→",22,MUTED,False,PP_ALIGN.CENTER)
    label(s,L,6.72,CW,.36,"孙煜凡、韦中天",12,MUTED,False,PP_ALIGN.CENTER)

    s=head(prs,"研究背景 / 微磁模型与双求解器协议","怎样让 QAH 薄膜在撤场后保持面外磁化？",
           ["撤场后看 |M",sub("r"),"| / M",sub("s"),"，反向扫场看平均面外磁化过零时的场幅。两支区间取平均，得到矫顽场。"])
    label(s,L,1.48,6.25,.4,"四项能量如何影响磁矩方向",15,INK,True,role="Panel heading")
    tab(s,L,2.05,[1.55,4.47],[["能量项","对磁化的作用"],["交换能","相邻磁矩倾向于平行排列"],
        ["单轴各向异性能","易轴沿膜面法线，偏离易轴要付出能量"],["退磁能","面外磁化产生反向自场，边缘处较弱"],
        ["塞曼能","反向外场有利于磁矩翻转"]],[.45]+[.52]*4,pt=11.5,left=(0,1))
    label(s,L,4.85,6.19,.38,[f"目标面积 {area:,.0f} nm",sup("2"),f"    膜厚 {thick:g} nm    K",sub("u"),f" = {mat['Ku']/1e4:g} × 10",sup("4")," J/m",sup("3")],12)
    label(s,L,5.36,6.19,.38,["交换长度 ℓ",sub("ex"),f" = {lex:.2f} nm    各向异性场 B",sub("K"),f" = {bk:.2f} mT"],12)
    label(s,L,5.84,6.19,.38,["无限大薄膜临界值 K",sub("u,crit"),sup("∞"),f" = {crit/1e4:.3f} × 10",sup("4")," J/m",sup("3")],12)
    rect(s,7.08,1.49,5.60,4.60,PANEL)
    point(s,7.36,1.73,5.1,"第一阶段    CPU  /  "+solver,
          "比较等面积圆形、方形和长方形","两套网格分别夹逼正反支，最小场步 5 mT")
    point(s,7.36,3.19,5.1,"第二阶段    "+cfg["gpu"].split("GeForce ")[1]+"  /  magnum.np",
          "双精度 BB 能量最小化，翻转区加密至 1 mT","无进动 LLG 重放用于定位首次反向")
    point(s,7.36,4.65,5.1,"交叉复核",["2 nm 主算，1 nm 复核，默认微扰 ε = 10",sup("−3")],"CPU 另核对三种几何的下降支")

    s=head(prs,"第一阶段 / 静态退磁场","长方形的全片平均退磁场较弱，中心场差却很小",
           f"圆形与长方形的场幅差从全片的 {whole:.2f} mT 缩至中心的 {core:.2f} mT，缩小了 {1-core/whole:.0%}。")
    add_picture_fitted(s,"demag_comparison",L,1.54,7.04,4.14)
    label(s,L,5.71,7.05,.41,"2 nm 网格，磁化统一朝上。剖面两端上翘，表示反向退磁场减弱。",10.5,MUTED,False,PP_ALIGN.CENTER)
    label(s,7.90,1.52,4.78,.4,"1 nm 网格下的退磁场幅值与边缘占比",13,NAVY,True)
    tab(s,7.90,2.12,[.95,1.28,1.28,1.26],[["形状","全片 (mT)","核心 (mT)","边缘占比"]]+[
        [n,*[f"{abs(fields[k][z]['B_mT']):.2f}" for z in ("all","core")],f"{edge[k]:.2f}%"] for k,n in cn.items()],
        [.45,.53,.53,.53],(2,),11)
    point(s,7.90,4.54,4.78,"两个区域都用交换长度划分",f"边缘带距侧边不超过 {lex:.2f} nm",f"核心区以几何中心为圆心，半径 {lex:.2f} nm")

    s=head(prs,"第一阶段 / 翻转路径与支路验收",f"三种薄膜均从中心附近开始翻转，{total} 条支路落在同一区间",
           "下一步把条带收窄，让侧边靠近成核区，检验中心强退磁平台减弱后矫顽场能提高多少。")
    add_picture_fitted(s,"reversal_trajectory",L,1.32,5.89,4.55)
    label(s,L,5.93,5.89,.32,f"2 nm 网格，−{snapshot:g} mT 重放。红色朝上，蓝色朝下。",10.5,MUTED,False,PP_ALIGN.CENTER)
    point(s,6.96,1.55,5.72,"撤场后三种形状都接近单畴",["两套网格均有  |M",sub("r"),"| / M",sub("s")," > 0.999999"])
    point(s,6.96,2.78,5.72,f"{total}/{total} 条支路均落在 {coarse} mT",
          "三种形状、两套网格、下降和返回两支","收紧停止阈值后，5 mT 区间保持不变")
    point(s,6.96,4.41,5.72,"中心先翻，外侧随后跟进",
          "圆形和方形向外扩展，长方形形成中央反向带",f"±185 mT 细扫翻转途中，平均磁化模长最低降至 {trough:.2f}")

    s=head(prs,"第二阶段 / Group A    等面积矩形宽度扫描",f"短边从 {sq['w_nm']:g} nm 收窄至 {thin['w_nm']:g} nm，矫顽场单调提高 {gain:g} mT",
           f"从方片收窄到 {rect4['w_nm']:g} nm 仅提高 {mid(rect4)-mid(sq):g} mT。等面积条件下长边同步增加，无法单独分离宽度的贡献。")
    add_picture_fitted(s,"group_a_width_scan",L,1.34,CW,4.18)
    label(s,L,5.64,CW,.46,f"核心区退磁场幅值减少 {drop:.1f} mT      双支矫顽场由 {hc(sq)} mT 升至 {hc(thin)} mT，区间中点提高 {gain/mid(sq):.1%}",14,NAVY,True,PP_ALIGN.CENTER)


    s=head(prs,"第二阶段 / Group B    平行窄条阵列","条间隙越小，内条越早翻转，外条越晚翻转",
           "内条先受到较强的反向杂散场。内条翻转后，偶极场转向，抵消了外条处的部分反向外场。")
    add_picture_fitted(s,"group_b_compact_comparison",L,1.37,4.99,4.89,(0,.049,.54,0))
    label(s,5.92,1.41,6.76,.39,"翻转场幅值（mT）    间隙单位为 nm",13,NAVY,True)
    tab(s,5.92,1.95,[.80,.69,1.26,1.28,1.35,1.38],
        [["阵列","间隙","首次反向","整体过零","全翻（降）","全翻（返）"]]+array_rows,
        [.43]+[.405]*6,(0,3),10.5)
    label(s,5.92,4.96,6.76,.36,f"四条阵列    {plateaus[4]}       孤立单条 {isos[0]} mT",12.5,NAVY,True)
    label(s,5.92,5.38,6.76,.36,f"五条阵列    {plateaus[5]}       孤立单条 {isos[1]} mT",12.5,NAVY,True)
    label(s,5.92,5.83,6.76,.31,"百分比为下降支反向单元占比。两支首次反向与整体过零的场幅区间分别相同。",10,MUTED)

    s=head(prs,"第二阶段 / Group B    单片连通结构","圆环兼顾连通与稳定，开槽膜可进一步缩小占地",
           f"开槽膜与同宽长条的矫顽场均为 {hc(frame)} mT，但最长边从 {strip['lx_nm']:g} nm 缩短到 {fp['lx_nm']:g} nm。")
    add_picture_fitted(s,"group_b_compact_comparison",L,1.39,5.82,4.78,(.46,.049,0,0))
    for j,row in enumerate((ring,frame)):
        cy=2.43+j*2.23
        icon(s,row["shape"],7.30,cy)
        x=8.16
        if j==0:
            point(s,x,cy-.70,4.53,f"无尖角圆环    {hc(row)} mT",
                  f"环宽约 {ring['min_w_nm']:.1f} nm，首次反向在环带内",
                  f"比实心圆高 {mid(ring)-mid(disk):g} mT，比同宽长条高 {mid(ring)-mid(strip):g} mT")
        else:
            point(s,x,cy-.70,4.53,f"开槽膜    {hc(row)} mT",
                  f"{frame['box_nm'].replace('x',' × ')} nm，端桥宽 {fp['w_bridge_nm']:g} nm","内条中段先翻，连接桥未提前成核")
    label(s,6.71,5.76,5.95,.38,"示意图分别缩放。几何连通性仅用于筛选器件外形。",10.5,MUTED)

    s=head(prs,"第二阶段 / Group C    六端 QAH Hall bar","窄探针方案的交叉区场差更小，起核仍在主沟道中段",
           f"探针收窄时沟道也加长了。矫顽场中点仅提高 {mid(hall)-mid(sharp):g} mT，两区间在 {hall['Hc_lo_mT']:g} mT 接触。")
    add_picture_fitted(s,"group_c_hallbar_comparison",L,1.32,5.99,4.95)
    label(s,6.94,1.52,5.74,.37,f"主沟道宽度均为 {hall['wc_nm']:g} nm",14,NAVY,True)
    tab(s,6.94,2.11,[1.38,1.29,1.54,1.52],[["探针形状","宽度 (nm)","交叉超量 (mT)","矫顽场 (mT)"]]+[
        [n,f"{r['wp_nm']:g}",f"{r['cross_minus_chan_mT']:.2f}",hc(r)] for r,n in zip([sharp,fillet,hall],["直角","圆角","窄圆角"])],
        [.46]+[.51]*3,(2,),11)
    point(s,6.94,4.42,5.74,"交叉区相对沟道中段的场幅差接近减半",
          "图中红线圈出最早出现反向磁化的区域",f"直角改圆角（等面积微调沟道 {sharp['lc_nm']:g}→{fillet['lc_nm']:g} nm），区间不变","三种结果都接近同宽直条的翻转场")

    s=head(prs,"第二阶段 / Group D    弱各向异性下的撤场剩磁",
           ["K",sub("u")," 降至 5.2 × 10",sup("4")," J/m",sup("3")," 时，三种优化结构仍保持近饱和剩磁"],
           ["K",sub("u")," 再降至 4.8 × 10",sup("4")," J/m",sup("3"),f" 时，仅窄条带仍接近饱和。降至 4.4 × 10",sup("4")," J/m",sup("3"),f" 后，它的剩磁也降至 {mr(4.4)[0]}。"])
    add_picture_fitted(s,"group_d_ku_phase_diagram",L,1.33,CW,4.10)
    label(s,L,5.48,CW,.38,f"正饱和撤场后，方片和长方形的归一化剩磁分别为 {mr(5.2)[0]} 和 {mr(5.2)[1]}，窄探针 Hall bar、圆环、窄条带均为 {mr(5.2)[2]}。",13,NAVY,True,PP_ALIGN.CENTER)
    label(s,L,5.91,CW,.30,"剩磁保留三位小数。离散扫描只能限定转变区间，不能确定连续相界。",10.5,MUTED,False,PP_ALIGN.CENTER)

    s=head(prs,"第二阶段 / Group E    五组 GPU 设置与 CPU 下降支复核",
           "五组 GPU 设置下排序一致，1 nm 重放定位到相同成核区",
           f"CPU 下降支与圆环、窄条带的标准区间重合。方片比 BB 高 1 mT，与 LLG 一致。CPU 未测 Hall bar 和返回支。")
    add_picture_fitted(s,"group_e_verification",L,1.40,7.22,3.35)
    point(s,L,4.97,7.22,"网格加密后，矫顽场中点最多移动 1 mT",
          ["收紧停止阈值或把 ε 增至 10",sup("−2"),"，区间不变"],
          ["把 ε 减至 10",sup("−4"),f"，区间上移 {min(delta):g}–{max(delta):g} mT，窄探针结构最敏感"])
    label(s,8.04,1.50,4.64,.40,"1 nm 无进动 LLG 首次反向",13.5,NAVY,True)
    tab(s,8.04,2.03,[1.13,1.03,1.01,1.47],[["几何","场 (mT)",["超驱动",sup("1")],"成核位置"]]+[
        [n,f"−{abs(E[k]['llg_field_1nm_mT']):g}",f"{E[k]['overdrive_1nm_mT']:g}",z]
        for k,n,z in zip(ids,["方片","Hall bar","圆环","窄条带"],["中心","主沟道中段","环带内","条带中段"])],
        [.45]+[.47]*4,(1,),10.5)
    label(s,8.04,4.48,4.64,.32,[sup("1")," 相对同网格 BB 首反向后端点加深的场幅（mT）。"],10,MUTED)
    point(s,8.04,4.98,4.64,"Hall bar 反向区尚未到达交叉口",
          f"首帧反向范围为 x = ±{hx:.1f} nm",f"两处探针中心位于 x = ±{xp:g} nm")

    s=head(prs,"器件设计 / 定量选型","按占地、连通性和端口需求选择薄膜几何",
           "若所有条带都必须保持原方向，阵列应按首次反向场选型。完全翻转场会高估这一稳定范围。")
    label(s,L,1.54,CW,.41,["同一教学参数下的双支矫顽场    K",sub("u"),f" = {mat['Ku']/1e4:g} × 10",sup("4")," J/m",sup("3"),f"    方片基准 {hc(sq)} mT"],13,NAVY,True)
    dec=[
        [["优先稳定性或弱 K",sub("u")],thin,f"{thin['lx_nm']:g} × {thin['w_nm']:g} nm",f"最长边达 {thin['lx_nm']/1000:g} μm，需留足长度"],
        ["无尖角、单片连通",ring,f"环宽 {ring['min_w_nm']:.1f} nm",f"保留中心孔，外径约 {2*run(ids[2])['geometry']['params']['r_out_nm']:.0f} nm"],
        ["紧凑、单片连通",frame,frame["box_nm"].replace("x"," × ")+" nm","两端桥接，内侧条带先翻"],
        ["六端输运布局",hall,f"沟道 {hall['wc_nm']:g} nm，探针 {hall['wp_nm']:g} nm","交叉区场差减小，仍需验证输运"]]
    tab(s,L,2.22,[2.13,2.24,2.44,1.52,1.01,2.69],
        [["器件需求","候选结构","关键尺寸","矫顽场 (mT)",["增量",sup("1")],"布局取舍"]]+
        [[goal,r["shape"],size,hc(r),f"+{mid(r)-mid(sq):g}",caveat] for goal,r,size,caveat in dec],
        [.54]+[.73]*4,pt=11,left=(0,1,5))
    label(s,L,5.89,CW,.31,[sup("1")," 增量为相对方片的区间中点差，单位为 mT。各结构的离散面积略有差异。"],10.5,MUTED)

    s=head(prs,"结题总结 / 模型边界与展望","缩小成核区附近的薄膜宽度，有助于稳定面外磁化",
           "后续计划    F1 用真实低温 QAH 材料参数复核排序。F2 加入边缘粗糙度与刻蚀缺陷，检验成核位置是否改变。")
    for j,(key,line) in enumerate([
        ("成核机制",f"圆形与长方形的退磁场差从 {whole:.2f} 缩至 {core:.2f} mT。三种基准薄膜均从中心附近翻转。"),
        ("几何收益",f"等面积窄条带比方片高 {gain:g} mT。需要紧凑连通时，圆环与开槽膜分别达到 {hc(ring)} 和 {hc(frame)} mT。"),
        ("数值复核",f"第一阶段 {total} 条支路通过验收。第二阶段五组 GPU 设置下排序一致，CPU 复核了三种几何的下降支。")]):
        y=1.53+j*1.02
        label(s,L,y,2.28,.64,f"0{j+1}    {key}",15,NAVY,True)
        label(s,L+2.33,y,CW-2.33,.64,line,13)
        rect(s,L,y+.81,CW,.012,BORDER)
    point(s,L,4.82,CW,"模型适用范围",
          "教学参数，零温、无缺陷、无 DMI，采用开放边界和指定微扰路径。",
          "计算只评价磁性稳定性，不能据此宣称实现量子化霍尔电导或提高居里温度。")


    s=head(prs,"备份 / 零场能量分解","双畴态省下的退磁能不足以补偿畴壁代价",
           "零场下，所比较的三组双畴态总能均较高。有限初态对照不能证明找到了全局基态。")
    add_picture_fitted(s,"domain_energy_competition",L,1.54,6.81,4.34)
    label(s,L,5.77,6.81,.39,"2 nm 网格。柱高表示双畴态相对近单畴态的能量密度差。",10.5,MUTED,False,PP_ALIGN.CENTER)
    label(s,7.72,1.65,4.96,.40,["能量密度差（kJ/m",sup("3"),"）"],14,NAVY,True)
    tab(s,7.72,2.25,[1.09,1.08,1.63,1.14],
        [["形状","退磁","交换＋各向异性","总计"]]+[
        [cn[k],f"{r['delta_demag_J_m3']/1000:.2f}".replace("-","−"),
        f"+{(r['delta_anisotropy_J_m3']+r['delta_exchange_J_m3'])/1000:.2f}",f"+{r['delta_total_J_m3']/1000:.2f}"]
        for k,r in energy.items()],[.5]+[.53]*3,pt=11)
    point(s,7.72,4.75,4.96,"畴壁内的磁矩逐渐转向","相邻磁矩不再平行，交换能增加","磁矩偏离面外易轴，各向异性能也增加")

    s=head(prs,"备份 / 跨网格 ODT 轨迹与支路明细",f"{total} 条支路的平均磁化模长均在翻转途中下降",
           "模长先降后升，说明不同区域的磁矩方向一度相互抵消。标量轨迹可以识别非均匀翻转，空间快照才能定位。")
    add_picture_fitted(s,"cross_mesh_reversal_odt",L,1.66,5.37,3.22)
    point(s,L,5.02,5.37,f"左图为 −{snapshot:g} mT 下降支",
          "上排为平均磁化模长，下排为能量变化","右表为细扫翻转端点，速率单位为 °/ns")
    tab(s,6.21,1.42,[1.14,.49,1.46,1.02,1.07,1.27],
        [["形状 / nm","支","区间 (mT)","最小模长","迭代步数","终态速率"]]+branch_rows,
        [.41]+[.355]*12,pt=10.5)

    s=head(prs,"备份 / 两阶段数值审计","两阶段验收通过，扫场记录与独立求解点分开计数",
           "FFT 只调整卷积工作数组。局部场接近抵消时，逐点相对误差可能超过阈值，需与全场范数误差区分。")
    data=[
        ["一阶段","输出审计",f"{audit['audited_directories']} 个目录，{len(res['checks'])} 项汇总检查，{audit['output_checks']:,} 项输出检查全部通过"],
        ["二阶段","正式算例",f"{counts['passed']}/{counts['passed']} 通过。A 至 D 各 {len(A)}、{len(B)}、{len(C)}、{len(D)} 组，E 含 {len(E)*4} 组 GPU 与 3 组 CPU 对照"],
        ["扫场","GPU 记录",f"{records:,} 条记录含 {anchors} 个复用起点，共 {solves:,} 个求解点。另有 {counts['OOMMF_points']} 个 OOMMF 场点"],
        ["重放","无进动 LLG",f"{counts['LLG_paths']} 条轨迹，{counts['LLG_samples']:,} 个采样点。另检查 {counts['GPU_zero_initializations']} 个零场初态"],
        ["步差","BB 与 LLG",f"{len(ia['retry_minus_1mT'])} 例在 BB 端点未反向，再加深 1 mT 后反向。方片下降支与 CPU 同为 {span(E[ids[0]]['Hc_oommf_2nm_down'])} mT"],
        ["数值等价性","FFT 零填充",["圆环与 Hall bar 的最大 μ",sub("0"),"‖ΔH‖ 分别为 ",f"{err[0]*1e16:.2f} × 10",sup("−16")," T 和 ",f"{err[1]*1e16:.2f} × 10",sup("−16")," T，均低于 10",sup("−15")," T"]]]
    tab(s,L,1.59,[1.64,1.94,CW-3.58],[["范围","核对项目","结果与适用范围"]]+data,[.49]+[.66]*6,pt=11.5,left=(0,1,2))

    s=head(prs,"备份 / 答辩问答","如何解读磁性模拟对器件设计的意义？",
           "判定顺序    撤场后看剩磁，反向扫场看过零，判断成核位置看首个反向快照。")
    for j,(q,a) in enumerate([
        ("QAH 与磁性计算有什么联系？","器件希望撤场后仍有稳定面外磁化。判断霍尔电导是否量子化还需要输运证据。"),
        ("阵列为何要报多个翻转场？",f"四条阵列半数反向时已整体过零。间隙 10 nm 时，外条还要再加深 {B['array_4x200x50_g10']['plateau_width_mT']:g} mT 才翻转。"),
        ("1 nm 重放能证明什么？",f"Hall bar 在 −{abs(eh['llg_field_1nm_mT']):g} mT 下仍在中段起核。超驱动也变了，只能比较区域，不能比较核尺寸。"),
        ("FFT 补零会改变边界吗？",["物理网格、掩膜和交换边界不变。五个状态的总场绝对误差均低于 10",sup("−15")," T。"]),
        ("弱各向异性扫描有何意义？","当垂直易轴与退磁作用接近平衡时，几何差异足以改变撤场后能否保留近饱和剩磁。")]):
        y=1.46+.94*j
        label(s,L,y,4.33,.69,q,13.5,NAVY,True)
        label(s,5.05,y,7.62,.69,a,12.5)
        if j<4:
            rect(s,L,y+.81,CW,.012,BORDER)
    return prs


# Each record holds a working title, pointing cue, oral paragraphs and handover.
def clock(sec):
    return f"{sec//60}:{sec%60:02}"


durations=[40,75,65,65,70,90,60,65,70,80,55,45]
assert sum(durations)==780
timecodes=[clock(sum(durations[:j]))+"–"+clock(sum(durations[:j+1])) for j in range(12)]
g4,g5=array_rows[0],array_rows[3]
script=[
("问题从哪里来","沿着封面从方片指到窄条带，停在最后一个数字。",
f"各位老师好。我们研究的是，材料和厚度都不变，只改薄膜的形状，能不能让朝上的磁化更难翻过去？这四个数是同一套模拟条件下，矫顽场区间的中点。从方片到最窄的条带，相差 {gain:g} 毫特斯拉。",
"我们一开始没想到差别会这么大。因为第一阶段把方片拉成长方形时，几乎看不出翻转场的变化。今天我想讲清楚，这两次看起来相似的改动，为什么结果差这么多。",
"翻到第 2 页，先说我们怎样定义稳定。"),
("撤场和反向扫场","先指左侧四项能量，再指右侧两种求解器。",
f"量子反常霍尔效应，简称 QAH。对这类磁性薄膜，我们关心两个问题。把外场撤掉，磁化还能不能竖着？再往反方向加场，要加到多大，平均磁化才会翻过去？前一个问题看剩磁，后一个看矫顽场。我们取下降和返回两支过零区间的场幅，再把两支平均。",
f"目标面积是 {area/1e4:g} 万平方纳米，厚度 {thick:g} 纳米。交换作用让相邻磁矩倾向于平行，各向异性让它们朝向膜面法线。退磁场反过来削弱这种排列，外场则通过塞曼能影响磁矩。后面划分核心区，用的是约 {lex:.2f} 纳米的交换长度。",
f"第一阶段用 OOMMF。第二阶段用双精度 magnum.np，先用 BB 法找每个场点的稳定状态，再用无进动 LLG 重放，看哪里先翻。最后再拿三种结构回到 OOMMF 做下降支对照。",
"翻到第 3 页，先看固定磁化时的退磁场。"),
("整片平均与中心局部场","指下排曲线两端，再把手移到右表的圆形和长方形两行。",
"先把磁化都固定朝上。上下表面出现符号相反的等效磁荷，在膜内产生朝下的场。请看下排，曲线在中间很平，两头翘起来。纵轴是负数，所以往上翘说明反向场在减弱。",
f"长方形周长更长，靠边的材料也更多。按一个交换长度来划边缘带，长方形占 {edge['rectangle']:.2f}%，圆形占 {edge['circle']:.2f}%。算整片平均，长方形的反向场就比圆形弱了 {whole:.2f} 毫特斯拉。",
f"但只取正中间一个交换长度以内的区域，差值就缩到 {core:.2f} 毫特斯拉。长方形短边还有 {rect4['w_nm']:g} 纳米，中心离两边仍然很远。到底该看哪一个差值，得先知道翻转从哪里开始。",
"翻到第 4 页，沿着每一行从左往右看。"),
("第一块反向区域","先看左图中心的浅色斑，再指右侧的共同区间。",
f"红色表示朝上，蓝色表示朝下。方片和圆片都是中心先变浅，然后蓝色向外扩。长方形中间先出现一条反向带，再向两端推。这里用的是负 {snapshot:g} 毫特斯拉的快照，为了看清过程。真正的翻转区间要回到更细的扫场记录去读。",
f"三种形状撤场后，归一化剩磁的绝对值都大于 0.999999。两套网格，每套各看下降和返回两支，一共 {total} 条支路，全落在 {coarse} 毫特斯拉。按当时的场步，排不出谁更难翻。",
f"还有一个证据。在 ±185 毫特斯拉细扫的翻转中途，把所有磁矩先求矢量平均再取模，最低只有 {trough:.2f}（左图负 {snapshot:g} 毫特斯拉快照对应最低约 0.42）。如果大家一直平行，这个值应该接近一。所以我们下一步专门把侧边往中心移，看能不能削弱最先翻转位置的退磁场。",
"翻到第 5 页，注意横轴从左到右越来越窄。"),
("压缩成核区附近的宽度","从右图最左边的两个点开始，沿蓝绿色实线指到最右端。",
f"这次我们做了 {len(widths)} 种等面积矩形，把翻转区的场步加密到 1 毫特斯拉。最左边两个点，短边从 {sq['w_nm']:g} 纳米减到 {rect4['w_nm']:g} 纳米，矫顽场中点只提高了 {mid(rect4)-mid(sq):g} 毫特斯拉，正好解释了第一阶段为什么分不出来。",
f"继续往右，到 {thin['w_nm']:g} 纳米时，整条的宽度只有大约 {thin['w_over_lex']:.1f} 个交换长度。左图红线代表核心区退磁因子，明显往下走。换成场幅，中心弱了 {drop:.1f} 毫特斯拉。右边的矫顽场就从 {hc(sq)} 升到 {hc(thin)} 毫特斯拉。",
f"不过，为了保持面积，条带已经长到 {thin['lx_nm']/1000:g} 微米。宽和长一起变了，单凭这组数据没法把两者的作用拆开。实际做器件，也未必有这么长的空间。",
"翻到第 6 页，试试把条带并排放。"),
("平行阵列的多步翻转","看下图四条阵列的左端，再看上图五条阵列的三个符号。",
f"先看间隙 {g4[1]} 纳米的四条阵列。下降支到 {g4[2]} 毫特斯拉，内侧两条先翻，外侧两条还朝上。此时正好一半反向，平均值略低于零，已经满足整体过零。要到 {g4[4]} 毫特斯拉，外侧两条才翻过去。",
f"换成五条，先翻中间一条，再多翻两条，最后全部翻转。对应的三个区间依次是 {g5[2]}、{g5[3]} 和 {g5[4]} 毫特斯拉。如果要求每条都保持原方向，就得看第一个数。",
f"为什么有这个先后？一开始大家都朝上，内条受到邻居向下的杂散场，更容易先翻。翻过来之后，它给外条的场也跟着变向，抵消一部分反向外场。间隙从 {g4[1]} 增至 {array_rows[2][1]} 纳米，两端就向孤立单条的虚线靠拢。两边展宽并不对称，过零后的微扰条件也会变，所以平台宽度不能直接当作偶极场强。",
"翻到第 7 页，考虑薄膜必须连成一片的情况。"),
("把窄条做成连通结构","先指圆环的孔，再指开槽膜上下两端的连接桥。",
f"如果还要留一条连续的电流路径，分开的阵列就不够用了。第一种办法是把条带首尾接起来，做成宽约 {ring['min_w_nm']:.0f} 纳米的圆环。这样没有尖角，矫顽场是 {hc(ring)} 毫特斯拉，比同宽直条高 {mid(ring)-mid(strip):g} 毫特斯拉。",
f"第二种办法是在方形膜上开 {fp['n_slots']} 个槽，留下两端的桥。它只占 {fp['lx_nm']:g} 乘 {fp['ly_nm']:g} 平方纳米的外框，仍有 {hc(frame)} 毫特斯拉。我们原先担心桥会先翻。检查第一帧反向区域后，发现它还在内侧条带的中段，没到桥上。",
"这里的连通只看薄膜几何。真正要放电压探针，还得专门看交叉区。",
"翻到第 8 页，先找三张图里的红色轮廓。"),
("六端 Hall bar","从上到下比较三处红圈，随后指右表最后一行。",
f"这三种霍尔条的主沟道都是 {hall['wc_nm']:g} 纳米宽。红圈标出最早反向的位置。虽然交叉口更宽，静态反向场也更强，但三次都是两处交叉之间的沟道先翻。",
f"我们把交叉中心和沟道中段各取一个同样大小的圆，两个场幅相减，就得到表里的交叉超量。前两行将直角改为圆角并把沟道长由 {sharp['lc_nm']:g} 微调至 {fillet['lc_nm']:g} 纳米以保持等面积，超量分别是 {sharp['cross_minus_chan_mT']:.2f} 和 {fillet['cross_minus_chan_mT']:.2f} 毫特斯拉，矫顽场都在 {hc(sharp)} 毫特斯拉。",
f"探针收窄到 {hall['wp_nm']:g} 纳米，超量降到 {hall['cross_minus_chan_mT']:.2f}，接近减半。矫顽场却只提高一个场步。为了保持面积，我们同时加长了沟道，所以更有把握的结论是交叉区场差变小了。",
"翻到第 9 页，看看材料本身不容易维持垂直磁化时会怎样。"),
("靠近各向异性临界区","指左图横轴 5.2 处，再向左移到 4.8。",
f"刚才材料的垂直各向异性比较强，撤场后的剩磁几乎看不出差别。我们把各向异性常数慢慢调低。横轴以一万焦每立方米为单位，虚线是无限大薄膜的估计值 {crit/1e4:.3f}，有限尺寸的样品还会受形状影响。",
f"看到 5.2 这一列，方片和长方形的面外剩磁已经分别降到 {mr(5.2)[0]} 和 {mr(5.2)[1]}。窄探针霍尔条、圆环和窄条带仍接近一。再降到 4.8，只剩下 {thin['w_nm']:g} 纳米窄条带还能维持接近饱和的状态。",
f"它也有极限。到 4.4，剩磁只剩 {mr(4.4)[0]}。我们测的是从正饱和撤场这条路径，只能把变化限定在两个采样点之间，不能凭折线读出精确临界值。",
"翻到第 10 页，看更换网格和求解方法后的结果。"),
("网格、求解器与成核位置","先指左图每组彩色点和黑星，再看表中 Hall bar 一行。",
f"左边比较了五组 GPU 设置。网格加密、收紧停止阈值，或者改变横向微扰，四种结构的先后顺序都没变。但绝对值有变化，尤其把微扰减小十倍，窄探针霍尔条的区间上移了 {max(delta):g} 毫特斯拉。这也提醒我们谨慎看待一个场步的差距。",
f"黑星是 CPU 的下降支。圆环和窄条带与标准结果重合。方片高一个场步，跟无进动 LLG 的结果一致。CPU 没有算霍尔条，也没算返回支。",
f"右表看的是空间位置。举霍尔条为例，1 纳米网格下把场加深到负 {abs(eh['llg_field_1nm_mT']):g} 毫特斯拉，最早反向的区域沿沟道只到正负 {hx:.1f} 纳米，离正负 {xp:g} 纳米的探针中心还很远。四种结构起核的区域都和粗网格一致。重放场更强，所以不能据此说反向区域大小也一样。",
"翻到第 11 页，把这些结果用于选型。"),
("四种约束下的选择","按最左列逐行指，重点看每行最右侧的限制。",
f"如果有足够的长度，又希望在弱各向异性下保住面外剩磁，我们会先选 {thin['w_nm']:g} 纳米条带。它比方片多出 {gain:g} 毫特斯拉。要求没有尖角而且连续，就选圆环，增量是 {mid(ring)-mid(sq):g} 毫特斯拉。",
f"如果长度也受限，开槽膜在 {fp['lx_nm']:g} 纳米见方的外框里还能提高 {mid(frame)-mid(sq):g} 毫特斯拉。要接六个端子，就优先考虑窄探针霍尔条。选它的理由是交叉区的场更接近沟道中段，至于输运效果，还需要另外测。",
"这张表只列连通结构。阵列要是拿最后一条翻转的场来比，会高估它保持原状态的能力。",
"翻到第 12 页，回到开场的问题。"),
("结论与下一步","指前三行后稍停，说明模型边界。",
f"回到最初的问题。只把方片拉长一点，中心仍有很强的退磁场，所以翻转场变化很小。把宽度压到 {thin['w_nm']:g} 纳米，侧边足够靠近成核区，矫顽场才明显提高。这一趋势经过网格和求解方法的对照。",
"我们用的是零温、无缺陷、没有 DMI 的教学模型。现在能回答的是哪种形状更容易保住面外磁化，还不能说霍尔电导已经量子化，也不能说居里温度提高了。",
"下一步想换成文献里的低温材料参数，再加上刻蚀产生的粗糙边缘，看看最先翻转的地方会不会变。我的汇报到这里，谢谢各位老师。",
"停在总结页。提问时按需切到 B1 至 B4。")]


backup=[
("为什么零场下没有自发分畴？","指 B1 的蓝柱和紫柱。",
f"蓝柱向下，说明分畴确实省了退磁能。但在畴壁里，相邻磁矩方向不同，磁矩还要偏离易轴。交换和各向异性的代价加起来更大，三根紫柱都向上。双畴态比所比较的近单畴态高 {min(r['delta_total_J_m3'] for r in energy.values())/1000:.2f} 到 {max(r['delta_total_J_m3'] for r in energy.values())/1000:.2f} 千焦每立方米。"),
("怎样看出磁矩没有整齐地一起转？","指 B2 左图上排谷底和右表最小模长。",
f"单个磁矩的归一化模长接近一。先把方向不同的磁矩做矢量平均，再取模，就会出现低谷。左图在负 {snapshot:g} 毫特斯拉，右表在更接近阈值的端点。停止阈值从 0.01 收紧到 0.005 度每纳秒，全部 {total} 条支路仍在同一区间。"),
("审计数字该怎样理解？","指 B3 的记录、步差和 FFT 三行。",
f"一阶段的 {audit['audited_directories']} 是审计目录数。二阶段的 {records:,} 是扫场记录条数，减掉 {anchors} 个重复使用的起点，才得到 {solves:,} 次扫场求解。{len(ia['retry_minus_1mT'])} 个算例重放时还要多加一个场步。另有三条新增细网格轨迹末段出现舍入量级的能量上浮，不能说严格逐步单调。"),
("怎样回答设计适用范围？","切到 B4，按提问只讲对应一行。",
"先说清提问针对的是撤场、首次反向、整体过零还是完全翻转。只有比较相同的量，才有意义。遇到器件问题，我会先说模拟支持哪种几何，再说明哪些电学性质还没算。")]
card=[
("退磁场", "磁化朝上，膜内自场朝下。负值曲线向上翘，表示反向场变弱。"),
("交换长度", f"约 {lex:.2f} nm。第一阶段用它划边缘带和核心区，窄条宽度约为它的 {thin['w_over_lex']:.1f} 倍。"),
("核与畴壁", "核是最先反向的一小块区域。畴壁连接不同磁畴，磁矩转向要付出能量。"),
("剩磁", "先正饱和再撤场，读取面外磁化。1.000 是保留三位小数的结果。"),
("矫顽场", "分别取下降和返回支整体过零的场幅区间，再平均两支对应端点。中点只便于比较。"),
("多步翻转", f"四条阵列 {plateaus[4]}，五条阵列 {plateaus[5]}。保持原方向看首次反向。"),
("重放与扫场", "BB 扫场读区间，无进动 LLG 找位置。超驱动改变首帧范围，伪时间仅表示先后。"),
("四个中点", "、".join(f"{n} {mid(r):g}" for n,r in zip(names,designs))+" mT。"),
("答辩边界", "只比较磁性。几何连通不等于输运已验证，零温结果不能推断居里温度。")]
qa=[
("QAH 和这里的微磁计算有什么关系？",
"我们把撤场后能否保留面外磁化当作器件设计中的一个磁学问题。即使剩磁很高，也还缺少电子结构和输运证据，不能据此判断霍尔电导是否量子化。"),
("核心区场差能直接换算成矫顽场差吗？",
f"不能。{core:.2f} mT 来自固定均匀磁化的静态计算。真正翻转时磁矩会偏转，交换场和自场也随之变化。需要沿扫场路径找失稳区间。"),
("宽度越小，矫顽场一定越高吗？",
f"这 {len(widths)} 个等面积矩形确实单调升高，但长度同时变化。最窄只算到 {thin['w_nm']:g} nm，也没有加入真实边缘缺陷，不能继续往更窄的尺寸外推。"),
("阵列为什么不能只报完全翻转场？",
f"间隙 {g4[1]} nm 的四条阵列在 {g4[2]} mT 已有一半反向，直到 {g4[4]} mT 才全翻。若要求每条都保持原方向，应该看前者。过零后是否继续加扰也会影响后续平台。"),
("为什么说窄探针值得试，又不强调那 1 mT？",
f"场差由 {sharp['cross_minus_chan_mT']:.2f}–{fillet['cross_minus_chan_mT']:.2f} 降到 {hall['cross_minus_chan_mT']:.2f} mT，改善较明确。矫顽场只差一个步长，两区间接触，沟道长度也变了，无法单独归因给探针。"),
("弱各向异性的结果有何实际意义？",
"当材料的垂直易轴优势很小时，几何会影响撤场后能否保持面外磁化。有限尺寸还会改变与无限大膜的差别。这里比较的是特定撤场路径，不给材料定临界温度。"),
("1 nm 超驱动和 FFT 补零会改变结论吗？",
f"超驱动能改变首帧反向区的大小，所以只核对区域。FFT 补零不改物理网格。五个状态中，圆环与霍尔条的最大总场绝对差分别约为 {err[0]*1e16:.2f}×10⁻¹⁶ 和 {err[1]*1e16:.2f}×10⁻¹⁶ T。局部场近零时逐点相对误差会放大。"),
("CPU 是否独立验证了四种结构的双支排序？",
f"只核对了三种几何的下降支。圆环和窄条带与标准 BB 对齐。方片是 {span(E[ids[0]]['Hc_oommf_2nm_down'])} mT，比 BB 高一个场步，与无进动 LLG 一致。四种结构的完整排序来自五组 GPU 设置。")]
sources=[
"Group A、B、C 与 E 汇总表","环境配置、材料参数与 DESIGN_RESULTS 第 1 节","results.json 和 demag_factors.csv",
"verification_details.json、final_audit.json 与 local_reversal.json","Group A 汇总表","Group B 汇总表与六组下降支 1 mT 记录",
"Group A、B 汇总表与开槽膜首反向快照坐标","Group C 汇总表","Group D 汇总表","Group E 汇总表与完整性审计",
"Group A 至 D 汇总表","两阶段审计与第二阶段计划 F1、F2","results.json 中的零场能量比较",
"final_audit.json 与 verification_details.json","final_audit.json 与 integrity_audit.json","DESIGN_RESULTS 第 3 至 7 节"]
cues=[
f"从最初拉长方片几乎无效，讲到窄条提高 {gain:g} mT。四个数字均为双支区间中点。",
"撤场看剩磁，反向场看过零。交换长度用于分区，BB 用于扫场，LLG 用于定位。",
f"看剖面两端上翘。长方形边缘带占 {edge['rectangle']:.2f}%，但到中心，两种形状的场差已明显缩小。",
f"指三行快照。区间与最低模长 {trough:.2f} 来自 ±185 mT 细扫，左图 −{snapshot:g} mT 重放最低约 0.42。下一步把侧边移近成核区。",
f"从左向右读。前两点只差一个步长，继续收窄后核心场幅降低 {drop:.1f} mT。长度也在变。",
"指两条孤立单条虚线。内条先翻后会改变外条处的杂散场。首次反向、过零、全翻需分别报告。",
"圆环与同宽直条比，开槽膜与同宽直条比。指出桥区未提前翻转，电学连通只按几何讨论。",
f"红圈都在两交叉之间。圆角方案等面积微调沟道 {sharp['lc_nm']:g}→{fillet['lc_nm']:g} nm；窄探针方案沟道加长至 {hall['lc_nm']:g} nm，交叉超量近乎减半，矫顽场只移 1 mT。",
"依次读 5.2、4.8 和 4.4 三个采样点。剩磁按正饱和撤场统计，未证明全局基态。",
"彩色点给出五组 GPU 排序。黑星只覆盖三种几何的下降支。超驱动重放只能比较成核区域。",
"先按端口与占地筛选，再比较双支场。若要保持整个阵列原状，另用首次反向场。",
"回扣中心强退磁平台与宽度。低温材料参数和刻蚀边缘属于后续计划。谢谢各位老师。",
*[x[2] for x in backup]]
assert len(sources)==len(cues)==16 and len(script)==12 and len(qa)==8


def attach_notes(prs):
    for j,s in enumerate(prs.slides):
        tf=s.notes_slide.notes_text_frame
        tf.clear()
        for i,txt in enumerate([("讲解    "+timecodes[j]) if j<12 else "备份讲解",cues[j],"","","依据",sources[j]]):
            p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
            if not txt:
                continue
            if i in (1,5):
                p._p.get_or_add_pPr().append(parse_xml(f'<a:buChar {nsdecls("a")} char="•"/>'))
            r=p.add_run()
            r.text=txt
            set_run_font(r,12,BODY,i in (0,4))


def paragraphs():
    yield "Title",TITLE.replace("QAH"," QAH ")
    yield "lead",f"结题答辩讲稿    正片 12 页，共 {sum(durations)//60} 分钟。方括号内的动作提示不用念。"
    for j,(title,tip,*body) in enumerate(script):
        yield ("page" if j and j%2==0 else "section"),f"P{j+1}    {title}    {timecodes[j]}（{durations[j]} 秒）"
        yield "hint","【"+tip+"】"
        for line in body[:-1]:
            yield "body",line
        yield "hint","【"+body[-1]+"】"
    yield "page","备份页解说"
    yield "lead","按问题选用，不计入正片时间。"
    for j,(title,tip,answer) in enumerate(backup,1):
        yield "question",f"B{j}    {title}"
        yield "hint","【"+tip+"】"
        yield "body",answer
    yield "page","上台前 1 分钟概念速记卡"
    for k,v in card:
        yield "question",k
        yield "body",v
    yield "page","答辩高频问答"
    for j,(q,a) in enumerate(qa,1):
        yield "question",f"Q{j}    {q}"
        yield "answer",a


def make_texts():
    doc=Document()
    doc.core_properties.author="孙煜凡、韦中天"
    doc.core_properties.title=TITLE+" 结题答辩讲稿"
    sec=doc.sections[0]
    sec.page_width,sec.page_height=Cm(21),Cm(29.7)
    sec.left_margin=sec.right_margin=Cm(2.05)
    sec.top_margin=sec.bottom_margin=Cm(1.95)
    sec.header_distance=sec.footer_distance=Cm(.9)
    def write(p,t,pt,col=BODY,bold=False):
        run=p.add_run(t)
        run.bold=bold
        run.font.name=LATIN
        run.font.size=WP(pt)
        run.font.color.rgb=WC.from_string(col)
        fonts=run._r.get_or_add_rPr().rFonts
        fonts.set(wqn("w:eastAsia"),EA)
        return run
    write(sec.header.paragraphs[0],"南京大学物理学院    电磁学课程 / 大创结题答辩",9.5,MUTED)
    f=sec.footer.paragraphs[0]
    f.alignment=2
    write(f,"QAH 薄膜形状优化     /     ",9.5,MUTED)
    fld=OxmlElement("w:fldSimple")
    fld.set(wqn("w:instr"),"PAGE")
    f._p.append(fld)
    lines=[]
    specs={
        "Title":(18,INK,True,29,0,8),"section":(15,NAVY,True,25,14,6),
        "page":(15,NAVY,True,25,0,7),"question":(12.5,NAVY,True,20,7,3),
        "hint":(11,NAVY,True,18,0,4),"lead":(11,MUTED,False,19,0,7),
        "body":(12,BODY,False,21,0,6),"answer":(11.5,BODY,False,18,0,4)}
    for kind,t in paragraphs():
        style={"Title":"Title","section":"Heading 1","page":"Heading 1","question":"Heading 2"}.get(kind,"Normal")
        p=doc.add_paragraph(style=style)
        sz,col,bold,line,before,after=specs[kind]
        write(p,t,sz,col,bold)
        pf=p.paragraph_format
        pf.page_break_before=kind=="page"
        pf.keep_together=True
        pf.keep_with_next=style!="Normal"
        pf.line_spacing=WP(line)
        pf.space_before=WP(before)
        pf.space_after=WP(after)
        xml=p._p.get_or_add_pPr()
        xml.append(OxmlElement("w:snapToGrid"))
        xml[-1].set(wqn("w:val"),"0")
        marker={"Title":"# ","section":"## ","page":"## ","question":"### "}.get(kind,"")
        lines.append(marker+t if kind!="hint" else "**"+t+"**")
        if kind=="Title":
            lines.append(f"[配套结题答辩 PPT]({PPT.name})")
    md="\n\n".join(lines)+"\n"
    buf=BytesIO()
    doc.save(buf)
    assert [p.text for p in Document(BytesIO(buf.getvalue())).paragraphs]==[t for _,t in paragraphs()]
    assert all(t in md for _,t in paragraphs())
    return md,buf.getvalue()


def inspect_ppt(data):
    """Reopen the serialized presentation. Ignore intentional background layers."""
    from PIL import ImageFont
    from functools import lru_cache
    from os import environ
    fonts=Path(environ.get("WINDIR","C:/Windows"))/"Fonts"
    @lru_cache(None)
    def face(east,bold,pt):
        name=("msyhbd.ttc" if bold else "msyh.ttc") if east else ("segoeuib.ttf" if bold else "segoeui.ttf")
        return ImageFont.truetype(str(fonts/name),round(pt*4))
    def fit(tf,w,h,slide_index,table=False):
        for para in tf.paragraphs:
            measured=0
            for run in para.runs:
                size=run.font.size.pt
                assert 10.5<=size<=12 if table else size>=10
                if fonts.exists():
                    for token in re.findall(r"[\x00-\x7f]+|[^\x00-\x7f]+",run.text):
                        measured+=face(ord(token[0])>127,run.font.bold,size).getlength(token)/4
            assert measured<=w*72, (slide_index,para.text,measured,w*72)
            assert all(run.font.size.pt*1.2<=h*72 for run in para.runs), (slide_index,para.text,h)
    pres=Presentation(BytesIO(data))
    assert len(pres.slides)==16 and (pres.slide_width,pres.slide_height)==(Inches(W),Inches(H))
    counts=dict(shapes=0,pictures=0,tables=0,notes=0,runs=0,note_runs=0,sub=0,sup=0)
    with ZipFile(BytesIO(data)) as z:
        assert z.testzip() is None
        for j,s in enumerate(pres.slides,1):
            assert s.has_notes_slide
            nt=s.notes_slide.notes_text_frame.text
            assert cues[j-1] in nt and sources[j-1] in nt
            counts["notes"]+=1
            objects=[]
            for sh in s.shapes:
                counts["shapes"]+=1
                assert 0<=sh.left and 0<=sh.top and sh.left+sh.width<=Inches(13.34) and sh.top+sh.height<=Inches(7.51),(j,sh.name)
                if sh.shape_type==MSO_SHAPE_TYPE.PICTURE:
                    counts["pictures"]+=1
                    iw,ih=sh.image.size
                    original=iw*(1-sh.crop_left-sh.crop_right)/(ih*(1-sh.crop_top-sh.crop_bottom))
                    assert abs((sh.width/sh.height)/original-1)<1e-5,(j,sh.name)
                elif sh.has_table:
                    counts["tables"]+=1
                    for rr,row in enumerate(sh.table.rows):
                        for cc,cell in enumerate(row.cells):
                            fit(cell.text_frame,sh.table.columns[cc].width.inches-.11,row.height.inches-.03,j,True)
                elif sh.has_text_frame and sh.text.strip():
                    fit(sh.text_frame,sh.width.inches-.06,sh.height.inches-.04,j)
                    if sh.name=="Title":
                        expected=(34,40) if j==1 else (22,26)
                        assert all(expected[0]<=r.font.size.pt<=expected[1] for r in sh.text_frame.paragraphs[0].runs)
                else:
                    continue
                objects.append(sh)
            assert sum(sh.name=="Title" for sh in objects)==1
            for a,b in combinations(objects,2):
                dx=min(a.left+a.width,b.left+b.width)-max(a.left,b.left)
                dy=min(a.top+a.height,b.top+b.height)-max(a.top,b.top)
                assert min(dx,dy)<=Inches(.001),(j,a.name,b.name,dx,dy)
            for prefix,counter in (("slides/slide","runs"),("notesSlides/notesSlide","note_runs")):
                root=ET.fromstring(z.read(f"ppt/{prefix}{j}.xml"))
                assert not list(root.iter(qn("a:outerShdw")))
                assert all(el.get("idx")=="0" for el in root.iter(qn("a:effectRef")))
                for run in root.iter(qn("a:r")):
                    txt=run.findtext(qn("a:t")) or ""
                    assert not any(k in txt for k in ("**","###","$","\\","^","{","}","~",chr(96)))
                    pr=run.find(qn("a:rPr"))
                    assert pr.find(qn("a:latin")).get("typeface")==LATIN
                    assert pr.find(qn("a:ea")).get("typeface")==EA
                    counts[counter]+=1
                    if "baseline" in pr.attrib:
                        counts["sup" if int(pr.get("baseline"))>0 else "sub"]+=1
    assert counts["sub"] and counts["sup"] and counts["pictures"]==10
    print("PASS: 12+4, bounds, foreground overlap, text fit, crops, markup, XML fonts, notes:",counts)


def main():
    pres=make_deck()
    attach_notes(pres)
    buf=BytesIO()
    pres.save(buf)
    data=buf.getvalue()
    inspect_ppt(data)
    md,word=make_texts()
    PPT.write_bytes(data)
    SCRIPT.with_suffix(".md").write_text(md,encoding="utf-8")
    SCRIPT.with_suffix(".docx").write_bytes(word)
    print("PASS: Word = Markdown content, 12+4, 13:00, 1-minute card, 8 questions")


if __name__=="__main__":
    main()

