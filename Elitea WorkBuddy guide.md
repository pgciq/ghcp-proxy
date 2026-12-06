# Elitea 接入 WorkBuddy 使用指南

> 本文档记录将 Elitea 平台的 AI Agent 接入 WorkBuddy 的完整流程，供团队同事参考。

---

## 前置条件

- 已有 Elitea 平台账号
- 已有 WorkBuddy 客户端（已安装并登录）

---

## 第一步：在 Elitea 中创建 Agent

### 1.1 获取 API Key

登录 Elitea 平台，进入 **Settings → API Keys** 页面，点击 **Create New Key**，生成一个 API Key。妥善保存，后续配置 MCP 时需要用到。

### 1.2 创建 Agent

在 Elitea 中创建一个 Agent（应用），记录以下信息：

| 参数 | 说明 | 示例 |
|------|------|------|
| **Project ID** | 创建 Agent 时自动生成的项目 ID | `5868` |
| **Application ID** | Agent 的应用 ID | `1` |
| **Participant ID** | Agent 的参与者 ID | `1` |
| **Author ID** | 你的用户 ID | `13954` |

> ⚠️ 以上 ID 值请自行记录，后续每一步都会用到。

### 1.3 确认 Agent 配置

在 Elitea 平台中确认 Agent 已完成以下配置：
- 系统提示词（System Prompt）已填写，定义 Agent 的角色和能力
- Agent 已发布/激活
- 记录 Agent 的名称（如 `elitea-code`）

---

## 第二步：在 WorkBuddy 中配置 Elitea MCP

### 2.1 添加 MCP 配置

在 WorkBuddy 中打开 **设置 → 连接器管理**，点击 **自定义连接器**，添加 Elitea MCP 服务器。

Elitea MCP 采用 **HTTP 远程连接** 方式，无需本地安装 npx。编辑 `~/.workbuddy/mcp.json`，添加以下配置：

```json
{
  "mcpServers": {
    "Elitea-mcp-server": {
      "type": "http",
      "url": "https://next.elitea.ai/app/{Project ID}/mcp",
      "headers": {
        "Authorization": "Bearer {你的API Key}"
      }
    }
  }
}
```

> ⚠️ 将 `{Project ID}` 替换为你的 Elitea 项目 ID（如 `5868`），将 `{你的API Key}` 替换为第一步中获取的 API Key。
>
> URL 格式为 `https://next.elitea.ai/app/{Project ID}/mcp`，其中 Project ID 拼入 URL 路径。

### 2.2 连接并信任

保存配置后，在连接器管理页面找到 `Elitea-mcp-server`，点击 **Trust** 启用。连接成功后，WorkBuddy 即可调用 Elitea 平台提供的 MCP 工具。

### 2.3 验证连接

在对话中输入"查一下现在的 Elitea MCP 有什么工具"，如果返回工具列表，说明连接成功。

---

## 第三步：创建 Elitea 专家

### 3.1 确认可用的 MCP 工具

Elitea MCP 连接成功后，WorkBuddy 可调用以下核心工具：

| 工具 | 用途 |
|------|------|
| `post_elitea_core_conversations` | 创建会话 |
| `post_elitea_core_messages` | 发送消息给 Agent |
| `get_elitea_core_conversations` | 列出会话 |
| `get_elitea_core_conversation` | 获取单个会话详情 |

### 3.2 创建专家

使用 WorkBuddy 的专家管理器（expert-manager skill），将 Elitea Agent 的工作流程封装为一个专家包。

**专家配置示例**（以代码编写 Agent 为例）：

| 配置项 | 值 |
|--------|-----|
| 专家名称 | `elitea-code` |
| 专家类型 | Agent 型（单角色） |
| 行业分类 | 02-Engineering（技术工程） |
| 核心能力 | 代码生成、Bug 修复、代码重构 |
| 固定参数 | Project ID、Application ID、Participant ID、Author ID |

**专家 Agent 的工作流程**：

1. **创建会话**：调用 `post_elitea_core_conversations`，传入 Project ID、Author ID、Participants
2. **复用会话**：已有会话 UUID 则直接复用
3. **发送请求**：调用 `post_elitea_core_messages`，将用户请求发送给 Elitea Agent
4. **整理回复**：将 Elitea 返回的内容整理后回复用户

### 3.3 注册专家

专家包创建完成后，运行校验和注册脚本，使其在 WorkBuddy 专家中心可见。

---

## 第四步：在对话中使用

### 4.1 选择专家

在 WorkBuddy 左侧边栏点击 **专家**，找到 `elitea-code` 专家，进入独立会话。

### 4.2 发起对话

直接输入你的需求，例如：

> 帮我写一个找最大公约数的算法，Java 实现

专家会自动执行工作流程，将请求转发给 Elitea 平台上的 Agent 处理，并将结果返回给你。

### 4.3 后续对话

首次对话会创建一个会话（Session），后续对话复用同一会话，保持上下文连续。会话 UUID 会在回复中标注，方便追踪。

---

## 架构示意图

```
用户
  │
  ▼
WorkBuddy 专家会话（elitea-code）
  │
  ├── 调用 Elitea MCP 工具
  │     │
  │     ▼
  │   Elitea 平台
  │     ├── 创建会话
  │     └── 发送消息 → Agent 处理 → 返回结果
  │
  ▼
用户收到整理后的回复
```

---

## 注意事项

1. **API Key 安全**：不要在文档、聊天或代码中明文分享 API Key
2. **会话复用**：同一专家会话内复用 UUID，避免重复创建会话
3. **本地文件**：Elitea Agent 无法读取本地文件，需要先读取文件内容再放入请求
4. **模型选择**：Elitea 平台上的模型（LLM）在网页端选择，Agent 的推理能力取决于所选模型
5. **超时设置**：发送消息时 `await_task_timeout` 建议设为 120 秒
6. **敏感信息**：发送请求前检查内容是否含有密钥或其他敏感信息

---

## 常见问题

**Q: MCP 连接失败怎么办？**
A: 检查 `mcp.json` 中的 URL（Project ID 是否拼入路径）和 Authorization 头（API Key 是否正确），确认连接器状态为已连接。

**Q: 专家创建后看不到怎么办？**
A: 确认已运行 `register_expert.py` 注册脚本，专家需要注册后才在专家中心可见。

**Q: 如何修改专家的固定参数（如 Project ID）？**
A: 直接编辑专家包中 `agents/*.md` 文件的工作流程部分，修改对应参数后重新校验注册。

---

*文档版本：v1.0 | 最后更新：2026-12-06*
