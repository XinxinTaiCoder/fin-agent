# 部署指南：阿里云新加坡轻量应用服务器

目标：把 fin-agent（FastAPI 后端 + Next.js 前端）部署到一台阿里云新加坡轻量应用服务器上，通过 Docker Compose 运行，Nginx 做 TLS 终止和反向代理。

## 0. 前置条件

- 一台阿里云**新加坡地域**轻量应用服务器（2核2G起步足够），操作系统选 Ubuntu 22.04/24.04
- 一个域名，并已经把 A 记录指向服务器公网 IP（Let's Encrypt 签发证书需要域名能被公网解析到这台服务器）
- 本地能 SSH 登录到服务器（阿里云控制台拿到公网 IP，用控制台自带的密钥或你自己上传的 SSH 公钥）
- 服务器安全组放开 80、443 端口（22 端口默认应该已经开）

## 1. 服务器初始化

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

## 2. 拉取代码、配置环境变量

```bash
git clone https://github.com/XinxinTaiCoder/fin-agent.git
cd fin-agent
cp .env.example .env
nano .env   # 填入 GEMINI_API_KEY；并把 TRUSTED_PROXY_HOPS 改成 1（见下方说明）
```

**为什么 `TRUSTED_PROXY_HOPS=1`**：本项目的限流逻辑（`src/api/security.py`）默认不信任 `X-Forwarded-For` 头（因为客户端自己就能伪造），只有在你明确告诉它"有几层你自己掌控的代理"时才会读取。这次部署里 Nginx 就是那一层受信任的代理，Nginx 配置（见下）会用自己看到的真实客户端 IP 覆盖掉这个头，所以设成 `1` 是安全的；如果留 `0`，所有访客会共享同一个限流额度（现在的默认是"宁可错杀不可放过"）。

## 3. 把域名填进 Nginx 配置

```bash
sed -i 's/YOUR_DOMAIN/你的真实域名/' deploy/nginx-bootstrap.conf deploy/nginx.conf
```

## 4. 第一次启动（HTTP，还没有证书）

```bash
# 先用「无证书」版配置，让站点能跑起来、也能应付接下来的证书签发挑战
cp deploy/nginx-bootstrap.conf deploy/nginx.conf.active
sed -i 's#./deploy/nginx.conf#./deploy/nginx.conf.active#' docker-compose.yml

docker compose up -d --build
```

这一步会：构建后端镜像（过程中自动用已经提交到仓库的 `data/interim/` 数据跑一次本地向量化，不调用任何 LLM，不需要 API key）、构建前端镜像、启动 Nginx。跑完后用浏览器访问 `http://你的域名` 应该能看到页面。

## 5. 签发 HTTPS 证书

```bash
docker run --rm \
  -v fin-agent_certbot_www:/var/www/certbot \
  -v fin-agent_certbot_certs:/etc/letsencrypt \
  certbot/certbot certonly --webroot -w /var/www/certbot \
  -d 你的真实域名 --email 你的邮箱 --agree-tos --no-eff-email
```

（卷名前缀 `fin-agent_` 来自 docker-compose 项目名，如果你的目录名不是 `fin-agent`，用 `docker volume ls` 确认实际卷名。）

## 6. 切换到 HTTPS 配置

```bash
sed -i 's#./deploy/nginx.conf.active#./deploy/nginx.conf#' docker-compose.yml
rm deploy/nginx.conf.active
docker compose up -d --force-recreate nginx
```

现在 `https://你的域名` 应该能正常访问，HTTP 会自动跳转到 HTTPS。

## 7. 证书自动续期

Let's Encrypt 证书 90 天过期，加一个定时任务：

```bash
( crontab -l 2>/dev/null; echo "0 3 * * 1 cd $(pwd) && docker run --rm -v fin-agent_certbot_www:/var/www/certbot -v fin-agent_certbot_certs:/etc/letsencrypt certbot/certbot renew --webroot -w /var/www/certbot && docker compose exec nginx nginx -s reload" ) | crontab -
```

## 8. 更新部署（以后迭代代码）

```bash
cd fin-agent
git pull
docker compose up -d --build
```

后端镜像会重新跑一次 `src.rag.ingest`，用 `git pull` 拉到的最新 `data/interim/` 数据重建本地向量库——这意味着**如果你在本地重新抽取了某家公司的财报（M1/M2/M3 的脚本），要记得把更新后的 `data/interim/*.json`/`*.txt` commit 并 push，再在服务器上 `git pull`**，否则服务器上跑的还是旧数据。

## 9. 常用排查命令

```bash
docker compose ps                  # 三个服务是否都在跑
docker compose logs -f backend     # 后端日志
docker compose logs -f frontend    # 前端日志
docker compose logs -f nginx       # Nginx 日志
curl http://127.0.0.1:8000/api/health   # 在服务器本机直接测后端（绕开 Nginx）
```

## 关于这个方案的取舍

- 没有用 Kubernetes/多节点这类重方案——单台 2核2G 轻量服务器足够这个访问量级的作品集项目，过度设计没有意义。
- Chroma 向量库**不是**在构建时从外部下载/调用任何付费 API 生成的，是本地 ONNX 小模型跑出来的，所以镜像构建本身不花钱、不占配额；真正花 Gemini 免费额度的只有用户问问题时的 `/api/chat` 调用。
- 这套 Nginx+Certbot 手动续期的做法比较"糙"但对个人项目完全够用；如果以后要接多个域名/更自动化的证书管理，可以换成 Caddy（自动签发+续期，配置更简单），但现在没必要为了"更优雅"去换，不影响正确性。
