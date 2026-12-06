# EPAM LLM Platforms in WorkBuddy
## Step-by-Step Setup Guide

**Audience:** EPAM colleagues setting up one or more company-approved LLM platforms in WorkBuddy  
**Purpose:** Provide a practical setup checklist for GHCP, Codemie, DIAL, and ELITEA.  
**Security note:** This guide uses placeholders only. Never put personal API keys, access tokens, project IDs, or other credentials in shared documents, screenshots, source code, or chat messages.

---

## 1. Choose a Platform

The following monthly quota figures and characteristics are based on the information supplied for this internal sharing session. Quotas reset monthly and may change; verify current entitlements and model availability in EPAM's internal resources.

| Platform | Monthly quota (indicative) | Typical characteristics | Suggested use |
|---|---:|---|---|
| GHCP | $19 | Smaller quota, broad model selection, close IDE integration | A convenient first option when IDE integration is important |
| Codemie | $150 | Larger quota; proxy is enabled through command-line setup | A practical next option for regular or higher-volume use |
| DIAL | $40 | Broad model selection, but comparatively limited quota and stricter rate limits | Use when a specific DIAL model or capability is needed |
| ELITEA | $100 | Smaller model selection, comparatively substantial quota; supports agent workflows | Use an ELITEA agent as a WorkBuddy expert for suitable tasks |

A suggested order for trying the platforms is **GHCP → Codemie → DIAL and/or ELITEA**. This is a usage suggestion, not a mandatory company policy. Follow current EPAM access, security, and quota guidance.

Before starting, confirm that you have:
- WorkBuddy installed and available on your managed workstation.
- Access to the relevant EPAM platform and its internal documentation.
- Permission to use the model, project, proxy, or agent you intend to configure.
- A secure place to store credentials, such as the approved password manager.

---

## 2. GHCP Setup

### How the connection works

Some GHCP models use the Chat Completions API, while others (including `gpt-6.1-terra` and some Grok/MAI models) use the Responses API. If the selected model requires Responses but the WorkBuddy connection expects Chat Completions, use the company-approved local translation proxy between WorkBuddy and `ghc-proxy`. Do not assume every model supports the same API protocol.

### Step 1 — Confirm access and select a model

1. Sign in with your company GitHub Copilot account using the approved EPAM process.
2. Check the current internal GHCP model list and identify the exact model ID.
3. Confirm which API protocol the model supports: Chat Completions or Responses.
4. Check whether the model has parameter restrictions (for example, unsupported sampling parameters such as `temperature`).

### Step 2 — Start the approved proxy components, if required

If your model requires Responses API translation, obtain the approved `ghc-proxy` and WorkBuddy translation-proxy package from the team or the designated internal repository. Follow its README or runbook for installation and startup. Do not copy another colleague's credentials or run an unreviewed proxy script.

Place `start-ghc-proxy-with-translate.bat`, `responses_translate_proxy.py`, and `stop-ghc-proxy-with-translate.bat` in the same directory as `ghc-proxy.exe`. Run the start script to launch both ghc-proxy and the translation proxy. When finished, or before restarting them, run `stop-ghc-proxy-with-translate.bat`; it is used to stop both proxy processes.

When the approved configuration uses the standard local ports, the expected arrangement is:

```text
WorkBuddy -> local translation proxy (127.0.0.1:8315) -> ghc-proxy (127.0.0.1:8314) -> GHCP
```

The translation proxy forwards non-model HTTP routes (including `/`, `/dashboard`, `/requests`, `/metrics/dashboard`, and `/health`) to ghc-proxy. Its local `/healthz` endpoint is only a liveness check; the dashboard's status values come from ghc-proxy. Use the actual ports and launch scripts specified by the approved package. Confirm that both required local processes are running before testing WorkBuddy.

### Step 3 — Add the model in WorkBuddy

