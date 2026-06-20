# PaperHand / 解放双手抄写

一个本地运行的纸张排版与手写风格导出工具：校准真实稿纸照片，将普通文本排入方格、横线或空白书写区，导出带背景预览 PDF 或仅含文字层的打印 PDF。

> 仅用于个人排版与书写辅助。项目不会模仿特定个人笔迹，也不应用于签名、考试、作业或任何明确要求亲笔书写的场景。

## 功能

- 本地 React + Vite + TypeScript 工作台，FastAPI 后端与本地文件/JSON 存储。
- 管理方格、横线、空白纸张模板；上传照片后可校准纸张四角与书写区域。
- 自动检测网格，支持手动指定行列数作为兜底。
- 导入 TXT、DOCX 或直接粘贴文本；支持段落、空格、对齐、首行/换行缩进、分页和页码。
- 使用本地字体渲染中文手写风格，提供 PaperHand、Handright、HANDWRITTEN.js、text-to-handwriting 等引擎选择。
- 导出预览 PDF、仅文字层打印 PDF 及打印校准文件；可调整偏移、缩放和旋转，匹配打印机误差。

## 快速开始（Windows）

### 前置条件

- Python 3.11+（推荐）
- Node.js 20+ 与 npm

### 一键启动

双击根目录的 `start.bat`，或在 PowerShell 执行：

```powershell
python scripts\start_dev.py
```

启动后访问 <http://127.0.0.1:5173>。停止服务：

```powershell
python scripts\stop_dev.py
```

### 手动启动

后端：

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

前端（新开一个终端）：

```powershell
cd client
npm install
npm run dev
```

默认 API 地址为 `http://127.0.0.1:8000`。需要变更端口、数据目录或跨域来源时，将根目录的 `.env.example` 复制为 `.env` 后修改。

## 使用流程

1. 上传自己的稿纸照片，选择纸张类型和尺寸。
2. 调整纸张四角与书写区域；网格未被完整识别时，手动填写行列数。
3. 粘贴或导入文本，设置版式和手写风格参数。
4. 先导出并打印校准文件，测量偏差后填入打印修正值。
5. 导出最终打印 PDF，并在打印对话框中选择“实际大小”或 100% 缩放。

## 测试与构建

```powershell
# 后端测试
cd server
.\.venv\Scripts\python.exe -m pytest -q

# 前端生产构建
cd client
npm run build
```

## 项目结构

```text
client/     React + Vite 前端
server/     FastAPI 服务、布局和导出逻辑
data/       本地字体与运行期模板数据（未提交用户模板）
scripts/    Windows 开发服务启动、停止和 API 冒烟测试脚本
outputs/    本地生成的预览/打印文件（不纳入版本控制）
```

## 隐私

PaperHand 默认只监听 `127.0.0.1`。纸张照片、文本、模板和导出文件均保留在本机；项目不包含云端上传或遥测功能。提交 issue 前请移除个人文本、纸张照片、导出文件与日志。

## 贡献

欢迎提交 issue 和 pull request。请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)，并在提交前运行与改动相关的测试。

## 许可证

项目源码以 [MIT License](LICENSE) 发布。`data/fonts/` 中的字体分别遵循其随附的 OFL 许可证；使用或再分发时请保留相应的许可证文件。
