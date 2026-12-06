# EPAM 大模型平台接入 WorkBuddy：逐步操作指南

> **适用对象**：需要在 WorkBuddy 中配置 GHCP、Codemie、DIAL 或 ELITEA 的同事。  
> **使用原则**：先确认公司授权，再按目标平台配置。月度额度及模型可用性以当前内部平台页面为准。本文示例不含个人密钥或个人项目 ID。

---

## 1. 平台选择速览

| 平台 | 团队提供的月度额度 | 特点与接入方式 |
|---|---:|---|
| GHCP | $19 | 模型较多、IDE 结合紧密；WorkBuddy 经本机代理/协议转译代理接入 |
| Codemie | $150 | 通过 CodeMie CLI 启动本机 proxy；本指南列出已验证的 WorkBuddy 配置 |
| DIAL | $40 | 模型较多但额度相对少、限流较多；每个模型单独确认 Base URL |
| ELITEA | $100 | 模型较少、额度相对较多；通过 HTTP MCP 连接 Agent，再封装为 WorkBuddy 专家 |

以上额度按月重置，金额及平台特点是团队提供的信息，可能变化。建议的使用顺序为 **GHCP → Codemie → DIAL + ELITEA**，仅供规划参考，不是强制政策。

### 开始前检查

- [ ] WorkBuddy 已安装并登录。
- [ ] 已按公司流程申请所需平台、模型、项目或 Agent 权限。
- [ ] 已阅读该平台的最新内部说明。
- [ ] 已准备受保护的凭据存储方式；真实 Key、Token、Cookie 和个人 ID 不写入共享文档。
- [ ] 准备简单、非敏感的测试请求。

---

## 2. GHCP：本机代理与协议转译

### 2.1 确认账号、模型和代理

