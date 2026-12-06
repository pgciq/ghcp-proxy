# WorkBuddy with the CodeMie local proxy

## Verified working configuration

WorkBuddy can use the currently running CodeMie proxy as a custom OpenAI-compatible model provider:

- **Base URL:** `http://127.0.0.1:4001/v1`
- **Model ID:** `gpt-6-luna-2026-09-22`
- **API key:** `codemie-proxy` (the CodeMie CLI's default local gateway key)
- **Proxy start:** `codemie proxy start`
- **Proxy status:** `codemie proxy status`

The user confirmed that this configuration works in WorkBuddy. Configure the base URL, model ID, and API key in WorkBuddy's custom model settings (`%USERPROFILE%\.workbuddy\models.json` or the WorkBuddy UI). Do not append `/chat/completions` to the base URL; the client adds the API route.

## Key/auth behavior

The CodeMie proxy expects an exact standard Bearer authorization header, such as `Authorization: Bearer codemie-proxy`. The gateway key is a local proxy check; after validating it, the proxy removes the incoming authorization header and applies its configured upstream authentication. The default value `codemie-proxy` is a built-in local gateway key, not a CodeMie PAT or upstream API credential.

The proxy status command masks the key. The default value is recorded in `%USERPROFILE%\.codemie\proxy-daemon.json` under `gatewayKey`. Avoid putting any real PAT, SSO cookie, or upstream credential in WorkBuddy's model configuration for this local proxy.

## Start and troubleshoot

In PowerShell:

```powershell
codemie proxy start
codemie proxy status
```

Expected status includes a healthy listener at `http://127.0.0.1:4001`. If the proxy is stopped, start it before using the WorkBuddy model. The proxy is bound to loopback (`127.0.0.1`), so it is intended for clients on the same machine.

If model discovery or a request fails, verify the model is available in the active CodeMie profile with:

```powershell
codemie models list
```

The proxy configuration can be specific to the active CodeMie profile/project. A profile warning about the project indicates which project context the proxy is using.

## Scope and caveats

- WorkBuddy is not currently listed as a built-in `codemie proxy connect` target; this is a manual custom-provider configuration.
- The endpoint/model/key configuration above was confirmed working by the user, but model availability may change with the active CodeMie profile.
- Keep the proxy bound to loopback. Do not expose this local listener to a network without configuring a strong, private gateway key and appropriate network controls.