1. Open WorkBuddy's model/provider settings.
2. Add an OpenAI-compatible provider (or edit the existing provider, if instructed by your internal runbook).
3. For the translated endpoint, use the following values only when they match the approved local proxy configuration:
   - **Protocol / API type:** `openai-chat-completions`
   - **Base URL:** `http://127.0.0.1:8315/v1`
   - **Model ID:** the exact model ID from the internal model list
   - **API key:** WorkBuddy requires a non-empty value. Use the approved value for your setup; if the local proxy does not validate this field, a non-empty placeholder such as `local-proxy` is sufficient. Do not reuse another person's key.
4. If the model uses Chat Completions directly, configure the endpoint and protocol prescribed by the current GHCP instructions instead of routing through the translator.
5. Save the provider and select the model for a small test conversation.

For this local proxy setup, `ghc-proxy` can store an API key in `%APPDATA%\ghc-tunnel\config.yaml`. This key is separate from the WorkBuddy `apiKey` field; the local proxy itself does not require WorkBuddy to send it. Do not put personal upstream credentials in a shared guide.

### Example WorkBuddy model configuration

This example uses `local-proxy` as a non-secret placeholder for the WorkBuddy-required `apiKey` field. Use the approved value for your setup if your local proxy validates the field; do not copy a real key from a colleague.

```json
{
  "id": "gpt-6-luna",
  "name": "gpt@ghcp",
  "vendor": "openai",
  "url": "http://127.0.0.1:8315/v1/chat/completions",
  "apiKey": "local-proxy",
  "supportsToolCall": true,
  "supportsImages": true,
  "supportsReasoning": false,
  "useCustomProtocol": false
}
```

Use this URL only when it matches the local proxy and route configured on your workstation. The model ID, capabilities, and endpoint may differ for other GHCP models.

> Do not expose a local proxy port to the network unless your security team explicitly instructs you to do so. The local endpoint is intended for local use.

### Step 4 — Verify and operate

- Test a short plain-text prompt first.
- If you need tool calling, test it with a harmless, approved example.
- Keep both proxy processes running for as long as WorkBuddy needs them.
- When finished, or before restarting, run `stop-ghc-proxy-with-translate.bat` to stop both proxy processes.
- If a request hangs during streaming, check that the approved proxy version is current; the translation proxy should close streamed connections correctly rather than leave the client waiting on a keep-alive connection.

---

## 3. Codemie Setup

WorkBuddy can connect to the running CodeMie local proxy as a custom OpenAI-compatible model provider. The example below was confirmed working in the referenced setup. Model availability can depend on the active CodeMie profile/project and may change.

### Step 1 — Start and check the local proxy

Open PowerShell and run:

```powershell
codemie proxy start
codemie proxy status
```

A healthy status should show a listener at `http://127.0.0.1:4001`. Start the proxy before using this WorkBuddy model and keep it running while you need the connection. The listener is bound to loopback and is intended for clients on the same machine.

To confirm that the model is available in the active CodeMie profile, run:

```powershell
codemie models list
```

The proxy configuration can be profile- or project-specific. If status output warns about the active project context, verify that this is the profile/project where the model is available.

### Step 2 — Configure the custom model in WorkBuddy

Add a custom OpenAI-compatible provider in WorkBuddy's model settings, or edit `%USERPROFILE%\.workbuddy\models.json`. Use the following verified example:

```json
{
  "id": "gpt-6-luna-2026-09-22",
  "name": "gpt@codemie",
  "vendor": "openai",
  "url": "http://127.0.0.1:4001/v1",
  "apiKey": "codemie-proxy"
}
```

**Important:** Use the Base URL exactly as shown. Do **not** append `/chat/completions`; WorkBuddy adds the API route. The model ID must be available in the active CodeMie profile.

### Step 3 — Understand the local gateway key

For this local proxy, `codemie-proxy` is the CodeMie CLI's default **local gateway key**, not a CodeMie PAT or upstream API credential. The proxy expects the standard header `Authorization: Bearer codemie-proxy`; after validating this local value, it removes the incoming authorization header and applies its configured upstream authentication. Do not put a real PAT, SSO cookie, or upstream credential in WorkBuddy's model configuration.

The proxy status command masks the key. Its default value is stored under `gatewayKey` in `%USERPROFILE%\.codemie\proxy-daemon.json`. Do not expose this listener to a network; keep it bound to `127.0.0.1` unless an approved network deployment explicitly requires otherwise and has appropriate controls.

