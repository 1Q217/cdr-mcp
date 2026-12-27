# cdr-mcp-victor2026

CDR MCP server：AI 按毫米坐标画线、贝塞尔曲线、矩形、椭圆、多边形、文字，编组后导出。
纯 Python 标准库，零依赖，stdio 传输。

## 魔搭 MCP 广场托管部署配置（服务配置填这个）

```json
{
  "mcpServers": {
    "cdr-mcp": {
      "command": "uvx",
      "args": ["cdr-mcp-victor2026"]
    }
  }
}
```

安装方式选 **uvx**（不要选 npx，npx 是 Node 的）。
注意：魔搭 STDIO 托管只能从 PyPI 拉已发布包，不支持 `git+https://`，所以必须先把本包发布到 PyPI，包名与 `[project.scripts]` 命令名一致（都是 `cdr-mcp-victor2026`），`uvx cdr-mcp-victor2026` 才能启动。

## 工具

new_canvas / draw_line / draw_bezier / draw_rect / draw_ellipse / draw_polygon / draw_text / set_style / group_objects / list_objects / export

坐标全部毫米，原点左上角。

## 导出与拿图（重要）

- `export` 结果内联返回 `svg_text`：托管在魔搭服务器上时，文件在服务器上、下载不回来，把 `svg_text` 保存为 `.svg` 文件即可导入 CorelDRAW X4 继续编辑。
- CDR（version 14）/PNG 转换需要外部程序 tracedraw-cli，魔搭托管环境没有它，所以托管模式只出 SVG；本地装有 tracedraw-cli 并设环境变量 `CDR_MCP_TRACEDRAW` 指向它时，`export` 还会返回 `cdr_base64`/`png_base64`。
- 环境变量：`CDR_MCP_TRACEDRAW`（可选，本地用；魔搭托管不用填）。

## 本地运行（非托管）

```bash
uvx --from git+https://github.com/你的用户名/cdr-mcp cdr-mcp-victor2026
# 或克隆后
python cdr_mcp_server.py
```

上面 git+https 写法只适用于本地 MCP 客户端，魔搭托管填了会部署失败。
