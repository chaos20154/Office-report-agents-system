---
name: md-to-pdf
description: 把写好的 Markdown 汇报导出为一个排版良好的 HTML 文件（浏览器打开后可直接打印/另存为 PDF）。当汇报正文已经写完、需要交付正式文件时使用。
---

# md-to-pdf：把汇报导出成可打印文件

## 何时使用
你刚写完一份 Markdown 汇报，manager 说"定稿了"，需要交付文件时。

## 怎么用
运行：
```
python "C:\Users\20154\.openclaw\agents\writer\workspace\skills\md-to-pdf\md_export.py" <汇报.md路径>
```
脚本会在同目录生成一个同名 `.html` 文件。

## 交付规则
- 生成后告诉用户 html 文件的完整路径，并说明"用浏览器打开后 Ctrl+P 即可另存为 PDF"
- 不要自己试图生成真正的 .pdf（本机不一定有工具链），html 就是交付格式
- 如果脚本报错，原样返回报错，不要伪造导出成功
