# GitHub 上传与 Railway 部署 · 手把手操作单

> 电脑上的 Git 正在安装，装完我帮你推代码。你现在先做下面几件"只有你能做"的事。

---

## 第一部分：你来做（需要你的账号和手机验证）

### 1. 确认 GitHub 账号

打开 https://github.com 登录（没有就注册，要邮箱验证）。

### 2. 新建一个空仓库

1. 右上角 **+** → **New repository**
2. **Repository name** 填：`law-agent`
3. 选 **Public**（Railway 免费档读私有仓库有额外授权步骤，公开仓库最省事）
4. **不要**勾选 "Add a README file" / ".gitignore" / "license"（勾了会导致推送冲突）
5. 点 **Create repository**

创建完会看到一个页面，上面有 `https://github.com/你的用户名/law-agent.git` 这样的地址，**把这个地址复制下来告诉我**。

### 3. 申请 GitHub 推送令牌（代替密码）

GitHub 早就不能用密码推送了，必须用 token：

1. 右上角头像 → **Settings**
2. 左侧拉到最下面 → **Developer settings**
3. **Personal access tokens** → **Tokens (classic)**
4. 右上 **Generate new token** → **Generate new token (classic)**
5. Note 填 `railway-deploy`
6. Expiration 选 **30 days**（够用了，别选永久）
7. 勾选权限：**只勾 `repo` 这一整个大类**
8. 拉到底 → **Generate token**
9. **页面上会出现一串 `ghp_` 开头的字符串，只显示这一次，马上复制存好**

> ⚠️ 这串 token 也要告诉我，才有办法帮你推。推完你可以随时去这个页面 **Delete** 掉它。

---

## 第二部分：我来做（装好 Git 之后）

1. 在 `lawagent/` 里初始化仓库
2. 按 `.gitignore` 检查一遍，**确保 `.env` 和密钥不会进版本库**
3. 提交所有代码
4. 推送到你给的仓库地址

推完我会告诉你「成了」，然后你再去 Railway。

---

## 第三部分：Railway 部署（你在网页上点）

1. 打开 https://railway.app ，点 **Login** → **Login with GitHub** 授权
2. 点 **New Project**
3. 选 **Deploy from GitHub repo**
4. 如果看不到你的仓库，点 **Configure GitHub App**，给 `law-agent` 授权
5. 选中 `law-agent` → 它会自动开始构建
6. 点进那个服务卡片 → 顶部 **Variables** 标签
7. 点 **+ New Variable**，加三条（注意名字完全一致、全大写）：

   | Name | Value |
   |---|---|
   | `LLM_API_KEY` | 你的 `sk-` 开头那串 |
   | `LLM_BASE_URL` | `https://api.deepseek.com/v1` |
   | `LLM_MODEL` | `deepseek-chat` |

8. 切到 **Settings** 标签 → 找 **Networking** → 点 **Generate Domain**
9. 拿到 `xxxx.up.railway.app` 这样的链接，就是给评委的地址

---

## 第四部分：部署完自己验一遍

打开那个链接，依次确认：

- [ ] 页面能显示，顶部徽章是「已就绪 · 收录 999 条法条 · 模型已接入」
- [ ] 问「房东不退押金怎么办」→ 有结论、有【第X条】
- [ ] 点条文卡片能展开原文
- [ ] 问「公司拖欠工资」→ 它应该老实说民法典管不了
- [ ] 按 F12 → Network → `/api/ask` 的响应里**搜不到 sk-**

---

## 常见问题

**Q：Railway 构建失败怎么办？**
把 Build Logs 截图发我，多半是启动命令的问题，`Procfile` 已经写好了，一般不会。

**Q：打开链接要等十几秒？**
免费档没流量时会休眠，第一次访问是在唤醒。演示前你自己先点一次。

**Q：评委打不开怎么办？**
说明你学校那边到 Railway 网络不通，换阿里云函数计算。手册第三部分方案 B 有步骤，到时候我陪你配。

**Q：token 和 key 都发出去了，安全吗？**
不安全，所以：
- GitHub token 用完立刻删（Settings → Developer settings → 删掉那个 token）
- DeepSeek 的 sk- 部署完成后去 `platform.deepseek.com` 吊销重新生成一个，换到 Railway 的 Variables 里
