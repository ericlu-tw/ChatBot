import sys
from PyQt5 import QtWidgets, QtGui, QtCore
import html
from typing import List, Dict
from .model_provider import EchoProvider, BaseProvider
import re, time, json, os
from functools import partial
from datetime import datetime

class _GenWorkerSignals(QtCore.QObject):
    progress = QtCore.pyqtSignal(str)  # status text
    finished = QtCore.pyqtSignal(str)  # final reply
    streaming = QtCore.pyqtSignal(str)  # streaming content chunk

class _GenWorker(QtCore.QRunnable):
    def __init__(self, provider: BaseProvider, messages: list[dict], max_retries=3, backoff=2.0, use_stream=True):
        super().__init__()
        self.provider = provider
        self.messages = messages
        self.max_retries = max_retries
        self.backoff = backoff
        self.use_stream = use_stream
        self.signals = _GenWorkerSignals()

    def run(self):  # executes in thread pool
        patterns = [re.compile(p, re.I) for p in [r"429", r"rate[- ]?limit", r"temporarily rate"]]
        attempt = 0
        while True:
            attempt += 1
            try:
                if self.use_stream and hasattr(self.provider, 'generate_stream'):
                    # 使用流式生成
                    full_response = ""
                    for chunk in self.provider.generate_stream(self.messages):
                        if chunk:
                            full_response += chunk
                            self.signals.streaming.emit(chunk)
                    reply = full_response
                else:
                    # 使用傳統生成
                    reply = self.provider.generate(self.messages)
            except Exception as e:
                reply = f"[錯誤] {e}"
            # 判斷是否需重試
            if attempt < self.max_retries:
                text_for_check = (reply or "")[:400]
                if any(p.search(text_for_check) for p in patterns):
                    wait = self.backoff * (2 ** (attempt - 1))
                    self.signals.progress.emit(f"受限，{wait:.1f}s 後自動重試 (第{attempt}/{self.max_retries}次)")
                    time.sleep(wait)
                    continue
            self.signals.finished.emit(reply)
            break

FREE_MODELS_FALLBACK = [
    "deepseek/deepseek-r1:free",
    "deepseek/deepseek-r1-distill-qwen-14b:free",
    "deepseek/deepseek-r1-distill-llama-70b:free",
    "deepseek/deepseek-v3:free",
    "nousresearch/deephermes-3-llama-3-8b-preview:free",
    "reka/reka-flash:free",
]

class _ModelFetchSignals(QtCore.QObject):
    loaded = QtCore.pyqtSignal(list, str)  # (models, statusText)

