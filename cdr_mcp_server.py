#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cdr-mcp: 免费本地 CDR MCP server（纯 Python 标准库，零付费依赖）

协议: MCP over stdio (JSON-RPC 2.0, 一行一条消息)
原理: 工具调用 -> 内部维护画布对象 -> 生成 SVG -> tracedraw-cli 转 CDR version 14 (X4 可打开)
坐标: 全部用毫米 (mm)，原点左上角，x 向右，y 向下。
环境变量:
  CDR_MCP_TRACEDRAW  tracedraw-cli 可执行文件路径（导出 CDR/PNG 需要；不设则尝试 PATH 里的 tracedraw-cli）
"""
import base64
import json
import os
import subprocess
import sys
import xml.sax.saxutils as sax

PX_PER_MM = 96.0 / 25.4  # SVG 用户单位按 96dpi，与 tracedraw 的 mm 换算一致


def mm(v):
    return float(v) * PX_PER_MM


class Canvas:
    def __init__(self):
        self.width_mm = 210.0
        self.height_mm = 297.0
        self.objects = []  # dict: id, name, type, group, params, style
        self._next_id = 1

    def new(self, width_mm, height_mm):
        self.width_mm = float(width_mm)
        self.height_mm = float(height_mm)
        self.objects = []
        self._next_id = 1
        return {"canvas_mm": [self.width_mm, self.height_mm], "objects": 0}

    def add(self, otype, params, style, name=None, group=None):
        obj = {
            "id": self._next_id,
            "name": name or f"{otype}-{self._next_id}",
            "type": otype,
            "group": group,
            "params": params,
            "style": style,
        }
        self._next_id += 1
        self.objects.append(obj)
        return {"id": obj["id"], "name": obj["name"], "type": otype, "group": group}

    def find(self, oid):
        for o in self.objects:
            if o["id"] == oid:
                return o
        raise ValueError(f"object id {oid} not found")

    # ---------- SVG rendering ----------
    def _style_attrs(self, style):
        fill = style.get("fill", "none")
        stroke = style.get("stroke", "none")
        sw = mm(style.get("stroke_width_mm", 0.5))
        return (f'fill="{fill}" stroke="{stroke}" stroke-width="{sw:.2f}" '
                f'stroke-linejoin="round" stroke-linecap="round"')

    def _element_svg(self, o):
        p, s = o["params"], self._style_attrs(o["style"])
        t = o["type"]
        if t == "line":
            return (f'<line x1="{mm(p["x1"]):.2f}" y1="{mm(p["y1"]):.2f}" '
                    f'x2="{mm(p["x2"]):.2f}" y2="{mm(p["y2"]):.2f}" {s}/>')
        if t == "bezier":
            d = f'M {mm(p["start"][0]):.2f} {mm(p["start"][1]):.2f}'
            for seg in p["segments"]:
                c1, c2, end = seg
                d += (f' C {mm(c1[0]):.2f} {mm(c1[1]):.2f}, {mm(c2[0]):.2f} {mm(c2[1]):.2f}, '
                      f'{mm(end[0]):.2f} {mm(end[1]):.2f}')
            if p.get("closed"):
                d += " Z"
            return f'<path d="{d}" {s}/>'
        if t == "rect":
            rx = mm(p.get("corner_radius_mm", 0))
            return (f'<rect x="{mm(p["x"]):.2f}" y="{mm(p["y"]):.2f}" '
                    f'width="{mm(p["width"]):.2f}" height="{mm(p["height"]):.2f}" rx="{rx:.2f}" {s}/>')
        if t == "ellipse":
            return (f'<ellipse cx="{mm(p["cx"]):.2f}" cy="{mm(p["cy"]):.2f}" '
                    f'rx="{mm(p["rx"]):.2f}" ry="{mm(p["ry"]):.2f}" {s}/>')
        if t == "polygon":
            pts = " ".join(f'{mm(x):.2f},{mm(y):.2f}' for x, y in p["points"])
            return f'<polygon points="{pts}" {s}/>'
        if t == "text":
            size = mm(p.get("font_size_mm", 5))
            family = sax.escape(p.get("font_family", "SimSun"), {'"': "&quot;"})
            anchor = p.get("anchor", "middle")
            fill = o["style"].get("fill", "#000000")
            if fill == "none":
                fill = "#000000"
            return (f'<text x="{mm(p["x"]):.2f}" y="{mm(p["y"]):.2f}" font-family="{family}" '
                    f'font-size="{size:.2f}" fill="{fill}" text-anchor="{anchor}">'
                    f'{sax.escape(p["text"])}</text>')
        raise ValueError(f"unknown object type {t}")

    def to_svg(self):
        # 每个顶层 <g> 在 CDR 里是一个可单独移动的对象/组；不写 viewBox
        groups = {}
        order = []
        for o in self.objects:
            g = o["group"] or o["name"]
            if g not in groups:
                groups[g] = []
                order.append(g)
            groups[g].append(o)
        lines = [f'<svg xmlns="http://www.w3.org/2000/svg" '
                 f'width="{self.width_mm}mm" height="{self.height_mm}mm">']
        for g in order:
            lines.append(f'<g id="{sax.escape(str(g), {chr(34): "&quot;"})}">')
            for o in groups[g]:
                lines.append(self._element_svg(o))
            lines.append("</g>")
        lines.append("</svg>")
        return "\n".join(lines)


CANVAS = Canvas()


def _style(args, default_fill="none", default_stroke="#000000"):
    return {
        "fill": args.get("fill", default_fill),
        "stroke": args.get("stroke", default_stroke),
        "stroke_width_mm": args.get("stroke_width_mm", 0.5),
    }


def tracedraw_path():
    return os.environ.get("CDR_MCP_TRACEDRAW", "tracedraw-cli")


def export(args):
    out_dir = os.path.abspath(args.get("output_dir", "."))
    base = args.get("basename", "cdr-mcp-output")
    os.makedirs(out_dir, exist_ok=True)
    svg_path = os.path.join(out_dir, base + ".svg")
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(CANVAS.to_svg())
    result = {"svg": svg_path, "canvas_mm": [CANVAS.width_mm, CANVAS.height_mm],
              "objects": len(CANVAS.objects),
              "svg_text": CANVAS.to_svg(),
              "note": "托管部署时文件在服务器上拿不回来，请保存 svg_text 为 .svg 文件再导入 X4；cdr_base64 仅在服务器装有 tracedraw-cli 时出现"}
    env = dict(os.environ, TRACEDRAW_CDR_VERSION="14")
    for ext in ("cdr", "png"):
        out_path = os.path.join(out_dir, f"{base}.{ext}")
        try:
            r = subprocess.run([tracedraw_path(), "convert", svg_path, out_path],
                               capture_output=True, text=True, env=env, timeout=120)
            if r.returncode == 0 and os.path.exists(out_path):
                result[ext] = out_path
                if os.path.getsize(out_path) <= 2_000_000:
                    with open(out_path, "rb") as fh:
                        result[ext + "_base64"] = base64.b64encode(fh.read()).decode()
            else:
                result[ext + "_error"] = (r.stderr or r.stdout or "convert failed").strip()[:500]
        except FileNotFoundError:
            result[ext + "_error"] = ("tracedraw-cli not found; set CDR_MCP_TRACEDRAW to its path "
                                      "(SVG was still exported)")
    if "cdr" in result:
        try:
            r = subprocess.run([tracedraw_path(), "info", result["cdr"]],
                               capture_output=True, text=True, timeout=60)
            result["cdr_info"] = (r.stdout or r.stderr).strip()
        except Exception as e:  # noqa: BLE001
            result["cdr_info_error"] = str(e)
    return result


STYLE_PROPS = {
    "fill": {"type": "string", "description": "填充色 #RRGGBB 或 none"},
    "stroke": {"type": "string", "description": "描边色 #RRGGBB 或 none"},
    "stroke_width_mm": {"type": "number", "description": "描边宽 mm"},
    "name": {"type": "string"},
    "group": {"type": "string", "description": "组名；同组对象在 CDR 里是一个可单独移动的组"},
}
NUM = {"type": "number"}
POINT = {"type": "array", "items": NUM, "minItems": 2, "maxItems": 2,
         "description": "[x_mm, y_mm]"}


def schema(props, required):
    return {"type": "object", "properties": props, "required": required}


TOOLS = [
    {"name": "new_canvas", "description": "新建画布（清空现有对象），尺寸 mm",
     "inputSchema": schema({"width_mm": NUM, "height_mm": NUM}, ["width_mm", "height_mm"])},
    {"name": "draw_line", "description": "画直线，坐标 mm",
     "inputSchema": schema({"x1": NUM, "y1": NUM, "x2": NUM, "y2": NUM, **STYLE_PROPS},
                           ["x1", "y1", "x2", "y2"])},
    {"name": "draw_bezier",
     "description": "画贝塞尔曲线：start 起点 + segments，每段 [[c1x,c1y],[c2x,c2y],[x,y]]（mm），closed 是否闭合",
     "inputSchema": schema({"start": POINT,
                            "segments": {"type": "array", "items": {"type": "array", "items": POINT}},
                            "closed": {"type": "boolean"}, **STYLE_PROPS},
                           ["start", "segments"])},
    {"name": "draw_rect", "description": "画矩形，x/y 左上角 mm，可带圆角",
     "inputSchema": schema({"x": NUM, "y": NUM, "width": NUM, "height": NUM,
                            "corner_radius_mm": NUM, **STYLE_PROPS},
                           ["x", "y", "width", "height"])},
    {"name": "draw_ellipse", "description": "画椭圆/圆，cx/cy 圆心、rx/ry 半径 mm",
     "inputSchema": schema({"cx": NUM, "cy": NUM, "rx": NUM, "ry": NUM, **STYLE_PROPS},
                           ["cx", "cy", "rx", "ry"])},
    {"name": "draw_polygon", "description": "画多边形，points 为 [[x,y],...] mm",
     "inputSchema": schema({"points": {"type": "array", "items": POINT}, **STYLE_PROPS},
                           ["points"])},
    {"name": "draw_text", "description": "写文字，x/y mm，font_size_mm 字号，anchor: start/middle/end",
     "inputSchema": schema({"x": NUM, "y": NUM, "text": {"type": "string"},
                            "font_size_mm": NUM, "font_family": {"type": "string"},
                            "anchor": {"type": "string"}, **STYLE_PROPS},
                           ["x", "y", "text"])},
    {"name": "set_style", "description": "改已有对象的填充/描边/描边宽",
     "inputSchema": schema({"object_id": {"type": "integer"},
                            "fill": STYLE_PROPS["fill"], "stroke": STYLE_PROPS["stroke"],
                            "stroke_width_mm": NUM}, ["object_id"])},
    {"name": "group_objects", "description": "把若干对象编成一组（CDR 里可单独移动）",
     "inputSchema": schema({"object_ids": {"type": "array", "items": {"type": "integer"}},
                            "group_name": {"type": "string"}}, ["object_ids", "group_name"])},
    {"name": "list_objects", "description": "查看画布和全部对象列表",
     "inputSchema": schema({}, [])},
    {"name": "export", "description": "导出 SVG（结果内联 svg_text，托管部署靠它拿图）+ CDR(X4, version 14) + PNG（装有 tracedraw-cli 时，结果含 base64）",
     "inputSchema": schema({"output_dir": {"type": "string"},
                            "basename": {"type": "string"}}, ["output_dir"])},
]


def call_tool(name, args):
    args = args or {}
    if name == "new_canvas":
        return CANVAS.new(args["width_mm"], args["height_mm"])
    if name == "draw_line":
        return CANVAS.add("line", {k: args[k] for k in ("x1", "y1", "x2", "y2")},
                          _style(args), args.get("name"), args.get("group"))
    if name == "draw_bezier":
        return CANVAS.add("bezier",
                          {"start": args["start"], "segments": args["segments"],
                           "closed": bool(args.get("closed", False))},
                          _style(args), args.get("name"), args.get("group"))
    if name == "draw_rect":
        return CANVAS.add("rect",
                          {k: args[k] for k in ("x", "y", "width", "height") if k in args} |
                          {"corner_radius_mm": args.get("corner_radius_mm", 0)},
                          _style(args), args.get("name"), args.get("group"))
    if name == "draw_ellipse":
        return CANVAS.add("ellipse", {k: args[k] for k in ("cx", "cy", "rx", "ry")},
                          _style(args), args.get("name"), args.get("group"))
    if name == "draw_polygon":
        return CANVAS.add("polygon", {"points": args["points"]},
                          _style(args), args.get("name"), args.get("group"))
    if name == "draw_text":
        return CANVAS.add("text",
                          {"x": args["x"], "y": args["y"], "text": args["text"],
                           "font_size_mm": args.get("font_size_mm", 5),
                           "font_family": args.get("font_family", "SimSun"),
                           "anchor": args.get("anchor", "middle")},
                          _style(args, default_fill="#000000", default_stroke="none"),
                          args.get("name"), args.get("group"))
    if name == "set_style":
        o = CANVAS.find(args["object_id"])
        for k in ("fill", "stroke", "stroke_width_mm"):
            if k in args:
                o["style"][k] = args[k]
        return {"id": o["id"], "style": o["style"]}
    if name == "group_objects":
        for oid in args["object_ids"]:
            CANVAS.find(oid)["group"] = args["group_name"]
        return {"group": args["group_name"], "object_ids": args["object_ids"]}
    if name == "list_objects":
        return {"canvas_mm": [CANVAS.width_mm, CANVAS.height_mm],
                "objects": [{"id": o["id"], "name": o["name"], "type": o["type"],
                             "group": o["group"], "style": o["style"]}
                            for o in CANVAS.objects]}
    if name == "export":
        return export(args)
    raise ValueError(f"unknown tool {name}")


def handle(msg):
    method = msg.get("method")
    mid = msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": msg.get("params", {}).get("protocolVersion", "2024-11-05"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "cdr-mcp", "version": "1.0.0"}}}
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params", {})
        try:
            out = call_tool(params.get("name"), params.get("arguments"))
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}],
                "isError": False}}
        except Exception as e:  # noqa: BLE001
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": f"error: {e}"}], "isError": True}}
    if mid is not None:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": f"method not found: {method}"}}
    return None


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