### Step 4 — Test and troubleshoot

1. Select the configured `gpt@codemie` model in WorkBuddy and send a short, non-sensitive test prompt.
2. If the request fails, check `codemie proxy status` and confirm the listener is healthy at `http://127.0.0.1:4001`.
3. Run `codemie models list` to confirm that the model is available in the active profile.
4. Verify the WorkBuddy Base URL is `http://127.0.0.1:4001/v1` (without `/chat/completions`) and the model ID matches the active profile.
5. Stop or manage the proxy using the current CodeMie CLI instructions when you no longer need it.

WorkBuddy is configured here as a manual custom provider; it is not a built-in `codemie proxy connect` target.

---

## 4. DIAL Setup

### Step 1 — Request an API key

1. Visit the DIAL key portal: <https://dial-keys.lab.epam.com/>.
2. Sign in with your company account and request an API key according to the portal's instructions.
3. Store the key in the approved password manager. Treat it as a secret; do not include it in screenshots or shared setup files.

### Step 2 — Find the model configuration

1. Open EPAM's internal model/rate-limit documentation and DIAL Models Garden.
2. Select the model you are authorized to use.
3. Record the exact model ID, its **model-specific Base URL**, required API version, protocol, and rate limits.
4. Check whether the model has special request-parameter restrictions.

**Important:** DIAL models can use different Base URLs. Do not copy a Base URL from another model or from this example without checking the selected model's page.

### Step 3 — Configure WorkBuddy

1. Add an OpenAI-compatible provider in WorkBuddy.
2. Use the protocol specified for the selected DIAL model.
3. Set the Base URL to the exact model-specific endpoint from Models Garden.
4. Add your own DIAL API key in the credential field.
5. Enter the exact model ID and any required API-version parameter as specified by the model documentation.
6. Save the configuration.

### Example endpoint (illustrative only)

The following example was provided for `gpt-6.2-sol-2026-11-17`. Verify that it is still current before use:

```text
Base URL: https://ai-proxy.lab.epam.com/openai/deployments/gpt-6.2-sol-2026-11-17/chat/completions
Model ID: gpt-6.2-sol-2026-11-17
API version example: 2024-10-21
```

The API version must be confirmed in the model's current documentation. Do not treat this example as a universal DIAL endpoint.

### Example WorkBuddy model configuration

This example uses the supplied DIAL model ID and endpoint. Insert your own API key through WorkBuddy's secure credential field; the placeholder below is not a working key.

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

The capabilities shown are for this example only. Verify the selected model's current settings and required API-version configuration before saving.

### Step 4 — Test within limits

1. Send a short test request.
2. If you receive a rate-limit response, wait and retry according to the documented limit; do not repeatedly retry in a tight loop.
3. If the model rejects a parameter, remove or change it only as permitted by the model documentation.

---

## 5. ELITEA Setup

ELITEA can be connected to WorkBuddy as a remote HTTP MCP service. An ELITEA Agent can then be registered as a WorkBuddy expert. Exact UI labels can change; consult the current ELITEA guide and your project instructions.

### Step 1 — Prepare the ELITEA project and agent

1. Sign in to ELITEA and open the project containing the agent you are authorized to use.
2. Confirm that the agent is ready and that you have permission to access its MCP endpoint.
3. Obtain your own ELITEA API key through the approved process.
4. Record the project ID privately; do not include the ID or key in material shared with colleagues.

### Step 2 — Add the remote MCP service in WorkBuddy

1. Open WorkBuddy's MCP / connector settings and add a remote HTTP MCP service.
2. Use the project-specific endpoint in this pattern:

   ```text
   https://next.elitea.ai/app/{PROJECT_ID}/mcp
   ```

3. Replace `{PROJECT_ID}` with the ID for your authorized project.
4. Configure authentication as a Bearer token using your own ELITEA API key, following the current WorkBuddy and ELITEA instructions.
5. Save the configuration and complete the required trust/approval step in WorkBuddy.
6. Check that the expected MCP tools are visible and available.

