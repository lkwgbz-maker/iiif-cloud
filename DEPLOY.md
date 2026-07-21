# iiif-cloud 部署指南

本文档覆盖 iiif-cloud 在多平台上的部署方式，包括 Docker、自有服务器手动部署，以及环境变量与生产环境注意事项。

---

## 🔧 环境变量配置说明

所有配置均通过环境变量传入，不依赖配置文件。

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `CLOUD_IIIF_SOURCE` | `E:\China_Culture_DB\01_Patterns\Cloud` | 源图像目录绝对路径 |
| `CLOUD_IIIF_HOST` | `127.0.0.1` | 服务监听地址 |
| `CLOUD_IIIF_PORT` | `8182` | 服务监听端口 |
| `PUBLIC_BASE_URL` | 空 | 对外公开的 HTTP(S) 基址；HTTPS 反向代理部署时必须设置 |
| `DCRIIS_CORE_RECORDS` | `./data/dcriis_core_records.json` | DCRIIS 数据文件路径 |

### 设置示例

**Linux / macOS（Bash）**

```bash
export CLOUD_IIIF_SOURCE="/mnt/data/China_Culture_DB/01_Patterns/Cloud"
export CLOUD_IIIF_HOST="0.0.0.0"
export CLOUD_IIIF_PORT="8182"
python server.py
```

**Windows（PowerShell）**

```powershell
$env:CLOUD_IIIF_SOURCE = "E:\China_Culture_DB\01_Patterns\Cloud"
$env:CLOUD_IIIF_HOST = "127.0.0.1"
$env:CLOUD_IIIF_PORT = "8182"
python server.py
```

**Windows（CMD）**

```cmd
set CLOUD_IIIF_SOURCE=E:\China_Culture_DB\01_Patterns\Cloud
set CLOUD_IIIF_HOST=127.0.0.1
set CLOUD_IIIF_PORT=8182
python server.py
```

---

## 🐳 Docker 部署

项目已提供 `Dockerfile` 与 `docker-compose.yml`，推荐作为首选部署方式。

### 前提条件

