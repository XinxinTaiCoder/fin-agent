# 部署指南：Oracle Cloud 永久免费服务器

目标：把 fin-agent（FastAPI 后端 + Next.js 前端）部署到一台 Oracle Cloud "Always Free" 服务器上，通过 Docker Compose 运行，Nginx 做 TLS 终止和反向代理。域名用已有的 `g-alene.com` 下新开一个子域名（如 `finagent.g-alene.com`），不影响这个域名现有在用的其他记录。

> 历史记录：最初计划用阿里云新加坡轻量服务器（付费），后来确定这个项目纯粹是找工作用的作品集、预算为零，改为 Oracle Cloud 的永久免费层（Always Free，不是限时试用）。Docker/Nginx/证书这部分步骤跟云厂商无关，选哪家不影响。

## 0. 前置条件

- 一个 Oracle Cloud 账号（需要一张能通过验证的国际信用卡/借记卡——**只用于身份验证，Always Free 额度内不会扣款**）
- `g-alene.com` 的 DNS 管理权限（在你注册这个域名的服务商后台，不是 Oracle）
- 本地能 SSH 登录到服务器

## 1. 开通 Oracle Cloud 账号 + 创建免费实例

这一步**必须你自己在浏览器里完成**（涉及身份验证、拿到的是你的账号密钥，不方便转交）：

1. 打开 https://signup.oraclecloud.com 注册，选择"Home Region"（账号创建后基本不能改，选哪个会决定你能抢到免费实例的概率）。
2. **关于选区域**：新加坡的 Always Free 容量常年紧张（社区反馈经常显示"Out of host capacity"，可能要等好几天甚至抢不到）。鉴于咱们这个项目的 LLM 已经定为 Gemini（服务范围本来就是美国+新加坡，不覆盖中国大陆），服务器具体选哪个区域，只要延迟对"美国/新加坡访问"过得去就行，不一定非要死磕新加坡——如果新加坡抢不到，可选东京、首尔或其他容量宽松一点的区域，对这个作品集demo的访问体验影响很小。
3. 进入控制台后：**Compute → Instances → Create Instance**，Image 选 Ubuntu 22.04/24.04，Shape 选 **VM.Standard.A1.Flex**（ARM，Always Free 最大配置 4核24G内存，比 x86 的免费档好得多）。
4. 如果创建时报 "Out of host capacity"：这是常见情况，不是你操作错了。可以隔几分钟重试，或者换成前面提到的容量更宽松的区域。
5. 创建时上传你的 SSH 公钥（或下载 Oracle 生成的私钥），记下实例的**公网 IP**。
6. **安全组规则**：Oracle 默认的 Security List 可能只开放了 22 端口，需要去 **Networking → Virtual Cloud Networks → 你的VCN → Security Lists** 里手动放开 80、443（Ingress Rule，源 `0.0.0.0/0`，端口 80/443）。

## 2. 在 g-alene.com 下加一条子域名记录

去你注册 `g-alene.com` 的服务商后台（不是 Oracle 控制台），DNS 管理里新增一条记录：

```
类型: A
主机记录: finagent    （最终就是 finagent.g-alene.com，可以换别的名字）
记录值: 你的 Oracle 实例公网 IP
```

这条是**新增**，不会动到 `g-alene.com` 本身或其他子域名现有给 galene app 用的记录。

## 3. 服务器初始化

SSH 登录后：

```bash
# 安装 Docker + Docker Compose 插件
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
newgrp docker

# 验证
docker --version
docker compose version
```

## 4. 拉取代码、配置环境变量

```bash
git clone https://github.com/XinxinTaiCoder/fin-agent.git
cd fin-agent
cp .env.example .env
nano .env   # 填入 GEMINI_API_KEY；并把 TRUSTED_PROXY_HOPS 改成 1（见下方说明）
```

**为什么 `TRUSTED_PROXY_HOPS=1`**：本项目的限流逻辑（`src/api/security.py`）默认不信任 `X-Forwarded-For` 头（因为客户端自己就能伪造），只有在你明确告诉它"有几层你自己掌控的代理"时才会读取。这次部署里 Nginx 就是那一层受信任的代理，Nginx 配置（见下）会用自己看到的真实客户端 IP 覆盖掉这个头，所以设成 `1` 是安全的；如果留 `0`，所有访客会共享同一个限流额度（现在的默认是"宁可错杀不可放过"）。

## 5. 把域名填进 Nginx 配置

```bash
sed -i 's/YOUR_DOMAIN/finagent.g-alene.com/' deploy/nginx-bootstrap.conf deploy/nginx.conf
```

（如果第2步用的子域名不是 `finagent`，这里也换成对应的。）

## 6. 第一次启动（HTTP，还没有证书）

```bash
# 先用「无证书」版配置，让站点能跑起来、也能应付接下来的证书签发挑战
cp deploy/nginx-bootstrap.conf deploy/nginx.conf.active
sed -i 's#./deploy/nginx.conf#./deploy/nginx.conf.active#' docker-compose.yml

docker compose up -d --build
```

这一步会：构建后端镜像（过程中自动用已经提交到仓库的 `data/interim/` 数据跑一次本地向量化，不调用任何 LLM，不需要 API key）、构建前端镜像、启动 Nginx。跑完后用浏览器访问 `http://finagent.g-alene.com` 应该能看到页面。

> ARM 兼容性说明：Oracle 免费实例是 ARM 架构（A1.Flex）。`Dockerfile.backend`/`frontend/Dockerfile` 用的 `python:3.13-slim`、`node:20-slim` 官方镜像都发布了 arm64 版本，Docker 会自动按服务器架构拉取对应版本，理论上不需要改 Dockerfile；但这是本项目**第一次**真正在 ARM 服务器上跑，如果 `pip install -r requirements.txt` 这步报找不到某个包的 ARM 预编译 wheel（概率较低，依赖里已没有 chromadb/onnxruntime 这类带原生扩展的大包），把报错发给我，照情况加编译依赖或换包。

