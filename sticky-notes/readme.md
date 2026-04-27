# 实时便签板系统

一个极简的团队实时便签板，支持多人同时添加/删除便签，实时同步。

## 技术栈

- **后端**: Python + FastAPI + WebSocket
- **数据库**: SQLite 内存模式 (`:memory:`)
- **前端**: 单 HTML 文件 + 原生 JS
- **运行方式**: `python main.py` 一键启动

## 项目结构

```
sticky-notes/
├── main.py              # 后端主程序
├── static/
│   └── index.html       # 前端页面
├── requirements.txt     # Python 依赖
└── README.md            # 本文档
```

## 安装与启动

### 1. 安装依赖

```bash
cd sticky-notes
pip install -r requirements.txt
```

### 2. 启动服务

```bash
python main.py
```

或者使用 uvicorn：

```bash
uvicorn main:app --host 0.0.0.0 --port 8001
```

### 3. 访问应用

打开浏览器访问: `http://localhost:8001`

## 用户列表

系统内置 3 个用户：

| 用户名 | 密码 |
|--------|------|
| admin001 | admin001 |
| admin002 | admin002 |
| admin003 | admin003 |

## 功能特性

### 1. 登录系统
- 用户打开页面时需要先登录
- 登录后显示当前用户名
- 支持退出登录

### 2. 便签板页面
- 网格布局显示便签
- 每个便签包含：内容、作者昵称、创建时间
- 便签可以拖动位置

### 3. 实时同步
- WebSocket 实时通信
- 任意用户添加/删除便签时，实时广播给所有用户
- 自动重连（指数退避策略）

### 4. 权限控制
- 自己只能删除自己的便签
- 视觉区分：
  - **绿色背景 + 绿色边框**: 我的便签
  - **黄色背景**: 他人便签
- 徽章标识："我的" / "他人"

### 5. 连接状态
- 实时显示 WebSocket 连接状态
- 已连接（绿色）
- 断开（红色）
- 连接中（橙色）

## API 接口

### 登录
- `POST /api/login` - 用户登录
  - 参数: `{username: string, password: string}`
  - 返回: `{success: true, username: string}`

### 登出
- `POST /api/logout` - 用户登出

### 获取当前用户
- `GET /api/me` - 获取当前登录用户

### 便签操作
- `GET /api/notes` - 获取所有便签列表
- `POST /api/notes` - 添加便签
  - 参数: `{content: string}`
- `DELETE /api/notes/{note_id}` - 删除便签（仅自己的便签）

### WebSocket
- 路径: `/ws`
- 消息格式:
  - 添加: `{type: "add", data: {id, content, author, created_at}}`
  - 删除: `{type: "delete", id: xxx}`

## 测试步骤

### 单用户测试
1. 启动服务
2. 打开浏览器访问 `http://localhost:8001`
3. 使用 admin001/admin001 登录
4. 添加便签、删除便签
5. 退出登录

### 多用户并发测试
1. 启动服务
2. 打开浏览器标签页 A，访问 `http://localhost:8001`，使用 admin001 登录
3. 打开浏览器标签页 B，访问 `http://localhost:8001`，使用 admin002 登录
4. 在标签页 A 添加便签 "用户A的便签"
   - ✅ 预期：标签页 B 应该实时显示该便签
5. 在标签页 B 添加便签 "用户B的便签"
   - ✅ 预期：标签页 A 应该实时显示该便签
6. 在标签页 A 尝试删除用户B的便签
   - ✅ 预期：被拒绝，显示"您只能删除自己创建的便签"
7. 在标签页 A 删除自己的便签
   - ✅ 预期：两个标签页都移除该便签

### 并发添加测试
1. 两个标签页分别登录不同用户
2. 在两个标签页快速连续添加多个便签
3. 检查两个标签页的便签列表是否一致
   - ✅ 预期：所有便签正确显示，无遗漏

## 注意事项

1. **数据存储**: 使用 SQLite 内存模式，重启服务后数据会丢失
2. **WebSocket**: 需要 `websockets` 库，已包含在 `uvicorn[standard]` 中
3. **Cookie**: 使用 HTTP-only Cookie 存储 session，相对安全
4. **无持久化**: 仅用于演示，不适合生产环境

## 故障排查

### WebSocket 连接失败
- 确保安装了 `uvicorn[standard]` 或单独安装了 `websockets`
- 检查防火墙是否阻止了 8001 端口
- 检查浏览器控制台是否有错误信息

### 登录失败
- 检查用户名和密码是否正确
- 检查服务端日志
- 确保 Cookie 被正确设置

### 实时同步不工作
- 检查 WebSocket 连接状态显示
- 查看浏览器控制台和服务端日志
- 确保两个标签页连接到同一个服务实例

## 许可证

MIT License