- 安装 [Docker Desktop](https://www.docker.com/products/docker-desktop/)（Windows / macOS）或 Docker Engine（Linux）
- Docker Compose 已集成在 Docker Desktop 中；Linux 用户请确认 `docker compose` 命令可用

### 1. 使用 Docker Compose（推荐）

编辑 `docker-compose.yml`，将卷挂载路径修改为你的本地图库目录：

```yaml
services:
  cloud-iiif:
    build: .
    ports:
      - "8182:8182"
    environment:
      CLOUD_IIIF_SOURCE: /data/cloud
      CLOUD_IIIF_HOST: 0.0.0.0
      CLOUD_IIIF_PORT: "8182"
    volumes:
      # 将本地图库挂载到容器内 /data/cloud（只读）
      - "/your/local/path/to/cloud/images:/data/cloud:ro"
```

在 `docker-compose.yml` 所在目录执行：

```bash
docker compose up --build
```

服务启动后访问：

```text
http://localhost:8182/
```

后台运行：

```bash
docker compose up --build -d
```

查看日志：

```bash
docker compose logs -f
```

停止服务：

```bash
docker compose down
```

### 2. 手动构建并运行 Docker 镜像

```bash
# 构建镜像
docker build -t iiif-cloud:latest .

# 运行容器
docker run -d \
  -p 8182:8182 \
  -e CLOUD_IIIF_SOURCE=/data/cloud \
  -e CLOUD_IIIF_HOST=0.0.0.0 \
  -e CLOUD_IIIF_PORT=8182 \
  -v /your/local/path/to/cloud/images:/data/cloud:ro \
  --name iiif-cloud \
  iiif-cloud:latest
```

### 3. Docker 卷与路径说明

- 容器内默认读取 `/data/cloud`，需通过 `-v` 将宿主机图库目录挂载到该路径。
- 建议挂载为 **只读（`:ro`）**，确保容器不会意外修改原始图像。
- `CLOUD_IIIF_SOURCE` 环境变量必须与挂载的容器内路径一致。

---

## 🖥️ 自有服务器部署（手动步骤）

适用于 Linux 服务器、Windows Server、macOS 宿主机等场景。

### 1. 克隆代码

```bash
git clone <your-repo-url> iiif-cloud
cd iiif-cloud
```

### 2. 创建虚拟环境（推荐）

```bash
python -m venv .venv

# Linux / macOS
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

### 4. 配置环境变量并启动

**Linux / macOS 生产环境示例**

```bash
export CLOUD_IIIF_SOURCE="/var/lib/iiif-cloud/images"
export CLOUD_IIIF_HOST="0.0.0.0"
export CLOUD_IIIF_PORT="8182"

nohup python server.py > /var/log/iiif-cloud.log 2>&1 &
echo $! > /var/run/iiif-cloud.pid
```

**使用 systemd 管理（Linux）**

创建 `/etc/systemd/system/iiif-cloud.service`：

```ini
[Unit]
Description=iiif-cloud IIIF image service
After=network.target

[Service]
Type=simple
User=iiif
Group=iiif
WorkingDirectory=/opt/iiif-cloud
Environment="CLOUD_IIIF_SOURCE=/var/lib/iiif-cloud/images"
Environment="CLOUD_IIIF_HOST=0.0.0.0"
Environment="CLOUD_IIIF_PORT=8182"
Environment="PUBLIC_BASE_URL=https://iiif.example.org"
ExecStart=/opt/iiif-cloud/.venv/bin/python /opt/iiif-cloud/server.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

启用并启动：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now iiif-cloud
sudo systemctl status iiif-cloud
```

### 5. 使用 Nginx 反向代理（可选）

反向代理部署前设置 `PUBLIC_BASE_URL=https://iiif.example.org`（替换为真实域名）。服务只信任该显式配置来生成 IIIF、Manifest、JSON-LD 与 RDF 持久 URI；不会根据 `Host` 或 `X-Forwarded-Proto` 推断公网地址。

```nginx
server {
    listen 80;
    server_name iiif.example.com;

    location / {
        proxy_pass http://127.0.0.1:8182;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

---

## ☁️ Vercel / Netlify 部署

**本项目为 Python 服务端应用，非静态前端项目，因此不适合直接部署到 Vercel / Netlify 的静态托管服务。**

若确有需求，可考虑以下替代方案：

- **Vercel Serverless Functions**：将 `server.py` 的核心逻辑（尤其是 IIIF 图像裁剪）改写为 Vercel Function 形式。由于图像处理依赖 Pillow 且涉及本地文件系统读取，需要额外处理：
  - 将图库托管在 Vercel Blob / AWS S3 / 其他对象存储；
  - 使用 Vercel 的 Python Runtime，但需注意请求超时（默认 10s，Hobby 计划最大 60s）与内存限制；
  - 大图像裁剪可能超出 Serverless 限制，建议预生成常用尺寸。
- **Netlify Functions**：与 Vercel 类似，但 Netlify 对 Python 支持有限，推荐使用容器化或 VPS 方案。

**结论**：对于 IIIF 图像服务这类有状态、依赖本地/挂载存储、需要持续运行的服务，**推荐优先使用 Docker 部署或自有服务器部署**。

---

## 📦 GitHub Pages 部署

**本项目为 Python 服务端应用，无法直接部署到 GitHub Pages。**

GitHub Pages 仅支持静态网站托管。若希望将 IIIF Collection / Manifest 以静态 JSON 形式发布到 GitHub Pages，可：

1. 预生成所有 `collection.json` 和 `manifests/*.json`；
2. 将图像托管在其他 IIIF 服务或对象存储上；
3. 在 JSON 中引用外部图像服务地址；
4. 将静态 JSON 文件推送到 GitHub Pages 仓库。

但这需要额外脚本支持，已超出本项目的默认能力范围。

---

## 🌐 生产环境注意事项

### 1. 安全性

- **不要直接将服务暴露在公网**：默认使用 `127.0.0.1`，生产环境如需公网访问，务必前置 Nginx / Caddy / Traefik 等反向代理，并配置 HTTPS。
- **跨域头**：当前服务默认返回 `Access-Control-Allow-Origin: *`。若部署到生产环境，建议根据实际域名限制 CORS，避免被恶意调用。
- **文件路径校验**：服务已做基本的 URL 解码与路径解析，但建议通过反向代理限制可访问的路径范围。

### 2. 性能

- **图像缓存**：当前实现未内置缓存。高频访问场景下，建议在 Nginx 层或 CDN 层对 `*.jpg`、`*.png`、`info.json` 等静态响应进行缓存。
- **DCRIIS metadata caches**: NPM snapshot validation, RDF graphs, RDF serialization, and SHACL reports are cached in process and invalidated when their source state changes. They reset on restart and do not cache rendered images.
- **大图像处理**：Pillow 裁剪大分辨率 TIFF/PNG 时可能消耗较多内存与 CPU。若图库包含超大图像，建议：
  - 预生成金字塔瓦片（pyramid tiles）；
  - 或评估使用 [IIPImage](https://iipimage.sourceforge.io/)、[Cantaloupe](https://cantaloupe-project.github.io/) 等更专业的 IIIF 服务端。
- **并发**：基于 `ThreadingHTTPServer`，适合中小规模并发。高并发场景建议配合 Nginx 反向代理或使用 Gunicorn + Flask/FastAPI 等 WSGI/ASGI 方案重构。

### 3. 数据与备份

- **原始图像只读**：Docker 部署时建议始终使用 `:ro` 只读挂载；手动部署时确保运行用户对源目录仅有读取权限。
- **DCRIIS 数据文件**：`data/dcriis_core_records.json` 为项目核心数据，修改前请备份。

### 4. 日志与监控

- 当前服务仅将访问日志输出到标准输出。生产环境建议：
  - 将日志重定向到文件并通过 `logrotate` 轮转；
  - 或使用 systemd / Docker 日志驱动集中收集；
  - 配合 Prometheus / Grafana 等监控工具时，需额外暴露指标端点。

### 5. 端口与防火墙

- 默认端口 `8182`，请确保服务器防火墙（如 `ufw`、`firewalld`、云安全组）放行对应端口，或仅开放反向代理的 80/443。

---

## 📝 部署检查清单

- [ ] 源图像目录已准备就绪，且路径正确配置到 `CLOUD_IIIF_SOURCE`
- [ ] 环境变量已按需设置（`HOST`、`PORT`、`DCRIIS_CORE_RECORDS`）
- [ ] Docker 用户已确认卷挂载路径与权限（建议只读）
- [ ] 防火墙 / 安全组已开放必要端口
- [ ] 生产环境已配置反向代理与 HTTPS
- [ ] HTTPS 部署已设置与真实域名一致的 `PUBLIC_BASE_URL`
- [ ] 已考虑图像缓存策略（Nginx / CDN）
- [ ] 日志已配置收集与轮转
