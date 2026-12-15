"""eNSP .paper 解析器 —— 拆出「题目正文 + 设备清单 + 控制台端口 + 连线端口名」。

用法:
    python paper_parse.py <xxx.paper>                  # 打印摘要（人看）
    python paper_parse.py <xxx.paper> --json out.json  # 机器可读
    python paper_parse.py <xxx.paper> --topo out.topo  # 另存内嵌拓扑
    python paper_parse.py <xxx.paper> --port 2001      # 只看某台设备

要点（照抄不踩坑）:
  * .paper 是容器：容器头 + 题目正文（GBK），从 '<?xml version=' 起是内嵌 .topo；
    正文换行是 &#x0D;&#x0A; 或裸 \\r\\n，统一成 \\n 再读。
  * 端口索引从 0 起，按机型端口列表顺序，必须换算成真实口名才敢下 VLAN/Trunk。
  * 题目里写死的 MAC 与 dev@system_mac 必须一致（AP 的 mac-auth 靠它）。

端口名标注:
    无标记 = 已实测机型
    '~'   = 型号未收录，按 topo 里的 slot/interface 定义推测，落配置前用 display interface brief 复核
    '?'   = 既未收录也推不出，必须人工确认
"""

import sys
import re
import json
import html
import argparse
import xml.etree.ElementTree as ET

# 机型 → [(前缀, 起始号, 数量)]；索引 0 落在第一段的第一号上。
# 依据 eNSP list_models 的端口清单核对（2026-11）。
PORT_MAP = {
    # ---- 交换机 ----
    'S3700':   [('Ethernet0/0/', 1, 22), ('GigabitEthernet0/0/', 1, 2)],
    'S5700':   [('GigabitEthernet0/0/', 1, 24)],
    # ---- 无线控制器 ----
    'AC6605':  [('GigabitEthernet0/0/', 1, 24)],
    'AC6005':  [('GigabitEthernet0/0/', 1, 8)],
    # ---- AP ----
    'AP6050':  [('GigabitEthernet0/0/', 0, 2)],
    'AP4030':  [('GigabitEthernet0/0/', 0, 2)],
    'AP4050':  [('GigabitEthernet0/0/', 0, 2)],
    'AP7030':  [('GigabitEthernet0/0/', 0, 2)],
    'AP7050':  [('GigabitEthernet0/0/', 0, 2)],
    'AP9131':  [('GigabitEthernet0/0/', 0, 2)],
    'AP2010':  [('GigabitEthernet0/0/', 0, 3)],
    'AP8030':  [('GigabitEthernet0/0/', 0, 3)],
    'AP8130':  [('GigabitEthernet0/0/', 0, 3)],
    'AP2030':  [('GigabitEthernet0/0/', 0, 5)],
    'AP2050':  [('GigabitEthernet0/0/', 0, 5)],
    'AP3030':  [('GigabitEthernet0/0/', 0, 1)],
    'AP5010':  [('GigabitEthernet0/0/', 0, 1)],
    'AP6010':  [('GigabitEthernet0/0/', 0, 1)],
    'AP6510':  [('GigabitEthernet0/0/', 0, 1)],
    'AP6610':  [('GigabitEthernet0/0/', 0, 1)],
    'R250D':   [('GigabitEthernet0/0/', 0, 1)],
    # ---- 路由器 ----
    'AR2220':  [('GigabitEthernet0/0/', 0, 3)],
    'AR2240':  [('GigabitEthernet0/0/', 0, 3)],
    'AR3260':  [('GigabitEthernet0/0/', 0, 3)],
    'AR201':   [('Ethernet0/0/', 0, 9)],
    'AR1220':  [('GigabitEthernet0/0/', 0, 2), ('Ethernet0/0/', 0, 8)],  # 混合口，需复核
    # ---- 防火墙 ----
    'USG6000V': [('GigabitEthernet0/0/', 0, 1), ('GigabitEthernet1/0/', 0, 7)],
    'USG5500': [('GigabitEthernet0/0/', 0, 9)],
    # ---- 数据中心 / 其它 ----
    'CE6800':  [('GigabitEthernet1/0/', 0, 20)],
    'CE12800': [('GigabitEthernet1/0/', 0, 10)],
    'NE40E':   [('Ethernet1/0/', 0, 10)],
    'AD9430':  [('GigabitEthernet0/0/', 0, 28)],
    'HUB':     [('Ethernet0/0/', 1, 16)],
    'FRSW':    [('Serial0/0/', 1, 16)],
    'PC':      [('Ethernet0/0/', 0, 1)],
    'Server':  [('Ethernet0/0/', 0, 1)],
    'Client':  [('Ethernet0/0/', 0, 1)],
    'MCS':     [('Ethernet0/0/', 0, 1)],
}

