#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""实测客户端：启动 cdr-mcp，tools/list，画倒三角链节，导出 CDR/SVG/PNG。"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "..", "cdr_mcp_server.py")
OUT = os.path.join(HERE, "..", "output")


def main():
    env = dict(os.environ)
    env.setdefault("CDR_MCP_TRACEDRAW",
                   os.path.expanduser("~/workspace/cdr-work/td/tracedraw-cli"))
    proc = subprocess.Popen([sys.executable, SERVER], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True, env=env)
    seq = [0]

    def rpc(method, params=None):
        seq[0] += 1
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": seq[0],
                                     "method": method, "params": params or {}}) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        print(f">>> {method}\n<<< {line.strip()[:600]}")
        return json.loads(line)

    def call(name, args):
        r = rpc("tools/call", {"name": name, "arguments": args})
        return json.loads(r["result"]["content"][0]["text"])

    rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                       "clientInfo": {"name": "test-client", "version": "1.0"}})
    proc.stdin.write(json.dumps({"jsonrpc": "2.0",
                                 "method": "notifications/initialized"}) + "\n")
    proc.stdin.flush()
    tools = rpc("tools/list")["result"]["tools"]
    print("TOOLS:", [t["name"] for t in tools])

    print(call("new_canvas", {"width_mm": 80, "height_mm": 70}))
    g = "倒三角链节"
    # 外框：倒三角，贝塞尔闭合（顶边60mm，底尖居中，深42mm）
    print(call("draw_bezier", {
        "start": [10, 8], "closed": True, "group": g, "name": "外框",
        "segments": [
            [[30, 6], [50, 6], [70, 8]],          # 顶边微弧
            [[62, 24], [48, 40], [40, 50]],       # 右边收到底尖
            [[32, 40], [18, 24], [10, 8]],        # 左边回起点
        ],
        "fill": "#d9dee2", "stroke": "#5a646c", "stroke_width_mm": 0.8}))
    # 内框倒三角
    print(call("draw_polygon", {
        "points": [[20, 15], [60, 15], [40, 42]], "group": g, "name": "内框",
        "fill": "#f2f4f5", "stroke": "#8a949c", "stroke_width_mm": 0.5}))
    # 小菱形 + 中心点
    print(call("draw_polygon", {
        "points": [[40, 24], [45, 30], [40, 36], [35, 30]], "group": g, "name": "菱形",
        "fill": "#2e7d5b", "stroke": "#1d5240", "stroke_width_mm": 0.4}))
    print(call("draw_ellipse", {"cx": 40, "cy": 30, "rx": 1.2, "ry": 1.2,
                                "group": g, "name": "中心点", "fill": "#ffffff",
                                "stroke": "none"}))
    print(call("draw_text", {"x": 40, "y": 62, "text": "倒三角链节 60×42mm",
                             "font_size_mm": 5, "group": "文字", "fill": "#333333"}))
    print(call("list_objects", {}))
    result = call("export", {"output_dir": OUT, "basename": "倒三角链节_MCP示例"})
    print("EXPORT:", json.dumps(result, ensure_ascii=False, indent=2))
    proc.stdin.close()
    proc.wait(timeout=10)
    print("server exit code:", proc.returncode)


if __name__ == "__main__":
    main()