Never publish a real key in this guide. A shared document should contain placeholders only, for example `<YOUR_ELITEA_API_KEY>`.

### Example WorkBuddy MCP configuration

The following is a sanitized example. Replace `{PROJECT_ID}` with the ID of the project you are authorized to use, and provide your own API key through the approved secure configuration flow.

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

### Step 3 — Register the ELITEA agent as an expert

1. In WorkBuddy's expert management flow, create or register an expert that points to the authorized ELITEA agent.
2. Provide the required agent/project details using the current ELITEA guide.
3. Test the expert with a simple, non-sensitive request.
4. If the workflow supports a conversation/session UUID, reuse the same UUID when you want to continue the same ELITEA session and preserve its context.

### Example ELITEA expert location

The expert package in the supplied example is located at:

```text
%USERPROFILE%\\.workbuddy\\plugins\\marketplaces\\my-experts\\plugins\\elitea-code
```

This path is specific to the example user's Windows workstation. On another machine, use that user's actual profile path and confirm that the expert package has been installed and registered in WorkBuddy. Do not copy the folder blindly or treat a local path as a portable expert definition.

### Known limitation

An ELITEA agent connected remotely should not be assumed to have access to files on your local workstation. Provide information through approved, supported channels, and do not send confidential files unless your policy and the integration explicitly allow it.

---

## 6. Credential and Data Safety Checklist

Before sharing a setup guide, screenshot, command, or configuration file, verify that it contains none of the following:

- A personal API key, Bearer token, password, cookie, or private access token.
- A personal project ID or session identifier that should not be shared.
- A private endpoint or internal identifier that recipients are not authorized to see.
- Confidential prompts, customer data, source code, or documents.

Additional practices:
- Use only your own approved credentials; do not share or copy keys between colleagues.
- Prefer the approved password manager or credential store over plaintext configuration files.
- Rotate or revoke a credential immediately if it is exposed.
- Follow EPAM data-classification, acceptable-use, and retention policies when sending content to a model or agent.
- Use only models, projects, and tools for which you have access approval.

---

## 7. Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| GHCP responds with an unsupported API/protocol error | The selected model expects Responses while the client is sending Chat Completions, or vice versa | Verify the model's supported protocol. Use the approved translation proxy only when required. |
| GHCP reports an invalid `tool` role, missing function name, or invalid text item type | Request/response shapes differ between Chat Completions and Responses | Confirm that the current approved translation proxy is in use and up to date. |
| A streamed response never finishes | A local proxy process or streaming connection did not close correctly | Confirm both proxy processes are healthy, use the approved current build, and restart using its documented procedure. |
| GHCP rejects `temperature` or another sampling option | The model does not support that parameter | Remove the parameter if the model documentation permits it; use the approved proxy's supported handling. |
| Codemie requests fail immediately | The proxy is stopped, unauthenticated, or using a different endpoint | Re-run the documented sign-in flow, verify proxy readiness, and compare the endpoint in WorkBuddy with the current terminal output. |
| DIAL returns 401/403 | The key is invalid, expired, or not authorized for the model | Confirm the key is yours and active; verify model access. Do not paste the key into a support chat. |
| DIAL returns 404 or deployment/model not found | Wrong model ID or Base URL | Copy both values from the selected model's current Models Garden page. Remember that Base URLs are model-specific. |
| DIAL returns 429 / rate limit | The model's request limit has been reached | Check the current rate-limit documentation and retry after the permitted interval. |
| ELITEA MCP tools do not appear | Endpoint, project ID, Bearer authentication, or trust approval is incorrect | Check the project-specific MCP URL, your own key, and WorkBuddy's trust/approval status. Never share the key while troubleshooting. |
| ELITEA agent cannot read a local file | Remote agents do not automatically have local workstation access | Use an approved supported file-transfer or content-sharing method, if allowed by policy. |

If the issue persists, capture a sanitized error message, the model ID, platform, timestamp, and relevant non-secret configuration details. Remove keys, tokens, and sensitive content before contacting the internal support channel.

---

## 8. Final Verification Checklist

