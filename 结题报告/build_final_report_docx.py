"""从同目录 Markdown 构建课程报告。运行 python build_final_report_docx.py。
仅依赖 python-docx 与 Pillow，不启动模拟。所有路径相对于脚本自身。
源表与正文不一致时中止。更新数据后应重新审校相应段落与数据表。
"""
import csv
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import quote
from zipfile import ZipFile

import docx
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
P = ROOT / 'simulations' / 'shape_comparison'
Q = ROOT / 'simulations' / 'shape_design'
MD = BASE / '基于微磁学模拟探讨量子反常霍尔效应的退磁场效应_结题报告.md'
OUT = MD.with_suffix('.docx')
if not __debug__:
    raise RuntimeError('请勿以 -O 关闭数据校验')


def read(path):
    return path.read_text(encoding='utf-8-sig')


def load(path):
    return json.loads(read(path))


def interval(pair):
    if pair is None:
        return '—'
    return '–'.join(f'{v:g}' for v in sorted(map(abs, pair)))


def hc(r):
    return interval([r['Hc_lo_mT'], r['Hc_hi_mT']])


def sci(x):
    m, e = f'{x:.2e}'.split('e')
    return m + '×10' + str(int(e)).translate(str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹'))


def matrix(headers, rows, left=(0,)):
    header = headers.split(';')
    def line(values):
        assert len(values) == len(header)
        return '| ' + ' | '.join(map(str, values)) + ' |'
    return '\n'.join([line(header), line([':---' if i in left else '---:' for i in range(len(header))]),
                      *(line(row) for row in rows)])


def data_tables():
    """跨格式逐字段核验，按同一字段生成所有带编号的数据表。"""
    report = read(P / 'RESULTS.md')
    checklist = read(P / 'validation/FINAL_CHECKLIST.md')
    design = read(Q / 'DESIGN_RESULTS.md')
    theory = ROOT / '理论学习资料'
    assert '交换质量' in read(theory / '理论学习总结.md')
    assert '体积平均' in read(theory / '6-后续阶段理论要点.md')
    baseline = read(ROOT / 'simulations/baseline/README.md')
    for v in ['2.8×10⁻¹⁵', '0.940862174324', '3×10⁵ A/m', '5×10⁻¹² J/m', '8×10⁴ J/m³', '0.5 / 2.21×10⁵ m/(A·s)']:
        assert v in baseline, v
    for v in ['726', '12/12', '180–185', '24 条', '82 项']:
        assert v in checklist, v
    for v in ['3.27 mT', '5.70 mT', '163.15', '163.04', '166.31', '±23 nm', '±21 nm', '±7 nm', '±3 nm']:
        assert v in report, v
    for v in ['28.3%', '55.38 mT', '51 mT', '−1.57×10⁻⁸', '−1.35×10⁻⁸', '−3.24×10⁻⁸',
              '20% 和 60%', '58.32 nm', '39.80 nm', '8.01 mT', '±121 nm', '10 ps', '20 个采样点']:
        assert v in design, v
    s = load(P / 'analysis/results.json')
    assert s['numerical_acceptance_complete'] and not (s['failed_checks'] or s['pending'])
    assert len(s['checks']) == 82 and all(s['checks'].values())
    assert len(s['verification']) == 12 and len(s['refined_coercivity']) == 6
    assert all(min(map(abs, r['remanence'])) > .999999 for r in s['metrics'])
    for r in s['verification']:
        assert r['bracket_T'] == r['tight_bracket_T'] and list(map(abs, r['bracket_T'])) == [.18, .185]
    for r in s['refined_coercivity']:
        assert (r['coercivity_low_T'], r['coercivity_high_T']) == (.18, .185)
    assert all(x['passed'] and x['final_spin_max_difference'] == 0 for x in s['reversal_trajectories'])
    assert all(abs(x['N_field']-x['N_energy']) < 1e-12 for x in s['volume_demag_factors'])
    names = dict(square='方片', circle='圆片', rectangle='长方片')
    fields = [x for x in s['uniform_z_local_demag']['fields'] if x['cell_nm'] == 1]
    assert [r['shape'] for r in fields] == list(names)
    assert round(abs(fields[1]['core']['B_mT']-fields[2]['core']['B_mT']), 2) == 3.27
    assert round(abs(fields[1]['all']['B_mT']-fields[2]['all']['B_mT']), 2) == 5.70
    z = 'N<sub>z</sub>'
    tables = [matrix(f'形状;全片 {z};核心 {z};核心场;边缘场;边缘占比',
                     [[names[r['shape']], f"{r['all']['N']:.6f}", f"{r['core']['N']:.6f}",
                       f"{r['core']['B_mT']:.2f}".replace('-', '−'), f"{r['edge']['B_mT']:.2f}".replace('-', '−'),
                       f"{r['edge']['cells']/r['all']['cells']:.2%}"] for r in fields])]
    energy = []
    for r in s['domain_energy_comparison']:
        vals = [r['delta_'+k+'_J_m3'] for k in ('demag', 'exchange', 'anisotropy', 'total')]
        assert vals[0] < 0 < vals[-1] and abs(sum(vals[:3])-vals[-1]) < 1e-6
        energy.append([names[r['shape']], *[f'{x:+,.2f}'.replace('-', '−') for x in vals],
                       f"{r['domain_mean_abs_mz']:.5f}"])
    tables.append(matrix('形状;退磁;交换;各向异性;总差值;〈∣m<sub>z</sub>∣〉', energy))
    fa = load(P / 'validation/final_audit.json')
    ref_map = {(r['shape'], r['cell_nm'], r['branch'], r['stop']): r['min_norm'] for r in fa['refined_reversal']}
    ref_rows = []
    for key, cn_name in names.items():
        dn_str = f"{ref_map[key, 2, 0, .01]:.4f} / {ref_map[key, 1, 0, .01]:.4f}"
        up_str = f"{ref_map[key, 2, 1, .01]:.4f} / {ref_map[key, 1, 1, .01]:.4f}"
        ref_rows.append([cn_name, dn_str, up_str])
    tables.append(matrix('形状;下降支 −185 mT;返回支 +185 mT', ref_rows))
    groups = []
    n_fields = 0
    for g, n in zip('abcde', (7, 12, 3, 26, 4)):
        path = Q / 'analysis' / f'group_{g}_summary'
        rows = load(path.with_suffix('.json'))
        with path.with_suffix('.csv').open(encoding='utf-8-sig', newline='') as f:
            csvrows = list(csv.DictReader(f))
        assert len(rows) == len(csvrows) == n
        for item, raw in zip(rows, csvrows):
            assert raw.keys() == item.keys()
            for k, v in item.items():
                assert raw[k] == (str(v) if v is not None else ''), (g, item['shape'], k)
                n_fields += 1
            if g in 'abd':
                d,u = (item['bulk_down_mT'],item['bulk_up_mT']) if g=='b' else (item['bc_down_mT'],item['bc_up_mT'])
                assert [(u[0]-d[1])/2,(u[1]-d[0])/2] == [item['Hc_lo_mT'],item['Hc_hi_mT']]
        groups.append(rows)
    a, b_rows, c, d_rows, e_rows = groups
    b = {x['shape']:x for x in b_rows}
    d = {(x['shape'], x['Ku_1e4']):x for x in d_rows}
    e = {x['shape']:x for x in e_rows}
    assert all(x['area_nm2']==40000 and x['llg_flipped'] for x in a)
    assert round(a[-1]['core_Hd_z_mT']-a[0]['core_Hd_z_mT'],2) == 55.38
    assert a[-1]['Hc_mid_mT'] - a[0]['Hc_mid_mT'] == 51
    assert round(5100/a[0]['Hc_mid_mT'],1) == 28.3
    tables.append(matrix(f'长 × 宽;w/ℓ<sub>ex</sub>;全片 {z};核心 {z};核心场;矫顽场;最小模长',
                         [[f"{x['lx_nm']:g} × {x['w_nm']:g}",f"{x['w_over_lex']:.1f}",f"{x['Nz_full']:.5f}",
                           f"{x['Nz_core']:.5f}",f"−{abs(x['core_Hd_z_mT']):.2f}", hc(x),
                           f"{x['llg_min_mnorm']:.4f}"] for x in a]))
    arrays = []
    for n, size in [(4,'200x50'),(5,'400x20')]:
        for gap in (10,20,40):
            x = b[f'array_{n}x{size}_g{gap}']
            fr = interval(x['first_rev_down_mT'])
            assert x['multi_step'] and fr == interval(x['first_rev_up_mT'])
            assert (fr == hc(x)) == (n == 4)
            assert abs(sum(x['full_flip_down_mT'])-sum(x['first_rev_down_mT']))/2 == x['plateau_width_mT']
            arrays.append([n, gap, fr, hc(x), interval(x['full_flip_down_mT']),interval(x['full_flip_up_mT']),
                           int(x['plateau_width_mT'])])
    tables.append(matrix('条数;间隙;首次反向;双支过零;完全翻转（降）;完全翻转（返）;降支间距', arrays, ()))
    compact = []
    for key, name, area, field in [('ref_circle','实心圆','中心','core'),('ring_w58','宽环','环中线带','midline_band'),
                                   ('ring_w40','窄环','环中线带','midline_band'),('slotted_frame','开槽膜','内条核心','core')]:
        x = b[key]
        compact.append([name,f"{x['area_nm2']:,.0f}",f"{x['Nz_full']:.5f}",area,
                        f"−{abs(x[field+'_Hd_z_mT']):.2f}", hc(x)])
    tables.append(matrix(f'几何;面积;全片 {z};取样区;局部场;矫顽场', compact,(0,3)))
    tables.append(matrix('探针;尺寸组合;交叉中心;沟道中段;超量;矫顽场',
                         [[name,' / '.join(f'{x[k]:g}' for k in ('lc_nm','wp_nm','rf_nm')),
                           f"−{abs(x['cross_Hd_z_mT']):.2f}",f"−{abs(x['chan_Hd_z_mT']):.2f}",
                           f"{x['cross_minus_chan_mT']:.2f}", hc(x)] for name,x in zip(['直角','圆角','窄探针'],c)]))
    r = d['strip_w20',5.2]
    assert r['bc_down_mT']==[-46,-45] and r['bc_up_mT']==[44,45] and hc(r)=='44.5–45.5'
    assert all(d[k,5.2]['Mr_rev_frac']==0 for k in ('ref_square','ref_rect4'))
    assert round(d['ring_w40',4.8]['zero_lowest_mz'],5)==.00010
    assert hc(d['strip_w20',4.8])=='17–18'
    keys = ['ref_square','ref_rect4','hallbar_narrow_probe','ring_w40','strip_w20']
    tables.append(matrix('K<sub>u</sub>;方片;长方片;窄探针 Hall bar;窄环;窄条带',
                         [[f'{ku:.1f}', *[f"{d[k,ku]['Mr_pos']:.3f}" if (k,ku) in d else '—' for k in keys]]
                          for ku in (8.,6.,5.6,5.2,4.8,4.4)], ()))
    env = load(Q / 'env-spec.json')
    cpu = env['cross_validation']
    assert env['solver']=='magnum.np' and env['magnumnp']=='2.2.0' and env['dtype']=='torch.float64'
    assert cpu['solver']=='OOMMF 2.0b0' and cpu['mesh_nm']==2 and cpu['branch']=='descending'
    assert set(cpu['shapes'])=={x['shape'] for x in e_rows if x['Hc_oommf_2nm_down']}
    assert set(cpu['shapes'])=={'ref_square','strip_w20','ring_w40'}
    labels = dict(ref_square='方片',hallbar_narrow_probe='窄探针',ring_w40='窄环',strip_w20='窄条带')
    assert list(e)==list(labels)
    cols = ('Hc_2nm_std','Hc_1nm','Hc_tol005','Hc_eps1e4','Hc_eps1e2','Hc_oommf_2nm_down')
    for key in cols[:-1]:
        assert all(x[key][1] < y[key][0] for x,y in zip(e_rows,e_rows[1:]))
    assert all(x[cols[0]]==x[cols[2]]==x[cols[4]] for x in e_rows)
    assert sci(max(x['dNz_mesh'] for x in e_rows))=='8.80×10⁻⁴'
    assert sci(max(x['dMr_mesh'] for x in e_rows))=='3.07×10⁻⁸'
    tables.append(matrix('几何;2 nm;1 nm;严格;ε = 10⁻⁴;ε = 10⁻²;CPU 降支',
                         [[labels[k], *[interval(x[key]) for key in cols]] for k,x in e.items()]))
    audit = load(Q / 'analysis/integrity_audit.json')
    counts = audit['counts']
    assert audit['status']=='PASS' and not audit['failures']
    assert [counts[k] for k in ('passed','GPU_field_solves','GPU_zero_initializations','OOMMF_points','LLG_paths')]==[67,9217,130,30,31]
    assert counts['GPU_field_rows']==9473 and counts['GPU_field_rows']-counts['reused_anchors']==counts['GPU_field_solves']
    assert audit['p_cutoff']['all_passed'] and audit['p_cutoff']['checked']==audit['p_cutoff']['required']==10
    assert audit['group_d_protocol']['seed_drift']==0 and audit['group_d_protocol']['resolved_branches']==52
    retries = {x['shape'] for x in a+b_rows if x['llg_field_mT']==
               (x['first_rev_down_mT'] if 'first_rev_down_mT' in x else x['bc_down_mT'])[0]-1}
    assert retries==set(audit['retry_minus_1mT']) and len(retries)==5
    spatial = []
    for k,field,extra in zip(('ref_square','strip_w20','ring_w40','hallbar_narrow_probe'),
                             (-185,-250,-225,-212),(3,18,18,15)):
        x=e[k]
        assert field==x['llg_field_1nm_mT']==audit['replays_1nm'][k]['b_target_mT']
        assert extra==x['overdrive_1nm_mT']==abs(field)-x['Hc_1nm'][1]
        assert x['nuc_converged_sustained_1nm'] and x['nuc_energy_nonincreasing_1nm']==(k=='ref_square')
        assert x['nuc_first_step_1nm'] < x['nuc_bulk_step_1nm'] < x['nuc_final_step_1nm']
        spatial.append([labels[k], f"−{abs(x['llg_field_2nm_mT']):g}",f'−{abs(field)}',extra,
                        *[f"±{x[f'nuc_{axis}_range_1nm'][1]:.1f}" for axis in ('x','y')], f"{x['nuc_first_cells_1nm']:,}"])
    tables.append(matrix('几何;2 nm 场;1 nm 场;Δb;x 范围;y 范围;反向单元数', spatial))
    fft = []
    for k in ('ring_w40','hallbar_narrow_probe'):
        f=audit['replays_1nm'][k]['fft']
        errors=f['field_errors']
        assert set(errors)=={'preflip','seeded','first_reverse','bulk_flip','converged'}
        maximum, relative, local = [max(v[name] for v in errors.values()) for name in
                                    ('max_abs_mu0H_T','relative_inf','max_pointwise_relative')]
        assert maximum < 1e-15 and relative < 1e-12 < local and sci(local) in design
        fft.append([labels[k], *['×'.join(map(str,f[key])) for key in ('native_fft_xyz','padded_fft_xyz')],
                    sci(maximum),sci(relative)])
    tables.append(matrix('几何;原生尺寸;补零尺寸;绝对误差;全局相对误差', fft))
    print(f'PASS 一阶段 82 项、12 支；A–E 共 {sum(map(len,groups))} 行、{n_fields} 字段 CSV/JSON 一致；二阶段 67/67；重放与 FFT 通过')
    return tables


NAVY, TEAL, INK, GRAY = '1B365D','116575','1C2C40','445D73'
WIDTHS = [[5,5,5],[2,2.8,2.8,2.5,2.5,2.4],[1.9,2.6,2.6,2.8,2.6,2.5],[3,6,6],
          [2.5,1.45,2.2,2.2,2.1,2.3,2.25],[1.2,1.2,2.15,2.15,3.1,3.1,2.1],
          [2.2,2.4,2.5,2.8,2.6,2.5],[2,3.45,2.6,2.6,1.95,2.4],
          [1.7,2.3,2.5,3.6,2.3,2.6],[1.95,2.1,2.1,2.1,2.15,2.15,2.45],
          [2.1,2.2,2.2,1.2,2.2,2.2,2.9],[2.2,3.2,3.2,3,3.4]]
FIGS = ['demag_comparison','domain_energy_competition','hysteresis_comparison','reversal_trajectory',
        'cross_mesh_reversal_odt','group_a_width_scan','group_b_compact_comparison',
        'group_c_hallbar_comparison','group_d_ku_phase_diagram','group_e_verification']


def tag(name, **attrs):
    el=OxmlElement('w:'+name)
    for k,v in attrs.items():
        el.set(qn('w:'+k),str(v))
    return el


def font(obj, size, color=INK, bold=False, sans=False):
    obj.font.name='Segoe UI' if sans else 'Cambria'
    obj.font.size=Pt(size)
    obj.font.color.rgb=RGBColor.from_string(color)
    obj.font.bold=bold
    obj.font.italic=False
    fonts=obj._element.get_or_add_rPr().rFonts
    for key in list(fonts.attrib):
        if 'theme' in key.lower():
            del fonts.attrib[key]
    fonts.set(qn('w:eastAsia'),'Microsoft YaHei' if sans else 'SimSun')
    return obj


def layout(p, before=0, after=5, line=18, align=Align.JUSTIFY, keep=False):
    p.alignment=align
    f=p.paragraph_format
    f.space_before=Pt(before)
    f.space_after=Pt(after)
    f.line_spacing=Pt(line) if line else 1.0
    f.keep_with_next=keep
    f.widow_control=True
    p._p.get_or_add_pPr().append(tag('snapToGrid',val=0))
    return p


def rich(p, s, size=11, color=INK, bold=False, sans=False):
    pattern=r'(\*\*.+?\*\*|<sub>.+?</sub>|\[.+?\]\(.+?\)|〔[^〕]+〕)'
    for piece in re.split(pattern,s):
        if not piece:
            continue
        if piece.startswith('**'):
            rich(p,piece[2:-2],size,NAVY,True,True)
        elif piece.startswith('<sub>'):
            font(p.add_run(piece[5:-6]),size,color,bold,sans).font.subscript=True
        elif piece.startswith('〔'):
            font(p.add_run(piece),9,TEAL,False,True)
        elif (match:=re.fullmatch(r'\[(.+?)\]\((.+?)\)',piece)):
            label,link=match.groups()
            assert (BASE/link).is_file(),link
            rel=p.part.relate_to(quote(link),RT.HYPERLINK,is_external=True)
            node=tag('hyperlink')
            node.set(qn('r:id'),rel)
            run=font(p.add_run(label),size,TEAL,True,True)
            node.append(run._r)
            p._p.append(node)
        else:
            font(p.add_run(piece),size,color,bold,sans)


def field(p, code, fallback):
    p.add_run()._r.append(tag('fldChar',fldCharType='begin'))
    instr=tag('instrText')
    instr.set(qn('xml:space'),'preserve')
    instr.text=' '+code+' '
    p.add_run()._r.append(instr)
    p.add_run()._r.append(tag('fldChar',fldCharType='separate'))
    rich(p,str(fallback),9,NAVY,True,True)
    p.add_run()._r.append(tag('fldChar',fldCharType='end'))


def table(doc, text, index):
    data = [[s.strip() for s in row.strip('|').split('|')] for row in text.splitlines()]
    align=data.pop(1)
    widths=WIDTHS[index]
    assert len(widths)==len(align)
    t=doc.add_table(rows=0,cols=len(widths))
    t.autofit=False
    t.alignment=WD_TABLE_ALIGNMENT.CENTER
    for col,w in zip(t.columns,widths):
        col.width=Cm(w)
    prop=t._tbl.tblPr
    borders=tag('tblBorders')
    for edge in ('top','bottom','left','right','insideH','insideV'):
        borders.append(tag(edge,val='single' if edge in ('top','bottom') else 'nil',sz=8,color=NAVY))
    prop.append(borders)
    margins=tag('tblCellMar')
    for side,v in [('left',65),('right',65),('top',40),('bottom',40)]:
        margins.append(tag(side,w=v,type='dxa'))
    prop.append(margins)
    for i,row in enumerate(data):
        tr=t.add_row()
        trpr=tr._tr.get_or_add_trPr()
        trpr.append(tag('cantSplit'))
        if not i:
            trpr.append(tag('tblHeader'))
        for j,(cell,value) in enumerate(zip(tr.cells,row)):
            cell.width=Cm(widths[j])
            cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            fill=NAVY if not i else ('E9F3F6' if not index else ('FFFFFF' if i%2 else 'F0F4F8'))
            cell._tc.get_or_add_tcPr().append(tag('shd',fill=fill))
            al=Align.CENTER if not index else (Align.RIGHT if align[j].endswith(':') else Align.LEFT)
            p=layout(cell.paragraphs[0],0,0, (24 if i==0 else 36) if not index else 15,al, i==0)
            size=(10.5 if not i else 16) if not index else (9.5 if not i else 10)
            rich(p,value,size,'FFFFFF' if i==0 else (TEAL if not index else INK),not i or not index,not i or not index)


def setup(title):
    doc=Document()
    doc.core_properties.title=title
    doc.core_properties.author='南京大学物理学院电磁学课程项目'
    doc.core_properties.subject='退磁场、局域成核与面外磁化稳定性'
    doc.core_properties.comments=''
    sec=doc.sections[0]
    sec.page_width,sec.page_height=Cm(21),Cm(29.7)
    sec.left_margin=sec.right_margin=Cm(2.65)
    sec.top_margin=sec.bottom_margin=Cm(2.15)
    sec.header_distance=sec.footer_distance=Cm(1.1)
    sec.different_first_page_header_footer=True
    for name,sz in [('Normal',11),('Title',24),('Heading 1',17),('Heading 2',14),('Heading 3',12),('Caption',9.5)]:
        st=doc.styles[name]
        font(st,sz,INK if name=='Normal' else NAVY,name not in ('Normal','Caption'),name!='Normal')
        for border in st.element.xpath('./w:pPr/w:pBdr'):
            border.getparent().remove(border)
    for elem in sec._sectPr.xpath('./w:docGrid'):
        sec._sectPr.remove(elem)
    hdr=layout(sec.header.paragraphs[0],0,0,16,Align.LEFT)
    rich(hdr,'QAH 薄膜退磁场与几何设计',9,NAVY,True,True)
    border=tag('pBdr')
    border.append(tag('bottom',val='single',sz=6,space=4,color='97B4C4'))
    hdr._p.get_or_add_pPr().append(border)
    foot=layout(sec.footer.paragraphs[0],0,0,16,Align.RIGHT)
    rich(foot,'南京大学物理学院　　电磁学课程结题报告　　　　',9,GRAY,False,True)
    field(foot,'PAGE',2)
    return doc


def digest(s):
    # 固定人工核对过的叙述数字顺序，防止表外数字被无意改动。
    tokens=re.findall(r'[−±+]?[\d⁰¹²³⁴⁵⁶⁷⁸⁹⁻₀₁₂.,]+%?',s)
    return hashlib.sha256(' '.join(tokens).encode()).hexdigest()


def build():
    expected=data_tables()
    md=read(MD).strip()
    blocks=re.split(r'\n\s*\n',md)
    title=blocks[0].removeprefix('# ')
    assert title==MD.stem.removesuffix('_结题报告')
    assert digest(md)=='5923bf8588451f342149d5c3f2864e7d312129729c5451f5eeb600c4bdd8cb25', '数字有变动，请对照源数据复核正文'
    doc=setup(title)
    rich(layout(doc.add_paragraph(),0,30,24,Align.LEFT),blocks[2],13,TEAL,True,True)
    p=layout(doc.add_paragraph(style='Title'),0,10,37,Align.LEFT)
    rich(p,title.replace('探讨','探讨\n'),23,NAVY,True,True)
    rich(layout(doc.add_paragraph(),0,12,24,Align.LEFT),blocks[1],14,GRAY,False,True)
    rich(layout(doc.add_paragraph(),0,30,18,Align.LEFT),blocks[3],11,GRAY,False,True)
    figures=[]
    nt=0
    section='cover'
    for block in blocks[4:]:
        if block.startswith('|'):
            if nt:
                assert block==expected[nt-1], f'表 {nt} 与源数据不符'
            table(doc,block,nt)
            nt+=1
        elif block.startswith('#'):
            hashes,s=block.split(' ',1)
            level=len(hashes)-1
            no=s.split('　')[0]
            new=no in ('1','3','3.2','3.3','3.4','4.2','4.3','4.4','4.5','4.6','5','5.3','6')
            if new:
                section=no
            size={1:17,2:14,3:12}[level]
            p=layout(doc.add_paragraph(style=f'Heading {level}'),0 if new else (18 if s=='摘要' else 7),
                     6,size+9,Align.LEFT,True)
            p.paragraph_format.page_break_before=new
            rich(p,s,size,TEAL if level==3 else NAVY,True,True)
        elif block.startswith('!['):
            caption,link=re.fullmatch(r'!\[(.+)\]\((.+)\)',block).groups()
            path=(BASE/link).resolve()
            i=len(figures)
            assert path==(P if i<5 else Q)/'figures'/(FIGS[i]+'.png')
            assert caption.startswith(f'图 {i+1}　')
            with Image.open(path) as image:
                if i>=5:
                    assert all(round(x)==300 for x in image.info['dpi'])
                image.verify()
            figures.append(path)
            p=layout(doc.add_paragraph(),4,0,None,Align.CENTER,True)
            im=p.add_run().add_picture(str(path),width=Cm(14.5 if i in (1,2,3,7) else 15.4))
            im._inline.docPr.set('descr',caption)
            p=layout(doc.add_paragraph(style='Caption'),2,6,15,Align.CENTER)
            rich(p,caption,9.5,GRAY,False,True)
        elif block.startswith('**表 '):
            p=layout(doc.add_paragraph(style='Caption'),4,4,15,Align.LEFT,True)
            rich(p,block,9.5,NAVY,True,True)
        elif block.startswith('> '):
            rich(layout(doc.add_paragraph(),2,6,22,Align.CENTER),block[2:],12,NAVY)
        elif block.startswith('〔'):
            rich(layout(doc.add_paragraph(),0,3,15,Align.LEFT),block,9.5,GRAY)
        else:
            compact=section in ('3.2','3.3','3.4','4.5','5')
            p=layout(doc.add_paragraph(),4 if doc._body._body[-2].tag==qn('w:tbl') else 0,
                     5,17 if compact else (20 if section=='cover' else 18.5),Align.JUSTIFY)
            rich(p,block,10 if block.startswith('**关键词') else (10.5 if compact else 11))
    assert nt==12 and len(figures)==10
    doc.save(OUT)
    check(OUT,figures,md)


def check(path,figures,md):
    doc=Document(path)
    paras=doc.paragraphs
    all_text='\n'.join([p.text for p in paras]+[c.text for t in doc.tables for row in t.rows for c in row.cells])
    residual={s:all_text.count(s) for s in ('**','###','$','<sub>','</sub>','![','](','\\mu','\\ell','@@')}
    assert not any(residual.values()),residual
    assert len(doc.tables)==12 and len(doc.inline_shapes)==len(figures)==10
    assert len(paras)>80
    assert len(doc.element.xpath('.//w:vertAlign[@w:val="subscript"]'))>20
    assert len(doc.element.xpath('.//w:hyperlink'))==15
    assert [int(m[1]) for p in paras if (m:=re.match(r'图 (\d+)　',p.text))]==list(range(1,11))
    assert [int(m[1]) for p in paras if (m:=re.match(r'表 (\d+)　',p.text))]==list(range(1,12))
    assert all(Cm(14.5)<=x.width<=Cm(15.5) for x in doc.inline_shapes)
    with ZipFile(path) as z:
        assert z.testzip() is None
        assert {z.read(n) for n in z.namelist() if n.startswith('word/media/')}=={p.read_bytes() for p in figures}
        assert b' PAGE ' in z.read('word/footer1.xml')
    chapters=[p.text for p in paras if p.style.name=='Heading 1' and p.text[0].isdigit()]
    assert len(chapters)==6
    print('PASS DOCX',docx.__version__,'章节',len(chapters),'段落',len(paras),'表格',len(doc.tables),'图片',len(doc.inline_shapes))
    print('汉字',len(re.findall('[一-鿿]',all_text)),'非空白字符（含表格和图题）',len(re.sub(r'\s','',all_text)),
          'Markdown 字符',len(md),'残留',residual)
    print(path)


if __name__=='__main__':
    build()