1. 按公司流程申请 GitHub Copilot 权限，确认获批公司账号可用。
2. 查看当前内部模型清单，记录所选模型的准确 ID 和所支持的 API 协议（Chat Completions 或 Responses）。
3. 阅读 [ghc-proxy 仓库](https://github.com/MartinForReal/ghc-proxy) 的最新 README，按当前说明安装、授权并启动。
4. 仅当模型协议与 WorkBuddy 接入协议不匹配时，使用公司认可的 [本地转译代理仓库](https://github.com/pgciq/ghcp-proxy)。按仓库 README 获取脚本、依赖和启动方法，不使用未经确认的旧命令。
5. 将 `start-ghc-proxy-with-translate.bat`、`responses_translate_proxy.py` 和 `stop-ghc-proxy-with-translate.bat` 放在 `ghc-proxy.exe` 同一目录下，再运行启动脚本。启动脚本会启动 ghc-proxy 和转译代理；使用结束或需要重启时，运行 `stop-ghc-proxy-with-translate.bat` 停止这两个代理进程。

典型本机链路：

```text
WorkBuddy → 本地转译代理 127.0.0.1:8315 → ghc-proxy 127.0.0.1:8314 → GHCP
```

### 2.2 WorkBuddy 配置示例

以下示例适用于相应转译代理配置；模型、能力和字段须按获批模型及当前代理实际设置核对。

```json
{
  "id": "gpt-6-luna",
  "name": "gpt@ghcp",
  "vendor": "openai",
  "url": "http://127.0.0.1:8315/v1/chat/completions",
  "apiKey": "ghcp-<YOUR_KEY>",
  "supportsToolCall": true,
  "supportsImages": true,
  "supportsReasoning": false,
  "useCustomProtocol": false
}
```

配置要点：

- 转译代理的 OpenAI 兼容 API 类型通常为 `openai-chat-completions`。
- 示例地址是完整的 Chat Completions URL；如果 WorkBuddy 当前界面要求 Base URL，请依照界面字段说明及代理 README 填写，不要重复拼接路径。
- 示例中的模型 ID、API Key 和 capability 字段不可照搬到其他模型。
- 本机代理保持绑定 `127.0.0.1`，不要暴露到局域网或公网。

### 2.3 验证与排障

1. 确认 ghc-proxy 与所需转译代理进程正在运行。
2. 在 WorkBuddy 选择已配置模型，发送简单、非敏感请求。
3. 若失败，先核对模型 ID、API 协议、代理状态和本机 URL。
4. 基础对话正常后，再按需要测试流式响应与工具调用。
5. 登录/权限失败时检查 Device Flow 与获批账号；协议或工具调用错误时查看最新代理版本及 [issue #69](https://github.com/MartinForReal/ghc-proxy/issues/69) 的相关讨论。
6. 对日志和错误信息脱敏后再联系管理员或维护者。

---

## 3. Codemie：本机 CodeMie Proxy

本节依据用户确认可用的 CodeMie 本机代理配置。模型列表可能随当前 CodeMie profile/project 改变。

### 3.1 启动与检查代理

在 PowerShell 中执行：

```powershell
codemie proxy start
codemie proxy status
```

健康状态应显示监听地址 `http://127.0.0.1:4001`。在 WorkBuddy 使用该模型期间保持代理运行；代理绑定回环地址，仅供同一台电脑上的客户端使用。

确认当前 CodeMie profile 中可用的模型：

```powershell
codemie models list
```

若 CLI 提示当前 project/profile 上下文，确认目标模型存在于该上下文中。

### 3.2 添加 WorkBuddy 自定义模型

可通过 WorkBuddy 自定义模型设置添加，或按团队当前做法编辑 `%USERPROFILE%\.workbuddy\models.json`。已验证示例：

```json
{
  "id": "gpt-6-luna-2026-09-22",
  "name": "gpt@codemie",
  "vendor": "openai",
  "url": "http://127.0.0.1:4001/v1",
  "apiKey": "codemie-proxy"
}
```

**重要：** Base URL 使用 `http://127.0.0.1:4001/v1`，不要追加 `/chat/completions`；WorkBuddy 客户端会添加 API route。模型 ID 必须在当前 CodeMie profile 中可用。

### 3.3 本地 Gateway Key 与安全说明

`codemie-proxy` 是 CodeMie CLI 默认的**本地网关 Key**，不是 CodeMie PAT 或上游 API 凭据。代理校验标准 Bearer header（`Authorization: Bearer codemie-proxy`）后，会移除入站认证头并应用代理自身配置的上游认证。不要把真实 PAT、SSO Cookie 或上游凭据填入 WorkBuddy 模型配置。

- `codemie proxy status` 会掩码显示 Key。
- 默认值保存在 `%USERPROFILE%\.codemie\proxy-daemon.json` 的 `gatewayKey` 字段。
- 保持监听仅绑定 `127.0.0.1`，不要将本机代理暴露到网络。
- WorkBuddy 通过手动添加的自定义 Provider 连接该代理；它不是内置 `codemie proxy connect` target。

### 3.4 验证与排障

1. 在 WorkBuddy 选择 `gpt@codemie`，发送简单、非敏感测试消息。
2. 请求失败时执行 `codemie proxy status`，检查 `http://127.0.0.1:4001` 是否健康监听。
3. 执行 `codemie models list`，确认模型在当前 profile/project 中可用。
4. 检查 Base URL 是否严格为 `http://127.0.0.1:4001/v1`，不要加 `/chat/completions`。
5. 不再使用时按当前 CodeMie CLI 说明停止或管理代理。

---

## 4. DIAL：按模型配置 API

### 4.1 申请 Key 并查模型

1. 打开 [DIAL Key portal](https://dial-keys.lab.epam.com/)，按页面流程申请个人 API Key 并等待审批。
2. 查看内部的[可用模型与速率限制说明](https://kb.epam.com/spaces/EPMGPT/pages/2590748121/Personal+API+Keys+Available+Models+and+Rate+Limits)。
3. 打开 [DIAL Models Garden](https://dial-models-garden.lab.epam.com/)，选择已获授权的模型，记录模型/deployment ID、该模型的 Base URL、协议、API version、能力与限流。
4. 如需 Key 用法参考，查看 [AI DIAL ChatLab / Project API Key](https://kb.epam.com/spaces/EPMGPT/pages/2433218674/AI+DIAL+ChatLab#AIDIALChatLab-ProjectAPIKey)。内部页面可能需要 EPAM 网络或权限。

**每个 DIAL 模型的 Base URL 可能不同。** 一律以 Models Garden 对应模型详情页为准，不要复用其他模型的 URL。

### 4.2 示例模型和配置

示例模型：`gpt-6.2-sol-2026-11-17`。以下端点和版本参数是参考示例，使用前仍应核对模型页面：

```text
Base URL: https://ai-proxy.lab.epam.com/openai/deployments/gpt-6.2-sol-2026-11-17/chat/completions
Model ID: gpt-6.2-sol-2026-11-17
API version example: 2024-10-21
```

WorkBuddy 自定义模型示例：

```json
{
  "id": "gpt-6.2-sol",
  "name": "gpt@dial",
  "vendor": "openai",
  "url": "https://ai-proxy.lab.epam.com/openai/deployments/gpt-6.2-sol-2026-11-17/chat/completions",
  "apiKey": "dial-<YOUR_KEY>",
  "supportsToolCall": true,
  "supportsImages": false,
  "supportsReasoning": false,
  "useCustomProtocol": false
}
```

能力字段仅为该示例提供。按 Models Garden 和 WorkBuddy 当前配置要求确认认证字段、协议、API version 及能力。不要把示例占位 Key 当作有效凭据。

### 4.3 验证与排障

- 先发简单、非敏感请求；成功后再验证流式或工具调用。
- **401/403**：检查个人 Key 是否有效及是否有模型权限；不要在支持聊天中粘贴 Key。
- **404**：核对 deployment 路径和模型 ID，尤其版本字符串。
- **429**：按内部限流说明等待、降低并发或错峰；不得以多 Key 绕过配额。
- **连接超时**：确认公司网络/VPN、内部域名和权限。

---

## 5. ELITEA：HTTP MCP 与 WorkBuddy 专家

### 5.1 准备 Agent

1. 登录 ELITEA，确认你有目标项目及 Agent 的访问权限。
2. 按 ELITEA 的流程创建个人 API Key，安全保存。
3. 确认 Agent 已配置并发布/激活。
4. 在个人受控位置记录必要的 Project/Application/Participant/Author ID；不要把真实 ID 放进共享指南。

### 5.2 配置远程 MCP

在 WorkBuddy 当前自定义连接器/MCP 配置中添加 HTTP remote server。示例：

```json
{
  "mcpServers": {
    "Elitea-mcp-server": {
      "type": "http",
      "url": "https://next.elitea.ai/app/{PROJECT_ID}/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_ELITEA_API_KEY>"
      }
    }
  }
}
```

将 `{PROJECT_ID}` 换成你获授权的项目 ID，并使用自己的 Key。保存后按 WorkBuddy 要求执行 **Trust**，确认预期 MCP 工具可见。可用“列出当前 Elitea MCP 有哪些工具”做简单验证。

### 5.3 创建和使用 WorkBuddy 专家

1. 按 WorkBuddy 专家管理流程创建/注册调用该 Elitea Agent 的专家包。
2. 按当前专家包指南填写所需 Agent 与项目参数、校验并注册。
3. 在专家中心打开专家独立会话，用非敏感请求测试。
4. 需要延续上下文时在同一会话中复用 session UUID。
5. 不要假定远程 Elitea Agent 可直接读取本机文件；只有在权限与数据策略允许时，才通过批准的方式提供必要内容。

参考示例的本机专家包路径：

```text
%USERPROFILE%\\.workbuddy\\plugins\\marketplaces\\my-experts\\plugins\\elitea-code
```

这是特定 Windows 用户的本机路径，不是可移植定义。应按自己的安装路径和 WorkBuddy 专家注册状态核实。

---

## 6. 共通安全基线

- 只使用公司批准的平台、账号、模型、Agent 与数据类型。
- 个人 API Key、PAT、Token、Cookie、项目 ID、session UUID 不写进共享文档、聊天、截图或代码仓库。
- 发现凭据泄露时按公司流程立即撤销或轮换。
- 本机代理仅监听 loopback；不要对外暴露。
- 首次连接和排障使用非敏感测试内容；日志与错误报告先脱敏。
- 额度、模型、端点、限流、CLI 参数和 UI 会变更；执行前查看当前内部说明。

## 7. 接入完成检查清单

- [ ] 我有目标平台、模型、项目或 Agent 的访问授权。
- [ ] 模型 ID、协议和 endpoint 与当前来源页面一致。
- [ ] 所需本机代理正在运行，监听地址和安全边界正确。
- [ ] 凭据为本人获批凭据，并安全保存。
- [ ] 简单、非敏感测试请求成功。
- [ ] 已了解模型限流、当月额度和数据处理要求。
- [ ] 对外分享的指南只含占位符，不含真实密钥或个人 ID。

## 8. 参考链接

### EPAM 内部资源

- DIAL Key portal：<https://dial-keys.lab.epam.com/>
- DIAL 可用模型与速率限制：<https://kb.epam.com/spaces/EPMGPT/pages/2590748121/Personal+API+Keys+Available+Models+and+Rate+Limits>
- **DIAL Models Garden（模型调用地址首选查询入口）**：<https://dial-models-garden.lab.epam.com/>
- 示例模型 `gpt-6.2-sol-2026-11-17`：<https://dial-models-garden.lab.epam.com/models/gpt-6.2-sol-2026-11-17>
- DIAL ChatLab / Project API Key：<https://kb.epam.com/spaces/EPMGPT/pages/2433218674/AI+DIAL+ChatLab#AIDIALChatLab-ProjectAPIKey>
- DIAL 可用模型 API（内部 endpoint）：<https://ai-proxy.lab.epam.com/openai/models>
- CodeMie 本机代理说明：团队共享仓库中的 `WorkBuddy-CodeMie-Proxy.md`（请打开仓库最新版本）
- ELITEA 接入说明：团队共享仓库中的 `Elitea WorkBuddy guide.md`（请打开仓库最新版本）

### GHCP 与公开 DIAL 文档

- GHCP proxy：<https://github.com/MartinForReal/ghc-proxy>
- WorkBuddy GHCP 转译代理：<https://github.com/pgciq/ghcp-proxy>
- GHCP 协议兼容 issue #69：<https://github.com/MartinForReal/ghc-proxy/issues/69>
- DIAL 公开支持模型文档：<https://docs.dialx.ai/platform/supported-models>
- DIAL 公开模型配置参考：<https://docs.dialx.ai/services/core/configuration/models>

**Models Garden 查询要点：**进入获授权模型详情页，准确复制模型/deployment ID 与模型专属 Base URL；同时核对 API 协议、API version、能力和限流。内部链接需要权限时联系团队管理员，不要猜测替代链接。
