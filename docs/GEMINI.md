# Gemini

NexusAI talks to Gemini straight through Google's Code Assist service, the one Gemini CLI uses. Gemini CLI itself isn't needed or used. It's for a company Google account with a Gemini Code Assist Standard or Enterprise licence.

## Set it up

1. Put the settings below in `.env` in the app folder (copy `.env.example` if there's none yet). Real environment variables win over the file.
2. Restart NexusAI.
3. Open **Settings › Models**. On the **Gemini** row, choose **Sign in**. Sign in to Google with the company account, copy the code the page shows, paste it into the row and choose **Send**.
4. The row says **Signed in**. Choose **Make default** to use Gemini for Posty and every agent on Default, or pick Gemini for one chat in its model picker.

The sign-in is kept on this computer with NexusAI's other secrets and renews by itself. **Sign out** is under ⋯ on the row.

## Settings

| Setting | Needed | What it is | Default |
|---|---|---|---|
| `NEXUSAI_GEMINI_CLIENT_ID` | Yes | The Google sign-in app's id: `OAUTH_CLIENT_ID` in Gemini CLI's source, `packages/core/src/code_assist/oauth2.ts` | None. Sign in says it's missing |
| `NEXUSAI_GEMINI_CLIENT_SECRET` | Yes | That app's `OAUTH_CLIENT_SECRET`, from the same file | None |
| `NEXUSAI_GEMINI_PROJECT` | Yes, for Standard or Enterprise | The company's Google Cloud project **ID** (not its number), for example `my-project-123` | None. Google refuses without it and the error says so |
| `NEXUSAI_GEMINI_MODELS` | No | Models to offer, separated by commas. The first is the default | `gemini-3.8-flash,gemini-3.1-pro-preview` |
| `NEXUSAI_GEMINI_EFFORT` | No | How much Gemini thinks when the chat and the agent don't say: `minimal`, `low`, `medium` or `high`. Pro models take no `minimal`, so they use `low` instead | `medium` |
| `NEXUSAI_GEMINI_USER_AGENT` | No | Only if the company's setup says so: what the calls name themselves as. `{model}` becomes the model, for example `GeminiCLI/0.30.0/{model} (win32; x64; terminal)` | `NexusAI/<version>` |

Example `.env`:

```sh
NEXUSAI_GEMINI_CLIENT_ID=...
NEXUSAI_GEMINI_CLIENT_SECRET=...
NEXUSAI_GEMINI_PROJECT=my-project-123
```

## How much it thinks

Each chat sets its own model and Thinking level in its model picker, and keeps them; a new chat starts on the last ones picked. Otherwise the level comes from the agent, then from the Default card in Settings › Models, then from `NEXUSAI_GEMINI_EFFORT`, then Medium.

## Notes

- Calls to Google don't check the TLS certificate, because the company network inspects TLS with its own certificate (`gemini_api.py`).
- Models are named `gemini` (the default) or `gemini/<model>`, for example in an agent's `model:` field. Choices saved as `gemini-cli…` before 2026-12-09 were moved to `gemini…`.
- Errors say what Google said: a missing project, an account to verify (with the link), a plan without access, or a quota to wait for.
- Gemini sees pictures: those attached in a chat, and browser screenshots (`IMAGES_PLAN.md`). They go inside the request, unmasked.
