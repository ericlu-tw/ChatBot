# 使用說明

本文件補充 `README.md`，詳細說明如何在 Windows (PowerShell) 環境下使用此桌面聊天程式，並與 OpenRouter 模型互動。

## 目錄
- [環境準備](#環境準備)
- [安裝依賴](#安裝依賴)
- [啟動本地 Echo 測試](#啟動本地-echo-測試)
- [與 OpenRouter 互動](#與-openrouter-互動)
  - [設定 API Key](#設定-api-key)
  - [GUI 內輸入金鑰](#gui-內輸入金鑰)
  - [常見錯誤與處理](#常見錯誤與處理)
- [流式輸出功能](#流式輸出功能)
- [對話管理功能](#對話管理功能)
- [重試與 Rate Limit 機制](#重試與-rate-limit-機制)
- [切換 / 擴充模型 Provider](#切換--擴充模型-provider)
- [加入自訂系統提示](#加入自訂系統提示)
- [安全注意事項](#安全注意事項)
- [常見問答](#常見問答)

## 環境準備
確認已安裝 Python 3.10+ (你目前為 3.13)。

```powershell
python --version
```

## 安裝依賴
建議使用虛擬環境 (可選)；若你已用 `--user` 方式安裝也可直接跳過。

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

(或直接安裝核心套件)
```powershell
pip install PyQt5 requests openai==0.28.0
```

## 啟動本地 Echo 測試
不連外部 API：
```powershell
python main.py
```
輸入訊息，模型區會以 `(echo)` 回傳最後一句話。

## 與 OpenRouter 互動
使用 `run_openrouter.py` 會載入 `OpenRouterHTTPProvider`。

### 設定 API Key
不要把金鑰寫進程式碼；使用環境變數：
```powershell
$env:OPENROUTER_API_KEY = 'sk-or-xxxxxxxxxxxxxxxx'
python run_openrouter.py
```

### GUI 內輸入金鑰
若未事先設環境變數，可在視窗底部按「設定 API Key」輸入；金鑰僅存在執行期記憶體，不會被自動儲存。

### 常見錯誤與處理
| 現象 | 原因 | 處理 |
|------|------|------|
| `[缺少 OPENROUTER_API_KEY...]` | 尚未設定金鑰 | 設置環境變數或按按鈕輸入 |
| `[HTTP 401]` | 金鑰無效 / 過期 | 重新複製官方金鑰 |
| `[HTTP 429]` 或顯示 rate limit 文字 | 速率限制 | 程式會自動退避重試；可換付費或預留 key |
| `[網路錯誤]` | 無法連線 / 代理 | 檢查網路、公司防火牆、嘗試 `curl https://openrouter.ai/api/v1/models` |
| `[格式異常] {...}` | 回傳格式異常 | 回報原始 JSON 以利除錯 |

## 流式輸出功能

### 功能說明
程式現在支援 **Server-Sent Events (SSE)** 流式輸出，讓模型回應即時顯示，提升用戶體驗。

### 如何使用
1. **開啟流式輸出**：在視窗頂部勾選「流式輸出」選項框（預設已啟用）
2. **發送訊息**：正常輸入問題並發送
3. **即時顯示**：模型回應會逐字即時顯示，而非等待完整回應後一次性顯示

### 流式 vs 完整模式
| 模式 | 特點 | 適用場景 |
|------|------|----------|
| **流式輸出** | 逐字顯示，體驗更流暢 | 長篇回應、即時對話 |
| **完整輸出** | 等待完整回應後顯示 | 短回應、穩定網路環境 |

### 技術原理
- 使用 OpenRouter API 的 `stream=true` 參數
- 解析 Server-Sent Events 格式的增量回應
- 透過 Qt 信號/槽機制在 UI 執行緒中更新顯示
- 支援錯誤重試和網路異常處理

### 注意事項
- 流式輸出需要穩定的網路連線
- 某些模型可能不支援流式輸出（會自動降級為完整模式）
- 可隨時切換模式，無需重啟程式

## 對話管理功能

### 儲存對話
1. 點擊聊天視窗右側的「儲存對話」按鈕
2. 選擇儲存格式：
   - **JSON 格式**: 包含完整元資料，可重新載入到程式中
   - **Markdown 格式**: 美觀的文檔格式，適合分享和閱讀
   - **純文字格式**: 最簡單的備份格式，任何文字編輯器都能開啟
3. 選擇儲存位置和檔案名稱

### 載入對話
1. 點擊狀態列的「載入對話」按鈕
2. 選擇之前儲存的 JSON 格式對話檔案
3. 確認是否要覆蓋當前對話內容
4. 程式會自動恢復完整的對話歷史

### 檔案格式範例

#### JSON 格式
```json
{
  "timestamp": "2025-08-27T14:30:00.000Z",
  "model": "deepseek/deepseek-r1:free",
  "messages": [
    {
      "role": "user",
      "content": "你好"
    },
    {
      "role": "assistant", 
      "content": "你好！有什麼可以幫助您的嗎？"
    }
  ],
  "metadata": {
    "total_messages": 2,
    "user_messages": 1,
    "assistant_messages": 1
  }
}
```

#### Markdown 格式
```markdown
# 聊天對話記錄

**儲存時間**: 2025-08-27 14:30:00
**使用模型**: deepseek/deepseek-r1:free
**訊息總數**: 2

---

## 👤 使用者 (#1)

你好

---

## 🤖 模型 (#2)

你好！有什麼可以幫助您的嗎？

---
```

### 使用技巧
- 定期備份重要對話，避免意外遺失
- 使用 JSON 格式進行長期保存，方便日後載入
- 使用 Markdown 格式分享對話給他人
- 檔案名稱會自動加入時間戳，方便管理

## 重試與 Rate Limit 機制
`chat_window.py` 中背景執行使用 `_GenWorker`：
- 偵測回覆文字是否包含 `429` / `rate limit` 等關鍵字
- 預設最多 3 次：延遲 2s, 4s, 8s (指數退避)
- 期間會更新狀態列顯示下一次重試倒數

可在 `_GenWorker` 建構子調整：
```python
_GenWorker(self.provider, list(self.messages), max_retries=5, backoff=1.5)
```

## 切換 / 擴充模型 Provider
目前已包含：
- `EchoProvider`：本地回音
- `RESTProvider`：自定 REST endpoint（需回傳 JSON）
- `OpenRouterProvider`：透過 openai==0.28 客戶端
- `OpenRouterHTTPProvider`：使用 requests 直接呼叫 (推薦)

自訂 Provider 範例：
```python
from app.model_provider import BaseProvider

class UpperProvider(BaseProvider):
    def generate(self, messages):
        last = next((m for m in reversed(messages) if m['role']=='user'), {'content':''})
        return last['content'].upper()
```
啟動：
```python
from app.chat_window import run
from upper_provider import UpperProvider
run(UpperProvider())
```

## 加入自訂系統提示
`run_openrouter.py` 可改：
```python
from app.chat_window import run
from app.model_provider import OpenRouterHTTPProvider
run(OpenRouterHTTPProvider(system_prompt="你是一個精簡中文助理"))
```
或在 GUI 啟動後第一條手動插入：
```python
window.append_message('system', '你是一個精簡中文助理')
```

## 安全注意事項
- 不要將 `sk-or-...` 金鑰提交到版本控制 (Git)；可將金鑰寫入 `.env`（目前程式未自動載入 .env，若需要可自行擴充）。
- 若要紀錄聊天歷史，請先確認是否含敏感資訊再保存。
- 公開釋出時可加入：遮罩金鑰、最少權限、請求日誌脫敏。

## 常見問答
Q: 為何 GUI 有時卡一秒？
A: 第一次載入 PyQt5 或網路請求等待。背景執行已避免長時間阻塞。

Q: 如何匯出對話？
A: 目前未內建。可在 `ChatWindow` 加一個「匯出」按鈕：將 `self.messages` 寫入 JSON。

Q: 想要流式輸出 (字逐步顯示)？
A: 需改 Provider 支援 SSE/WebSocket 或 OpenRouter 若提供 streaming endpoint；再在 `_GenWorker` 透過訊號逐段 append。

Q: Windows 打包成 EXE？
A: 可用 `pyinstaller --noconsole -F main.py`；若要支援 OpenRouter 建議也把 `run_openrouter.py` 打包。

---
若需要我直接幫你加：流式輸出、聊天匯出、模型下拉選單，請再提出。
