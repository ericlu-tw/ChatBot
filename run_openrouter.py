import os
import re
import requests
import json
import sys
from datetime import datetime, timedelta

# 簡化的編碼設置
def setup_console_encoding():
    """設置控制台編碼"""
    try:
        if sys.platform == "win32":
            # 設置環境變數
            os.environ['PYTHONIOENCODING'] = 'utf-8'
            # 嘗試設置控制台代碼頁
            try:
                os.system('chcp 65001 >nul 2>&1')
            except:
                pass
    except Exception:
        pass

def safe_print(message):
    """安全的列印函數，確保編碼正確"""
    try:
        # 直接使用 print，讓系統處理編碼
        print(message)
    except Exception:
        # 如果失敗，使用 ASCII 替代
        try:
            ascii_msg = message.encode('ascii', 'replace').decode('ascii')
            print(ascii_msg)
        except:
            print("Message encoding error")

# 設置編碼
setup_console_encoding()

# 添加 Qt 環境變數設置，解決插件問題
def setup_qt_environment():
    """設置 Qt 環境變數"""
    try:
        if sys.platform == "win32":
            # 獲取當前 Python 路徑
            python_path = sys.executable
            venv_path = os.path.dirname(python_path)
            
            # 可能的 Qt 插件路徑列表
            possible_paths = [
                # PyQt5 路徑
                os.path.join(venv_path, "Lib", "site-packages", "PyQt5", "Qt5", "plugins"),
                os.path.join(venv_path, "Lib", "site-packages", "PyQt5", "Qt", "plugins"),
                # PyQt6 路徑
                os.path.join(venv_path, "Lib", "site-packages", "PyQt6", "Qt6", "plugins"),
                os.path.join(venv_path, "Lib", "site-packages", "PyQt6", "Qt", "plugins"),
                # PySide2 路徑
                os.path.join(venv_path, "Lib", "site-packages", "PySide2", "plugins"),
                # PySide6 路徑
                os.path.join(venv_path, "Lib", "site-packages", "PySide6", "plugins"),
            ]
            
            # 檢查哪個路徑存在並包含 platforms 目錄
            qt_plugin_path = None
            for path in possible_paths:
                platforms_path = os.path.join(path, "platforms")
                if os.path.exists(platforms_path):
                    # 檢查是否有 qwindows.dll
                    windows_dll = os.path.join(platforms_path, "qwindows.dll")
                    if os.path.exists(windows_dll):
                        qt_plugin_path = path
                        break
            
            if qt_plugin_path:
                os.environ['QT_PLUGIN_PATH'] = qt_plugin_path
                safe_print(f"設置 Qt 插件路徑: {qt_plugin_path}")
            else:
                safe_print("警告: 找不到 Qt 插件路徑")
                # 列出找到的路徑供調試
                for path in possible_paths:
                    if os.path.exists(path):
                        safe_print(f"找到路徑但無 platforms: {path}")
                
                # 嘗試自動檢測已安裝的 Qt 包
                try:
                    import PyQt5
                    qt5_path = os.path.dirname(PyQt5.__file__)
                    qt5_plugins = os.path.join(qt5_path, "Qt5", "plugins")
                    if os.path.exists(qt5_plugins):
                        os.environ['QT_PLUGIN_PATH'] = qt5_plugins
                        safe_print(f"使用 PyQt5 路徑: {qt5_plugins}")
                except ImportError:
                    try:
                        import PyQt6
                        qt6_path = os.path.dirname(PyQt6.__file__)
                        qt6_plugins = os.path.join(qt6_path, "Qt6", "plugins")
                        if os.path.exists(qt6_plugins):
                            os.environ['QT_PLUGIN_PATH'] = qt6_plugins
                            safe_print(f"使用 PyQt6 路徑: {qt6_plugins}")
                    except ImportError:
                        safe_print("未找到 PyQt5 或 PyQt6")
                        
    except Exception as e:
        safe_print(f"設置 Qt 環境時出現警告: {e}")

# 在導入 Qt 相關模組前設置環境
setup_qt_environment()

from app.chat_window import run
from app.model_provider import OpenRouterHTTPProvider

# 建議將金鑰放在環境變數而非硬編碼
# 在 PowerShell 中可先執行：（請替換你的金鑰）
# $env:OPENROUTER_API_KEY = 'sk-or-...'


def get_openrouter_api_key():
    """獲取 OpenRouter API 金鑰"""
    return os.getenv('OPENROUTER_API_KEY')


def verify_api_key(api_key):
    """驗證 API 金鑰是否有效"""
    if not api_key or not api_key.startswith('sk-or-'):
        return False

    try:
        headers = {
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json'
        }
        response = requests.get("https://openrouter.ai/api/v1/models", headers=headers, timeout=10)
        return response.status_code == 200
    except:
        return False


def get_openrouter_free_models():
    """從 OpenRouter API 獲取免費模型列表"""
    api_key = get_openrouter_api_key()
    headers = {}

    if api_key:
        headers['Authorization'] = f'Bearer {api_key}'

    try:
        response = requests.get("https://openrouter.ai/api/v1/models", headers=headers)
        if response.status_code == 200:
            models_data = response.json()
            # 篩選免費模型（pricing.prompt 為 0 或包含 "free" 關鍵字）
            free_models = []
            for model in models_data.get('data', []):
                pricing = model.get('pricing', {})
                prompt_price = float(pricing.get('prompt', 1))
                completion_price = float(pricing.get('completion', 1))

                # 判斷是否為免費模型
                if (prompt_price == 0 and completion_price == 0) or 'free' in model.get('id', '').lower():
                    free_models.append({
                        'id': model.get('id'),
                        'name': model.get('name', model.get('id')),
                        'description': model.get('description', ''),
                        'context_length': model.get('context_length', 0)
                    })

            return free_models
    except Exception as e:
        safe_print(f"獲取 OpenRouter 模型列表失敗: {e}")
        return []