# 拿到真实口名前，这些机型的映射需要人工复核
NEEDS_VERIFY = {'AR1220'}


def port_name(model, idx, derived=None):
    """索引 → 真实口名。返回 (名字, 可信度标记)。"""
    segs = PORT_MAP.get(model)
    mark = '~' if model in NEEDS_VERIFY else ''
    if not segs and derived:
        segs, mark = derived, '~'
    if not segs:
        return '?%d' % idx, '?'
    base = 0
    for prefix, start, count in segs:
        if idx < base + count:
            return '%s%d' % (prefix, start + (idx - base)), mark
        base += count
    return '#%d(超范围)' % idx, '!'


def derive_segs(dev_el, model):
    """型号未收录时，用 topo 里的 slot/interface 定义推测段表。

    paper XML 里设备形如 <dev ...><slot number="slot1">
        <interface sztype="Ethernet" interfacename="Ethernet" count="22"/></slot>
    interfacename 给前缀，count 给数量；起始号交换机常见从 1 起、其余从 0 起。
    """
    segs = []
    for slot in dev_el.iter('slot'):
        snum = slot.get('number') or ''
        m = re.search(r'(\d+)$', snum)
        slot_idx = m.group(1) if m else '0'
        for it in slot.iter('interface'):
            cnt = int(it.get('count') or 0)
            if cnt <= 0:
                continue
            iface = (it.get('interfacename') or it.get('sztype') or '').strip()
            if not iface:
                continue
            prefix = '%s0/%s/' % (iface, slot_idx)
            start = 1 if (model or '').startswith('S') else 0
            segs.append((prefix, start, cnt))
    return segs or None


def parse(path):
    raw = open(path, 'rb').read()
    txt = raw.decode('gbk', 'ignore')

    i = txt.find('<?xml version=')
    if i < 0:
        raise SystemExit('没找到内嵌拓扑：这不是 .paper，或已被改坏')
    j = txt.find('</topo>', i)
    if j < 0:
        raise SystemExit('内嵌拓扑不完整：缺少 </topo>')
    topo_xml = txt[i:j + 7]

    # 题目正文 = 容器头之后、XML 之前。容器头是 0 填充的文件名表（instruction.txt / *.topo /
    # 每台设备的 vrpcfg.cfg），按 \x00 切块后只保留含中文的块，噪声自然掉光。
    body = txt[:i]
    body = '\n'.join(p for p in re.split(r'\x00+', body)
                     if len(p.strip()) > 4 and re.search(r'[\u4e00-\u9fff]', p))
    body = html.unescape(body).replace('\r\n', '\n').replace('\r', '\n')
    body = re.sub(r'[ \t\u3000]+\n', '\n', body)
    body = re.sub(r'\n{3,}', '\n\n', body)
    # 容器头里带中文的文件名（如「直连+三层+隧道转发.topo」）也要剔掉
    body = '\n'.join(l for l in body.split('\n')
                     if not re.fullmatch(r'\s*\S+\.(topo|paper|cfg|txt|zip)\s*', l)).strip()

    root = ET.fromstring(topo_xml.replace('encoding="UNICODE"', 'encoding="utf-8"', 1))
    by_id = {}
    devices = []
    for dv in root.iter('dev'):
        model = dv.get('model')
        derived = None if model in PORT_MAP else derive_segs(dv, model)
        d = {
            'name': dv.get('name'),
            'model': model,
            'com_port': int(dv.get('com_port') or 0),
            'mac': dv.get('system_mac'),
            'id': dv.get('id'),
            'ports': sum(int(s.get('count') or 0) for s in dv.iter('interface')),
            'mapped': model in PORT_MAP,
            'derived': bool(derived and model not in PORT_MAP),
        }
        d['_derived'] = derived
        by_id[d['id']] = d
        devices.append(d)

    links = []
    for ln in root.iter('line'):
        s, t = by_id.get(ln.get('srcDeviceID')), by_id.get(ln.get('destDeviceID'))
        if not s or not t:
            continue
        for ip in ln.iter('interfacePair'):
            si, ti = int(ip.get('srcIndex')), int(ip.get('tarIndex'))
            a_name, a_mark = port_name(s['model'], si, s.get('_derived'))
            b_name, b_mark = port_name(t['model'], ti, t.get('_derived'))
            links.append({
                'a': s['name'], 'a_port': a_name + a_mark, 'a_idx': si,
                'b': t['name'], 'b_port': b_name + b_mark, 'b_idx': ti,
                'cable': ip.get('lineName'),
            })

    tips = [(tp.get('name') or '').strip() for tp in root.iter('txttip')]
    for d in devices:
        d.pop('_derived', None)

    return {'paper': path, 'body': body, 'devices': devices, 'links': links,
            'tips': [x for x in tips if x], 'topo_xml': topo_xml}


