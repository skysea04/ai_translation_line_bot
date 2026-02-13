# AI Translation LINE Bot

LINE 群組即時翻譯機器人，自動翻譯印尼語（Bahasa Indonesia）和繁體中文之間的訊息。使用 Gemini API 進行上下文感知翻譯，部署在 Cloudflare Workers 上。

## 功能

- 自動偵測語言並翻譯（印尼語 ↔ 繁體中文）
- 參考最近 20 則對話紀錄（含時間戳記），提供上下文感知的翻譯
- 口語化、自然的翻譯風格
- 不翻譯表情符號、純數字等不需要翻譯的內容
- 零外部依賴，僅使用 Python 標準庫 + Cloudflare Workers 內建 API

## 專案架構

```
src/
├── cf_worker.py           # Cloudflare Workers 進入點（HTTP 路由）
├── services.py            # 業務邏輯（webhook 處理、翻譯流程編排）
├── constants.py           # 設定常數、Prompt 模板
├── domain/
│   └── message.py         # 資料模型（ChatMessage, TranslationResult）
└── repository/
    ├── line.py            # LINE Messaging API 串接
    ├── gemini.py          # Gemini API 串接
    └── kv.py              # Cloudflare KV 訊息歷史存取
```

### 資料流

```
LINE 群組訊息
    │
    ▼
Cloudflare Workers (cf_worker.py)
    │  收到 POST /webhook
    │  立即回傳 200 給 LINE ← 避免 webhook 逾時
    │  透過 waitUntil() 在背景處理翻譯
    │
    ▼
services.py
    │
    ├─ 1. 驗證 LINE webhook 簽章（HMAC-SHA256）
    ├─ 2. 解析事件，過濾出文字訊息
    ├─ 3. 取得發送者顯示名稱（LINE API）
    ├─ 4. 從 Cloudflare KV 讀取最近對話紀錄
    ├─ 5. 呼叫 Gemini API 翻譯（附上下文）
    ├─ 6. 將原始訊息存入 KV（供未來翻譯參考）
    └─ 7. 透過 LINE reply API 回傳翻譯結果
```

### 非同步機制與 waitUntil

Cloudflare Workers 有執行時間限制(10ms cpu time)。如果在 `fetch()` handler 中同步等待 Gemini API 回應（可能需要數秒），會導致：
- LINE webhook 逾時重送
- Worker 被 Cloudflare 強制中止

解決方式是使用 `ctx.waitUntil()`：

```python
async def _handle_webhook(self, request):
    body = await request.text()
    signature = request.headers.get("x-line-signature", "")

    # 背景處理：LINE 立刻收到 200，翻譯在背景執行
    self.ctx.waitUntil(handle_webhook(...))

    return Response.json({"status": "ok"})  # 立即回傳
```

`waitUntil()` 告訴 Cloudflare：「我已經回傳 HTTP response 了，但請讓 Worker 繼續執行這個 async task 直到完成。」這樣 LINE 不會因為等太久而重送 webhook，而翻譯和回覆可以在背景完成。

## 前置需求

- [Node.js](https://nodejs.org/) (v18+)（用於 Wrangler CLI）
- [uv](https://github.com/astral-sh/uv)（Python 套件管理）
- [Cloudflare 帳號](https://dash.cloudflare.com/)（免費方案即可）

## 設定步驟

### 1. 建立 LINE Bot

1. 前往 [LINE Developers Console](https://developers.line.biz/console/)
2. 建立一個新的 **Provider**（或使用現有的）
3. 在 Provider 下建立一個 **Messaging API Channel**
4. 記下以下資訊：
   - **Channel secret**：在 Basic settings 頁面
   - **Channel access token**：在 Messaging API 頁面，點擊 Issue 產生
5. 在 Messaging API 頁面設定：
   - **Allow bot to join group chats**：Enabled
   - **Auto-reply messages**：Disabled（在 LINE Official Account Manager 中關閉）
   - **Greeting messages**：Disabled（在 LINE Official Account Manager 中關閉）

> Webhook URL 在部署完成後再設定（步驟 3）。

### 2. 取得 Gemini API Key

1. 前往 [Google AI Studio](https://aistudio.google.com/)
2. 登入 Google 帳號
3. 點擊左側選單的 **Get API key**
4. 點擊 **Create API key**，選擇或建立一個 Google Cloud 專案
5. 複製產生的 API key

> 免費方案限制（gemini-2.5-flash-lite）：15 RPM / 1,000 RPD，足夠一般群組使用。

### 3. 部署到 Cloudflare Workers

```bash
# 複製專案
git clone <repo-url>
cd ai_translation_line_bot

# 建立 KV namespace
npx wrangler kv namespace create "MESSAGE_HISTORY"
# 將輸出的 id 填入 wrangler.toml 中的 kv_namespaces.id

# 設定 secrets
npx wrangler secret put LINE_CHANNEL_SECRET
npx wrangler secret put LINE_CHANNEL_ACCESS_TOKEN
npx wrangler secret put GEMINI_API_KEY

# 部署
uv run --group workers pywrangler deploy
```

部署成功後會顯示 Worker URL，例如：
```
https://ai-translation-line-bot.<your-subdomain>.workers.dev
```

### 4. 設定 LINE Webhook

1. 回到 [LINE Developers Console](https://developers.line.biz/console/) → 你的 Channel → Messaging API
2. 在 **Webhook URL** 填入：`https://ai-translation-line-bot.<your-subdomain>.workers.dev/webhook`
3. 點擊 **Verify** 確認連線成功
4. 開啟 **Use webhook**

### 5. 加入群組

將 bot 加入 LINE 群組，之後群組中的中文和印尼語訊息就會自動翻譯。

> **注意**：LINE 群組限制一次只能有一個 bot。如果群組內已有其他 bot，需先將其移除，才能加入此翻譯 bot。

## CI/CD

專案包含 GitHub Actions workflow（`.github/workflows/deploy-worker.yml`），可在 push 到 master 時自動部署。目前已停用自動觸發，僅保留手動觸發（workflow_dispatch）。

如需啟用自動部署：
1. 在 GitHub repo 設定 secret：`CLOUDFLARE_API_TOKEN`
2. 取消 workflow 檔案中 `push` trigger 的註解

## 開發指令

```bash
# 部署（清除快取重新建置）
rm -rf python_modules .venv-workers && uv run --group workers pywrangler deploy

# 即時查看 Worker 日誌
npx wrangler tail

# 查看已設定的 secrets
npx wrangler secret list
```

## 設定說明

主要設定在 `src/constants.py`：

| 設定 | 預設值 | 說明 |
|------|--------|------|
| `GEMINI_MODEL` | `gemini-2.5-flash-lite` | Gemini 模型名稱 |
| `MAX_CONTEXT_MESSAGES` | `20` | 每個群組保留的最大歷史訊息數 |

## 技術細節

- **零外部依賴**：不使用 line-bot-sdk 或 httpx，直接用 `workers.fetch`（Cloudflare Workers 內建）和 Python 標準庫（hmac, hashlib, json）實作所有 API 呼叫。這是因為 Cloudflare Workers Python 環境（Pyodide/WebAssembly）對外部套件有 3MB 大小限制。
- **Cloudflare KV**：每個群組的訊息歷史存在一個 KV key 中（`group_messages:{groupId}`），JSON 格式，最多 20 則訊息。
- **Reply Message**：使用 LINE 的 reply message API（免費），不會觸發新的 webhook 事件，因此不需要過濾 bot 自己的訊息。
