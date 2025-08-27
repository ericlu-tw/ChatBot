# 模型聊天桌面窗口 (PyQt5)

一個功能豐富的 Windows 桌面聊天窗口，支援本地或遠端模型，具備流式輸出和對話管理功能。

## ✨ 主要功能
- 💬 聊天訊息顯示 (使用者 / 模型)
- ⚡ 流式輸出 (Server-Sent Events)
- 🎯 智慧模型切換與自動儲存偏好
- 💾 對話保存/匯出 (JSON、Markdown、TXT)
- 📥 對話載入與恢復
- ⌨️ Enter 快速送出、Shift+Enter 換行
- 🗑️ 清除對話
- 🔧 可替換模型供應器 (本地函式、REST API 等)
- 🔄 自動重試與速率限制處理

## 結構
```
requirements.txt   依賴
main.py            入口
app/
  chat_window.py   GUI 主程式
  model_provider.py 模型供應器抽象與示例
```

## 🚀 快速開始

### 安裝依賴
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 啟動程式
```powershell
# 方法 1: 使用啟動腳本（推薦）
.\start_chat.ps1

# 方法 2: 手動設定環境變數
$env:QT_QPA_PLATFORM_PLUGIN_PATH = ".\\.venv\\Lib\\site-packages\\PyQt5\\Qt5\\plugins"
python run_openrouter.py

# 方法 3: 本地測試（不連接外部 API）
python main.py
```

## 💾 對話管理功能

### 儲存對話
- 點擊「儲存對話」按鈕
- 選擇格式：JSON、Markdown 或純文字
- 自動加入時間戳和模型資訊

### 載入對話
- 點擊「載入對話」按鈕
- 選擇之前儲存的 JSON 格式對話檔案
- 自動恢復完整對話歷史

### 支援格式
| 格式 | 用途 | 特點 |
|------|------|------|
| **JSON** | 程式間交換、備份 | 包含完整元資料，可重新載入 |
| **Markdown** | 文檔分享、閱讀 | 格式化顯示，易於閱讀 |
| **TXT** | 簡單備份、列印 | 純文字，相容性最佳 |

## 自訂模型
在 `model_provider.py` 新增自己的 Provider，實作 `generate(messages:list[dict]) -> str`。然後：
```python
from app.chat_window import run
from app.model_provider import BaseProvider

class MyProvider(BaseProvider):
    def generate(self, messages):
        last = [m for m in messages if m['role']=='user'][-1]['content']
        return last.upper()

if __name__ == '__main__':
    run(MyProvider())
```

## 與 VS Code 中的模型整合
若你在 VS Code 啟動了一個本地模型 HTTP 推論服務（例如 http://127.0.0.1:8000/chat ），假設它接受 JSON：`{"messages": [...]}`，回傳 `{"reply": "..."}`，可使用：
```python
from app.chat_window import run
from app.model_provider import RESTProvider

if __name__ == '__main__':
    run(RESTProvider("http://127.0.0.1:8000/chat"))
```

如果需要授權，傳入 `api_key`：
```python
run(RESTProvider("http://127.0.0.1:8000/chat", api_key="YOUR_KEY"))
```

## 後續可加強
- ~~流式輸出 (Server-Sent Events / WebSocket)~~ ✅ 已完成
- ~~對話保存/匯出~~ ✅ 已完成
- 系統提示設定
- Token / 花費統計
- ~~多模型切換下拉選單~~ ✅ 已完成
- 對話搜索與篩選
- 主題與外觀設定
- 插件系統

歡迎擴充！