def load_cached_models():
    """載入緩存的模型列表，如果有金鑰且變更時立即更新"""
    cache_file = os.path.join(os.path.dirname(__file__), 'free_models_cache.json')
    api_key = get_openrouter_api_key()

    # 先嘗試載入現有緩存
    try:
        if os.path.exists(cache_file):
            with open(cache_file, 'r', encoding='utf-8') as f:
                cache_data = json.load(f)

            models = cache_data.get('models', [])
            
            # 如果有 API 金鑰，檢查是否需要更新
            if api_key:
                cached_key_hash = cache_data.get('api_key_hash')
                current_key_hash = hash(api_key)
                
                if cached_key_hash != current_key_hash:
                    safe_print("檢測到金鑰變更，正在更新模型列表...")
                    return update_models_with_key()
            
            # 使用現有緩存
            if models:
                safe_print(f"使用緩存的模型列表，共 {len(models)} 個免費模型")
                return models

    except Exception as e:
        safe_print(f"讀取緩存失敗: {e}")

    # 如果有 API 金鑰但沒有緩存，嘗試獲取
    if api_key:
        safe_print("檢測到 API 金鑰，正在獲取模型列表...")
        return update_models_with_key()
    
    # 沒有金鑰且沒有緩存，返回空列表
    return []


def update_models_with_key():
    """檢查金鑰並立即更新模型列表"""
    api_key = get_openrouter_api_key()
    cache_file = os.path.join(os.path.dirname(__file__), 'free_models_cache.json')

    if not api_key:
        safe_print("未設置 OPENROUTER_API_KEY 環境變數")
        return []

    if not verify_api_key(api_key):
        safe_print("API 金鑰無效或無法連接到 OpenRouter")
        return []

    safe_print("正在獲取最新模型列表...")
    models = get_openrouter_free_models()

    if models:
        cache_data = {
            'last_updated': datetime.now().isoformat(),
            'api_key_hash': hash(api_key),
            'models': models
        }
        try:
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, ensure_ascii=False, indent=2)
            safe_print(f"已更新並緩存 {len(models)} 個免費模型")
            return models
        except Exception as e:
            safe_print(f"緩存模型列表失敗: {e}")

    return []


def get_default_free_model():
    """獲取默認的免費模型"""
    models = load_cached_models()
    if models:
        # 優先選擇包含 "mistral" 或 "dolphin" 的模型
        for model in models:
            if any(keyword in model['id'].lower() for keyword in ['mistral', 'dolphin']):
                return model['id']
        # 如果沒有找到偏好模型，返回第一個
        return models[0]['id']

    # 如果無法獲取模型列表，使用備用模型
    safe_print("使用默認備用模型（可在程序中設置 API 金鑰以獲取更多模型）")
    return "cognitivecomputations/dolphin3.0-mistral-24b:free"


def save_model_to_script(model_name: str):
    """當模型變更時，回寫到此腳本中"""
    script_path = os.path.abspath(__file__)
    try:
        with open(script_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # 正則表達式尋找 model="..." 並替換
        new_content, count = re.subn(
            r'(provider\s*=\s*OpenRouterHTTPProvider\s*\(\s*model\s*=\s*)("[^"]*"|\'[^\']*\')',
            rf'\1"{model_name}"',
            content
        )

        if count > 0 and new_content != content:
            with open(script_path, 'w', encoding='utf-8') as f:
                f.write(new_content)
            safe_print(f"已更新啟動模型為: {model_name}")
    except Exception as e:
        safe_print(f"更新啟動模型失敗: {e}")


def clean_response_text(text):
    """清理回應文本，移除 emoji 和特殊字符"""
    if not text:
        return text
    
    # 移除常見的 emoji 字符
    import re
    # 移除 emoji 範圍的字符
    emoji_pattern = re.compile(
        "["
        "\U0001F600-\U0001F64F"  # emoticons
        "\U0001F300-\U0001F5FF"  # symbols & pictographs
        "\U0001F680-\U0001F6FF"  # transport & map symbols
        "\U0001F1E0-\U0001F1FF"  # flags (iOS)
        "\U00002702-\U000027B0"  # Dingbats
        "\U000024C2-\U0001F251"
        "\U0001F900-\U0001F9FF"  # Supplemental Symbols and Pictographs
        "]+", 
        flags=re.UNICODE
    )
    
    # 先移除 emoji
    cleaned_text = emoji_pattern.sub('', text)
    
    # 移除其他可能的問題字符
    cleaned_text = cleaned_text.replace('ð', '')  # 移除特定的問題字符
    cleaned_text = cleaned_text.replace('đ', '')  # 移除其他變體
    
    # 清理多餘的空格
    cleaned_text = re.sub(r'\s+', ' ', cleaned_text).strip()
    
    return cleaned_text


if __name__ == '__main__':
    # 不強制檢查金鑰，允許程序正常啟動
    default_model = get_default_free_model()
    safe_print(f"使用模型: {default_model}")

    # 創建 provider 時添加回應處理
    provider = OpenRouterHTTPProvider(model=default_model, title="桌面聊天", referer="http://localhost")
    
    # 如果 provider 支持回應處理，添加文本清理
    original_process_response = getattr(provider, 'process_response', None)
    if original_process_response:
        def clean_process_response(response):
            cleaned = original_process_response(response)
            if isinstance(cleaned, str):
                return clean_response_text(cleaned)
            return cleaned
        provider.process_response = clean_process_response
    
    run(provider, on_model_change_callback=save_model_to_script)