def report(r):
    print('=' * 66)
    print('实验文件:', r['paper'])
    print('=' * 66)
    print('\n【题目正文】\n')
    print(r['body'])
    print('\n【设备清单】')
    print('%-8s %-10s %-8s %-18s %s' % ('名称', '型号', 'console', 'MAC', '端口'))
    for d in sorted(r['devices'], key=lambda x: x['com_port'] or 999):
        tag = '' if d['mapped'] else ('~推测' if d['derived'] else '?未收录')
        print('%-8s %-10s %-8s %-18s %-4s%s' % (
            d['name'], d['model'], d['com_port'] or '-', d['mac'], d['ports'], tag))
    print('\n【连线】')
    for l in r['links']:
        print('  %-8s[%-18s idx%-3d] === %-8s[%-18s idx%-3d] %s' % (
            l['a'], l['a_port'], l['a_idx'], l['b'], l['b_port'], l['b_idx'], l['cable']))
    if r['tips']:
        print('\n【画布标注】', ' / '.join(r['tips']))

    ports = [d['com_port'] for d in r['devices'] if d['com_port']]
    if len(ports) != len(set(ports)):
        print('\n!! console 端口重复:', ports)
    marks = {l['a_port'][-1] for l in r['links']} | {l['b_port'][-1] for l in r['links']}
    if marks & {'?', '~', '!'}:
        print('!! 有端口名未确认（带 ~ / ? / !），落配置前用 display interface brief 复核')
    if any(d['com_port'] for d in r['devices']):
        print('\n【下一步】')
        print('  1. eNSP 直接打开原 .paper（不要重建拓扑、不要另存 .topo）')
        print('  2. Ctrl+A 全选 → 工具栏绿色启动，等设备变绿')
        print('  3. netstat -ano | findstr "LISTENING" 确认 %d 个端口在听' % len(ports))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('paper')
    ap.add_argument('--topo')
    ap.add_argument('--json')
    ap.add_argument('--port', type=int, help='只显示某台设备的完整信息')
    a = ap.parse_args()
    r = parse(a.paper)

    if a.port:
        hit = [d for d in r['devices'] if d['com_port'] == a.port]
        print(json.dumps(hit, ensure_ascii=False, indent=2) if hit else '没有 %d 这台设备' % a.port)
        print('\n它的连线:')
        for l in r['links']:
            if l['a'] in {d['name'] for d in hit} or l['b'] in {d['name'] for d in hit}:
                print('  %s[%s] === %s[%s] %s' % (l['a'], l['a_port'], l['b'], l['b_port'], l['cable']))
    else:
        report(r)

    if a.topo:
        open(a.topo, 'w', encoding='utf-8').write(r['topo_xml'])
        print('\n[已保存拓扑]', a.topo)
    if a.json:
        out = {k: v for k, v in r.items() if k != 'topo_xml'}
        open(a.json, 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, indent=2))
        print('[已保存JSON]', a.json)