## 7. 签发 HTTPS 证书

```bash
docker run --rm \
  -v fin-agent_certbot_www:/var/www/certbot \
  -v fin-agent_certbot_certs:/etc/letsencrypt \
  certbot/certbot certonly --webroot -w /var/www/certbot \
  -d finagent.g-alene.com --email 你的邮箱 --agree-tos --no-eff-email
```

（卷名前缀 `fin-agent_` 来自 docker-compose 项目名，如果你的目录名不是 `fin-agent`，用 `docker volume ls` 确认实际卷名。）

## 8. 切换到 HTTPS 配置

```bash
sed -i 's#./deploy/nginx.conf.active#./deploy/nginx.conf#' docker-compose.yml
rm deploy/nginx.conf.active
docker compose up -d --force-recreate nginx
```

现在 `https://finagent.g-alene.com` 应该能正常访问，HTTP 会自动跳转到 HTTPS。

## 9. 证书自动续期

Let's Encrypt 证书 90 天过期，加一个定时任务：

```bash
( crontab -l 2>/dev/null; echo "0 3 * * 1 cd $(pwd) && docker run --rm -v fin-agent_certbot_www:/var/www/certbot -v fin-agent_certbot_certs:/etc/letsencrypt certbot/certbot renew --webroot -w /var/www/certbot && docker compose exec nginx nginx -s reload" ) | crontab -
```

## 10. 更新部署（以后迭代代码）

```bash
cd fin-agent
git pull
docker compose up -d --build
```

后端镜像直接使用仓库里提交好的 `data/interim/` 和 `data/index/`——这意味着**如果你在本地重新抽取了某家公司的财报（M1/M2/M3 的脚本），要先在本地运行 `python -m src.rag.ingest` 更新检索索引，再把 `data/interim/` 和 `data/index/` 一起 commit 并 push，然后在服务器上 `git pull`**，否则服务器上跑的还是旧数据。

## 11. 常用排查命令

```bash
docker compose ps                  # 三个服务是否都在跑
docker compose logs -f backend     # 后端日志
docker compose logs -f frontend    # 前端日志
docker compose logs -f nginx       # Nginx 日志
curl http://127.0.0.1:8000/api/health   # 在服务器本机直接测后端（绕开 Nginx）
```

## 关于这个方案的取舍

- 没有用 Kubernetes/多节点这类重方案——单台免费服务器足够这个访问量级的作品集项目，过度设计没有意义。
- 检索索引是在本地用 Gemini 免费向量接口生成后提交进仓库的，镜像构建时不调用任何 API，不花钱、不占配额；每次问答会额外为问题调用一次向量接口（免费层每分钟 100 次，远高于问答本身的限流）；真正花 Gemini 免费额度的只有用户问问题时的 `/api/chat` 调用。
- 这套 Nginx+Certbot 手动续期的做法比较"糙"但对个人项目完全够用；如果以后要接多个域名/更自动化的证书管理，可以换成 Caddy（自动签发+续期，配置更简单），但现在没必要为了"更优雅"去换，不影响正确性。
- 选 Oracle Cloud Always Free 而不是付费的阿里云/腾讯云香港轻量服务器：预算为零是硬约束，Always Free 是少数"真永久免费、配置还不差"的选项，代价是要绑一张能验证的国际卡，以及新加坡区域可能要为抢容量多花点时间。

## Google Cloud Run（当前线上部署）

线上地址：https://fin-agent-1072679643484.us-west1.run.app （项目 `fin-agent-517707`，区域 `us-west1`）

前后端打包在一个容器里（`Dockerfile.cloudrun`）：只有 Next.js 监听 Cloud Run 的 `$PORT` 对外；FastAPI 只监听容器内的 127.0.0.1:8000。`deploy/cloudrun-start.sh` 会等后端就绪后才启动前端——Cloud Run 只在启动探针通过前保证 CPU，若前端先就绪，后端会因拿不到 CPU 永远启动不完。

更新部署（改完代码后）：

```bash
gcloud builds submit --config deploy/cloudbuild.yaml --region=us-west1 .
gcloud run deploy fin-agent --region=us-west1 \
  --image=us-west1-docker.pkg.dev/fin-agent-517707/fin-agent/app:latest
```

服务配置（首次部署时设置，之后的 deploy 会保留）：1 vCPU / 1GiB、`--min-instances=0 --max-instances=1`（无人访问时缩到 0 不计费；只有 1 个实例，内存里的限流计数才准确）、`--cpu-boost`、`--timeout=300`（流式问答）。环境变量 `GEMINI_BASE_URL`、`GEMINI_MODEL`、`TRUSTED_PROXY_HOPS=1`；`GEMINI_API_KEY` 来自 Secret Manager 的 `gemini-api-key`。

- `TRUSTED_PROXY_HOPS=1` 是实测确定的：Google 前端把真实客户端 IP 追加到 X-Forwarded-For 末尾，Next.js 原样转发；用不同的伪造 X-Forwarded-For 连发请求，仍按真实 IP 触发"提问太频繁"。
- 冷启动（缩到 0 后的第一次访问）约 11 秒。
- 新项目首次用 Cloud Build 可能报 PERMISSION_DENIED：需给默认计算服务账号授予源码桶的 `storage.objectViewer`、项目级 `logging.logWriter` 和 `artifactregistry.writer`，并在 `cloudbuild.yaml` 里用 `logging: CLOUD_LOGGING_ONLY`。