class _ModelFetchWorker(QtCore.QRunnable):
    def __init__(self, api_key: str | None):
        super().__init__()
        self.api_key = api_key
        self.signals = _ModelFetchSignals()
    def run(self):
        import json
        try:
            import requests
            headers = {"Accept":"application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            resp = requests.get("https://openrouter.ai/api/v1/models", headers=headers, timeout=25)
            if resp.status_code != 200:
                self.signals.loaded.emit(FREE_MODELS_FALLBACK, f"模型列表 HTTP {resp.status_code}，使用預設")
                return
            data = resp.json()
            models = []
            for item in data.get("data", []):
                mid = item.get("id") or ""
                if ":free" in mid:
                    models.append(mid)
            if not models:
                models = FREE_MODELS_FALLBACK
                self.signals.loaded.emit(models, "遠端無回傳 free 模型，使用預設")
            else:
                self.signals.loaded.emit(sorted(set(models)), "已載入遠端模型")
        except Exception as e:
            self.signals.loaded.emit(FREE_MODELS_FALLBACK, f"載入失敗: {e} 使用預設")

class ChatWindow(QtWidgets.QWidget):
    def __init__(self, provider: BaseProvider | None = None, on_model_change_callback: callable = None):
        super().__init__()
        self.provider = provider or EchoProvider()
        self.on_model_change_callback = on_model_change_callback
        self.setWindowTitle("模型聊天窗口")
        self.resize(640, 520)
        self.messages: List[Dict] = []
        self.current_streaming_message = ""
        self.streaming_enabled = True  # 移到 _build_ui 之前
        self._build_ui()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)

        # Top bar for model selection (if provider 支援 model 屬性)
        top_bar = QtWidgets.QHBoxLayout()
        if hasattr(self.provider, 'model'):
            top_bar.addWidget(QtWidgets.QLabel("模型:"))
            self.model_combo = QtWidgets.QComboBox()
            for m in FREE_MODELS_FALLBACK:
                self.model_combo.addItem(m)
            self.model_combo.currentTextChanged.connect(self._on_model_changed)
            top_bar.addWidget(self.model_combo, 1)
            self.refresh_models_btn = QtWidgets.QPushButton("刷新模型")
            self.refresh_models_btn.clicked.connect(self._refresh_models)
            top_bar.addWidget(self.refresh_models_btn)
        else:
            self.model_combo = None
            self.refresh_models_btn = None
            
        # 流式輸出開關
        self.stream_checkbox = QtWidgets.QCheckBox("流式輸出")
        self.stream_checkbox.setChecked(self.streaming_enabled)
        self.stream_checkbox.toggled.connect(self._on_stream_toggled)
        top_bar.addWidget(self.stream_checkbox)
        
        top_bar.addStretch(1)
        layout.addLayout(top_bar)

        # Conversation view
        self.chat_view = QtWidgets.QTextEdit(self)
        self.chat_view.setReadOnly(True)
        self.chat_view.setStyleSheet("QTextEdit { font-family: Consolas, 'Microsoft YaHei UI'; font-size: 13px; }")

        # Input area
        input_layout = QtWidgets.QHBoxLayout()
        self.input_box = QtWidgets.QTextEdit(self)
        self.input_box.setFixedHeight(90)
        self.input_box.installEventFilter(self)
        self.send_btn = QtWidgets.QPushButton("發送", self)
        self.send_btn.clicked.connect(self.on_send)

        self.clear_btn = QtWidgets.QPushButton("清除", self)
        self.clear_btn.clicked.connect(self.clear_chat)

        self.save_btn = QtWidgets.QPushButton("儲存對話", self)
        self.save_btn.clicked.connect(self.save_conversation)

        input_layout.addWidget(self.input_box, 1)
        side_layout = QtWidgets.QVBoxLayout()
        side_layout.addWidget(self.send_btn)
        side_layout.addWidget(self.clear_btn)
        side_layout.addWidget(self.save_btn)
        side_layout.addStretch(1)
        input_layout.addLayout(side_layout)

        # Status bar + optional api key button
        self.status = QtWidgets.QLabel("準備就緒")
        status_layout = QtWidgets.QHBoxLayout()
        status_layout.addWidget(self.status, 1)
        
        # 新增載入對話按鈕
        self.load_btn = QtWidgets.QPushButton("載入對話")
        self.load_btn.clicked.connect(self.load_conversation)
        status_layout.addWidget(self.load_btn, 0)
        
        # 若 provider 有 api_key 屬性，提供設定按鈕
        if hasattr(self.provider, 'api_key'):
            self.api_btn = QtWidgets.QPushButton("設定 API Key")
            self.api_btn.clicked.connect(self._set_api_key_dialog)
            status_layout.addWidget(self.api_btn, 0)
        else:
            self.api_btn = None

        layout.addWidget(self.chat_view, 5)
        layout.addLayout(input_layout, 0)
        layout.addLayout(status_layout, 0)
        # 初始後嘗試載入最新 free 模型
        if self.model_combo is not None:
            QtCore.QTimer.singleShot(100, self._refresh_models)

    def append_message(self, role: str, content: str):
        self.messages.append({"role": role, "content": content})
        color = {"user": "#004080", "assistant": "#202020", "system": "#800000"}.get(role, "#202020")
        prefix = {"user": "你", "assistant": "模型", "system": "系統"}.get(role, role)
        safe = html.escape(content).replace('\n', '<br/>')
        self.chat_view.append(f"<p style='margin:4px 0;'><b style='color:{color};'>{prefix}:</b> {safe}</p>")
        self.chat_view.verticalScrollBar().setValue(self.chat_view.verticalScrollBar().maximum())

    def on_send(self):
        text = self.input_box.toPlainText().strip()
        if not text:
            return
        self.input_box.clear()
        self.append_message('user', text)
        self.status.setText("生成中…")
        
        # 為流式輸出準備佔位符
        if self.streaming_enabled:
            self.current_streaming_message = ""
            self._start_streaming_message()
        
        QtCore.QTimer.singleShot(10, self._call_model_async)

    def _call_model_async(self):
        # 建立背景工作，避免 GUI 卡住並支持重試
        worker = _GenWorker(self.provider, list(self.messages), use_stream=self.streaming_enabled)
        worker.signals.progress.connect(lambda txt: self.status.setText(txt))
        worker.signals.finished.connect(self._on_model_reply)
        if self.streaming_enabled:
            worker.signals.streaming.connect(self._on_streaming_chunk)
        QtCore.QThreadPool.globalInstance().start(worker)

    def _start_streaming_message(self):
        """開始新的流式訊息"""
        color = "#202020"
        prefix = "模型"
        # 添加一個佔位符段落，稍後會更新
        self.chat_view.append(f"<p style='margin:4px 0;' id='streaming-message'><b style='color:{color};'>{prefix}:</b> <span id='streaming-content'></span></p>")
        self.chat_view.verticalScrollBar().setValue(self.chat_view.verticalScrollBar().maximum())

    def _on_streaming_chunk(self, chunk: str):
        """處理流式輸出的每個片段"""
        import html
        self.current_streaming_message += chunk
        # 更新顯示，需要重新繪制最後一條消息
        self._update_streaming_display()

    def _update_streaming_display(self):
        """更新流式顯示的內容"""
        import html
        # 獲取當前文檔內容
        document = self.chat_view.document()
        cursor = QtGui.QTextCursor(document)
        cursor.movePosition(QtGui.QTextCursor.End)
        
        # 移動到最後一個段落的開始
        cursor.movePosition(QtGui.QTextCursor.StartOfBlock)
        cursor.movePosition(QtGui.QTextCursor.EndOfBlock, QtGui.QTextCursor.KeepAnchor)
        
        # 重新構建最後一條訊息
        color = "#202020"
        prefix = "模型"
        safe_content = html.escape(self.current_streaming_message).replace('\n', '<br/>')
        new_html = f"<p style='margin:4px 0;'><b style='color:{color};'>{prefix}:</b> {safe_content}</p>"
        
        cursor.removeSelectedText()
        cursor.insertHtml(new_html)
        
        # 滾動到底部
        self.chat_view.verticalScrollBar().setValue(self.chat_view.verticalScrollBar().maximum())

    def _on_model_reply(self, reply: str):
        if self.streaming_enabled:
            # 流式模式下，最終確認訊息已完成
            self.messages.append({"role": "assistant", "content": self.current_streaming_message or reply})
        else:
            # 非流式模式，正常添加訊息
            self.append_message('assistant', reply)
        self.status.setText("完成")

    def _on_stream_toggled(self, checked: bool):
        """流式輸出開關切換"""
        self.streaming_enabled = checked
        mode_text = "流式" if checked else "完整"
        self.status.setText(f"已切換到{mode_text}輸出模式")

    # -------- Model selection ---------
    def _on_model_changed(self, model_id: str):
        if hasattr(self.provider, 'model'):
            setattr(self.provider, 'model', model_id)
            self.status.setText(f"已切換模型: {model_id}")
            if self.on_model_change_callback:
                try:
                    self.on_model_change_callback(model_id)
                except Exception as e:
                    print(f"儲存模型時發生錯誤: {e}")
                    self.status.setText(f"模型已切換，但儲存失敗")

    def _refresh_models(self):
        if self.refresh_models_btn:
            self.refresh_models_btn.setEnabled(False)
        worker = _ModelFetchWorker(getattr(self.provider, 'api_key', None))
        worker.signals.loaded.connect(self._on_models_loaded)
        QtCore.QThreadPool.globalInstance().start(worker)

    def _on_models_loaded(self, models: list, status: str):
        if self.model_combo:
            current = self.model_combo.currentText()
            self.model_combo.blockSignals(True)
            self.model_combo.clear()
            for m in models:
                self.model_combo.addItem(m)
            # restore selection if present, else fall back to first and sync provider
            index = self.model_combo.findText(current)
            if index >= 0:
                self.model_combo.setCurrentIndex(index)
            else:
                if models:
                    self.model_combo.setCurrentIndex(0)
                    if hasattr(self.provider, 'model'):
                        setattr(self.provider, 'model', models[0])
                        status += f" | 已切換模型 -> {models[0]}"
            self.model_combo.blockSignals(False)
        if self.refresh_models_btn:
            self.refresh_models_btn.setEnabled(True)
        self.status.setText(status)

    def clear_chat(self):
        self.messages.clear()
        self.chat_view.clear()
        self.status.setText("已清除")

    def eventFilter(self, obj, event):
        if obj is self.input_box and event.type() == QtCore.QEvent.KeyPress:
            if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter) and (event.modifiers() & QtCore.Qt.ShiftModifier) == 0:
                self.on_send()
                return True
        return super().eventFilter(obj, event)

    def _set_api_key_dialog(self):
        text, ok = QtWidgets.QInputDialog.getText(self, "設定 API Key", "輸入 OpenRouter API Key:")
        if ok and text.strip():
            # 動態更新 provider 的 api_key 屬性（若存在）
            if hasattr(self.provider, 'api_key'):
                setattr(self.provider, 'api_key', text.strip())
                self.status.setText("API Key 已設定")
            else:
                self.status.setText("當前模型不支援 API Key")

    def save_conversation(self):
        """儲存對話"""
        if not self.messages:
            QtWidgets.QMessageBox.information(self, "提示", "沒有對話內容可以儲存")
            return
            
        # 選擇儲存格式
        format_dialog = QtWidgets.QDialog(self)
        format_dialog.setWindowTitle("選擇儲存格式")
        format_dialog.resize(300, 200)
        
        layout = QtWidgets.QVBoxLayout(format_dialog)
        layout.addWidget(QtWidgets.QLabel("請選擇要儲存的格式："))
        
        json_btn = QtWidgets.QPushButton("JSON 格式 (.json)")
        markdown_btn = QtWidgets.QPushButton("Markdown 格式 (.md)")
        txt_btn = QtWidgets.QPushButton("純文字格式 (.txt)")
        cancel_btn = QtWidgets.QPushButton("取消")
        
        layout.addWidget(json_btn)
        layout.addWidget(markdown_btn)
        layout.addWidget(txt_btn)
        layout.addWidget(cancel_btn)
        
        selected_format = None
        
        def select_format(format_type):
            nonlocal selected_format
            selected_format = format_type
            format_dialog.accept()
            
        json_btn.clicked.connect(lambda: select_format('json'))
        markdown_btn.clicked.connect(lambda: select_format('markdown'))
        txt_btn.clicked.connect(lambda: select_format('txt'))
        cancel_btn.clicked.connect(format_dialog.reject)
        
        if format_dialog.exec_() != QtWidgets.QDialog.Accepted:
            return
            
        # 獲取儲存路徑
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_filename = f"chat_conversation_{timestamp}"
        
        if selected_format == 'json':
            filename, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "儲存對話", f"{default_filename}.json", "JSON files (*.json)")
            if filename:
                self._save_as_json(filename)
        elif selected_format == 'markdown':
            filename, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "儲存對話", f"{default_filename}.md", "Markdown files (*.md)")
            if filename:
                self._save_as_markdown(filename)
        elif selected_format == 'txt':
            filename, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "儲存對話", f"{default_filename}.txt", "Text files (*.txt)")
            if filename:
                self._save_as_txt(filename)

    def _save_as_json(self, filename: str):
        """儲存為 JSON 格式"""
        try:
            conversation_data = {
                "timestamp": datetime.now().isoformat(),
                "model": getattr(self.provider, 'model', 'unknown'),
                "messages": self.messages,
                "metadata": {
                    "total_messages": len(self.messages),
                    "user_messages": len([m for m in self.messages if m.get('role') == 'user']),
                    "assistant_messages": len([m for m in self.messages if m.get('role') == 'assistant'])
                }
            }
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(conversation_data, f, ensure_ascii=False, indent=2)
            self.status.setText(f"對話已儲存為 JSON: {os.path.basename(filename)}")
            QtWidgets.QMessageBox.information(self, "成功", f"對話已成功儲存至:\n{filename}")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "錯誤", f"儲存失敗:\n{str(e)}")

    def _save_as_markdown(self, filename: str):
        """儲存為 Markdown 格式"""
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(f"# 聊天對話記錄\n\n")
                f.write(f"**儲存時間**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                f.write(f"**使用模型**: {getattr(self.provider, 'model', 'unknown')}\n\n")
                f.write(f"**訊息總數**: {len(self.messages)}\n\n")
                f.write("---\n\n")
                
                for i, message in enumerate(self.messages, 1):
                    role = message.get('role', 'unknown')
                    content = message.get('content', '')
                    
                    if role == 'user':
                        f.write(f"## 👤 使用者 (#{i})\n\n")
                    elif role == 'assistant':
                        f.write(f"## 🤖 模型 (#{i})\n\n")
                    else:
                        f.write(f"## 📝 {role.title()} (#{i})\n\n")
                    
                    f.write(f"{content}\n\n")
                    f.write("---\n\n")
            
            self.status.setText(f"對話已儲存為 Markdown: {os.path.basename(filename)}")
            QtWidgets.QMessageBox.information(self, "成功", f"對話已成功儲存至:\n{filename}")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "錯誤", f"儲存失敗:\n{str(e)}")

    def _save_as_txt(self, filename: str):
        """儲存為純文字格式"""
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write("="*50 + "\n")
                f.write("聊天對話記錄\n")
                f.write("="*50 + "\n")
                f.write(f"儲存時間: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"使用模型: {getattr(self.provider, 'model', 'unknown')}\n")
                f.write(f"訊息總數: {len(self.messages)}\n")
                f.write("="*50 + "\n\n")
                
                for i, message in enumerate(self.messages, 1):
                    role = message.get('role', 'unknown')
                    content = message.get('content', '')
                    
                    if role == 'user':
                        f.write(f"[#{i:03d}] 👤 使用者:\n")
                    elif role == 'assistant':
                        f.write(f"[#{i:03d}] 🤖 模型:\n")
                    else:
                        f.write(f"[#{i:03d}] 📝 {role.title()}:\n")
                    
                    f.write(f"{content}\n")
                    f.write("-"*30 + "\n\n")
            
            self.status.setText(f"對話已儲存為文字檔: {os.path.basename(filename)}")
            QtWidgets.QMessageBox.information(self, "成功", f"對話已成功儲存至:\n{filename}")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "錯誤", f"儲存失敗:\n{str(e)}")

    def load_conversation(self):
        """載入對話"""
        filename, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "載入對話", "", "JSON files (*.json);;All files (*.*)")
        
        if not filename:
            return
            
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # 驗證資料格式
            if not isinstance(data, dict) or 'messages' not in data:
                QtWidgets.QMessageBox.warning(self, "警告", "檔案格式不正確，無法載入")
                return
            
            # 詢問是否要清除當前對話
            if self.messages:
                reply = QtWidgets.QMessageBox.question(
                    self, "確認", "載入新對話將清除當前對話內容，是否繼續？",
                    QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
                if reply != QtWidgets.QMessageBox.Yes:
                    return
            
            # 載入對話
            self.clear_chat()
            self.messages = data['messages']
            
            # 重新顯示所有訊息
            for message in self.messages:
                role = message.get('role', 'unknown')
                content = message.get('content', '')
                color = {"user": "#004080", "assistant": "#202020", "system": "#800000"}.get(role, "#202020")
                prefix = {"user": "你", "assistant": "模型", "system": "系統"}.get(role, role)
                safe = html.escape(content).replace('\n', '<br/>')
                self.chat_view.append(f"<p style='margin:4px 0;'><b style='color:{color};'>{prefix}:</b> {safe}</p>")
            
            # 更新狀態
            model_info = data.get('model', 'unknown')
            message_count = len(self.messages)
            self.status.setText(f"已載入對話 ({message_count} 則訊息，模型: {model_info})")
            
            QtWidgets.QMessageBox.information(self, "成功", f"已成功載入 {message_count} 則對話訊息")
            
        except json.JSONDecodeError:
            QtWidgets.QMessageBox.critical(self, "錯誤", "檔案不是有效的 JSON 格式")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "錯誤", f"載入失敗:\n{str(e)}")


def run(provider: BaseProvider | None = None, on_model_change_callback: callable = None):
    app = QtWidgets.QApplication(sys.argv)
    win = ChatWindow(provider, on_model_change_callback=on_model_change_callback)
    win.show()
    sys.exit(app.exec_())

if __name__ == '__main__':
    run()
