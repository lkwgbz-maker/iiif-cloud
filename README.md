# iiif-cloud — 云纹 IIIF 图像服务

基于 Python 内置 HTTP 服务器的轻量级 IIIF Image API / Presentation API 本地服务，同时集成 DCRIIS Core MVP 文化数字资源互操作演示。

> 一句话简介：零依赖（除 Pillow）的 IIIF 图像服务，支持云纹图库浏览、IIIF 标准裁剪、以及 DCRIIS 文化元数据与语义标注导出。

---

## 🎯 项目背景与用途

本项目为“云纹”主题的中国传统装饰纹样图像提供 IIIF（International Image Interoperability Framework）图像服务能力：

- **图像服务**：将本地图库中的云纹图片自动发布为符合 IIIF Image API 3.0 的图像服务端点，支持任意区域裁剪、缩放、旋转、格式转换。
- **展陈浏览**：自动生成 IIIF Collection 与 Manifest，可直接在兼容的 IIIF 阅览器（如 Mirador、Universal Viewer）中打开。
- **文化数字资源互操作（DCRIIS Core MVP）**：以 10 条精选云纹资源为例，展示从核心文化元数据、IIIF 图像复用、W3C Web Annotation 语义标注到 JSON-LD 导出的最小互操作路径。

源图像目录默认读取自 `E:\China_Culture_DB\01_Patterns\Cloud`（可通过环境变量配置），**不会修改原始图像文件**。

---

## ✨ 功能特性

- **IIIF Image API 3.0（Level 1）**
  - 支持 `info.json` 图像信息描述
  - 支持像素区域与百分比区域裁剪（`region`）
  - 支持多种尺寸语法：`max`、`w,`、`,h`、`!w,h`、`w,h`
  - 支持 `default` / `gray` 质量输出
  - 输出格式：`jpg`、`png`
- **IIIF Presentation API 3.0**
  - 自动生成 `/iiif/3/collection.json` Collection
  - 按文件夹自动生成 `/iiif/3/manifests/{group}.json` Manifest
- **Web 展陈界面**
  - 首页按分组展示缩略图
  - 分组详情页展示该组下全部图片及尺寸信息
- **DCRIIS Core MVP**
  - 10 条精选云纹资源的元数据管理
  - 资源列表、单条资源、JSON-LD、语义标注（Annotation）API
  - 合规性声明（Conformance Statement）API
  - 可交互的演示页面，支持按时期筛选与关键词搜索
- **跨域支持**：默认响应头携带 `Access-Control-Allow-Origin: *`
- **Docker 支持**：提供 Dockerfile 与 docker-compose.yml，一键容器化运行

---

## 🛠️ 技术栈

| 层级 | 技术 |
|------|------|
| 语言 | Python 3.13 |
| 图像处理 | Pillow 12.0.0 |
| HTTP 服务器 | Python 内置 `http.server`（`ThreadingHTTPServer`） |
| 容器化 | Docker / Docker Compose |
| 数据格式 | JSON、JSON-LD、IIIF 3.0、W3C Web Annotation |

---

## 📁 项目结构

```text
iiif-cloud/
├── server.py                  # 主服务入口（IIIF + DCRIIS）
├── requirements.txt           # Python 依赖（仅 Pillow）
├── Dockerfile                 # Docker 构建文件
├── docker-compose.yml         # Docker Compose 配置
├── start.ps1                  # Windows PowerShell 启动脚本
├── fetch-tiny-iiif.ps1        # 克隆 tiny.iiif 工具脚本
├── test_server.py             # 单元测试
├── data/
│   └── dcriis_core_records.json   # DCRIIS 精选 10 条资源数据
└── README.md / DEPLOY.md      # 项目文档
```

---

## 🚀 快速开始

### 环境要求

- Python 3.10+
- Pillow（`pip install Pillow`）
- 本地图库目录（默认 `E:\China_Culture_DB\01_Patterns\Cloud`）

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 启动服务

**方式 A：直接运行**

```bash
# Linux / macOS
CLOUD_IIIF_SOURCE="/path/to/cloud/images" \
CLOUD_IIIF_HOST=127.0.0.1 \
CLOUD_IIIF_PORT=8182 \
python server.py
```

**方式 B：Windows PowerShell**

```powershell
.\start.ps1
```

### 3. 访问服务

打开浏览器访问：

```text
http://127.0.0.1:8182/
```

### 4. 常用端点速查

| 端点 | 说明 |
|------|------|
| `http://127.0.0.1:8182/` | 云纹图库首页 |
| `http://127.0.0.1:8182/iiif/3/collection.json` | IIIF Collection |
| `http://127.0.0.1:8182/iiif/3/manifests/ChunqiuZhanguo.json` | 分组 Manifest |
| `http://127.0.0.1:8182/dcriis` | DCRIIS Core MVP 演示页 |
| `http://127.0.0.1:8182/dcriis/api/resources` | 资源列表 API |
| `http://127.0.0.1:8182/dcriis/api/conformance` | 合规性声明 |

### 5. IIIF 图像裁剪示例

```text
http://127.0.0.1:8182/iiif/3/ChunqiuZhanguo/ChunqiuZhanguo_Cloud_001_detail.png/pct:10,10,40,40/300,/0/default.jpg
```

含义：对指定图片取左上角 10%、宽高各 40% 的区域，缩放到宽度 300 像素，输出 JPEG。

### 6. 运行测试

```bash
python test_server.py
```

---

## 📸 截图占位

> 以下为本项目主要界面预览占位，实际部署后可替换为真实截图。

| 页面 | 预览 |
|------|------|
| 云纹图库首页 | ![首页截图](docs/screenshots/home.png) |
| DCRIIS Core MVP 演示 | ![DCRIIS截图](docs/screenshots/dcriis.png) |
| IIIF Collection JSON | ![Collection截图](docs/screenshots/collection.png) |

（如项目中无 `docs/screenshots/` 目录，可创建后放置截图。）

---

## 📄 License

本项目采用 [MIT License](LICENSE) 开源。