- [ ] I have access approval for the selected platform, model, project, or agent.
- [ ] I used the exact model ID and platform-specific endpoint from current internal documentation.
- [ ] I selected the API protocol supported by that model.
- [ ] Any required local proxy is running and configured using the approved package.
- [ ] My credentials are private and stored securely.
- [ ] I tested a short, non-sensitive request.
- [ ] I understand the relevant quota, rate limits, and data-handling requirements.
- [ ] The material I share with colleagues contains placeholders, not live credentials.

---

## 9. Quick Reference

| Platform | Where to start | WorkBuddy connection pattern |
|---|---|---|
| GHCP | Company GitHub Copilot access and internal model list | Direct supported endpoint, or approved local translation proxy when a model's protocol requires it |
| Codemie | Current internal Codemie onboarding guide | Start the documented command-line proxy, then use its supplied endpoint/model configuration |
| DIAL | <https://dial-keys.lab.epam.com/> and DIAL Models Garden | Model-specific Base URL, exact model ID, required API version, and your own API key |
| ELITEA | Authorized ELITEA project and current Elitea WorkBuddy guide | Remote HTTP MCP endpoint `https://next.elitea.ai/app/{PROJECT_ID}/mcp`, Bearer authentication, then register the agent as an expert |

**Reference note:** Internal URLs, model availability, quotas, command-line instructions, and UI labels may change. Always use the current EPAM documentation and approved access procedures as the source of truth.

---

## 10. Reference Links

### EPAM internal resources

| Resource | Link | Notes |
|---|---|---|
| DIAL API key portal | <https://dial-keys.lab.epam.com/> | Request or manage your personal DIAL API key; access may require the EPAM network/account. |
| DIAL available-models endpoint | <https://ai-proxy.lab.epam.com/openai/models> | Internal endpoint for model discovery. Use it to check available deployment/model IDs when permitted. This is an API endpoint, not necessarily the visual Models Garden page. |
| DIAL Models Garden | <https://dial-models-garden.lab.epam.com/> | Internal model catalog and primary place to find each model's exact calling URL, model ID, API version, protocol, and limits. EPAM access/VPN may be required. |
| DIAL model example: `gpt-6.2-sol-2026-11-17` | <https://dial-models-garden.lab.epam.com/models/gpt-6.2-sol-2026-11-17> | Direct model-detail page used in the DIAL example above. Check the current page before reusing its endpoint or parameters. |
| DIAL ChatLab / Project API Key guidance | <https://kb.epam.com/spaces/EPMGPT/pages/2433218674/AI+DIAL+ChatLab#AIDIALChatLab-ProjectAPIKey> | Internal guide for DIAL ChatLab and project API key usage; access may require EPAM authentication. |
| CodeMie local proxy setup note | `WorkBuddy-CodeMie-Proxy.md` in the approved `ghcp-proxy` repository | Internal reference file describing the verified local proxy configuration. Use the latest version from the shared repository rather than a workstation-local path. |
| GHCP proxy source | <https://github.com/MartinForReal/ghc-proxy> | Check the repository README and current release instructions before installing or updating. |
| GHCP proxy issue / protocol notes | <https://github.com/MartinForReal/ghc-proxy/issues/69> | Discussion of protocol compatibility and model behavior; verify current status in the issue. |

### Public platform documentation

| Resource | Link | Notes |
|---|---|---|
| DIAL supported models | <https://docs.dialx.ai/platform/supported-models> | Public DIAL documentation; it does not replace EPAM's internal model access list or rate-limit information. |
| DIAL model configuration reference | <https://docs.dialx.ai/services/core/configuration/models> | Public technical reference for DIAL model configuration and routing. |
| DIAL platform | <https://dialx.ai/platform> | Public overview of DIAL platform components. |

**Models Garden lookup checklist:** Select the model in the internal DIAL Models Garden, then copy its deployment/model ID and model-specific Base URL exactly. Confirm the API protocol, required API version, capabilities, and rate limits on that model's detail page before adding it to WorkBuddy. The public DIAL documentation above is supplemental and may describe different models or deployments.
