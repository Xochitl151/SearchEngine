"""
集中管理项目目录与关键数据文件路径。
支持通过环境变量覆盖，默认使用 <repo>/data/ 等结构。
"""
from pathlib import Path
import os

# 后端目录 / 项目根目录
BACKEND_DIR = Path(__file__).resolve().parent
BASE_DIR = BACKEND_DIR.parent

# 数据目录（可通过 DATA_DIR 覆盖）
DEFAULT_DATA_DIR = BASE_DIR / 'data'
DATA_DIR = Path(os.getenv('DATA_DIR', DEFAULT_DATA_DIR)).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)

# 兼容旧版根目录数据文件
LEGACY_SMS_JSON = BASE_DIR / 'sms.json'
LEGACY_SMS_DB = BASE_DIR / 'sms.db'

# sms.json 路径（优先环境变量，其次 data/，最后兼容旧文件位置）
_sms_json_env = os.getenv('SMS_JSON_PATH')
if _sms_json_env:
    SMS_JSON_PATH = Path(_sms_json_env).resolve()
else:
    # 优先使用 data/sms.json（统一数据目录）
    # 如果 data/sms.json 不存在，但根目录存在旧文件，则使用旧文件（兼容旧版）
    default_sms_json = DATA_DIR / 'sms.json'
    if default_sms_json.exists():
        SMS_JSON_PATH = default_sms_json
    elif LEGACY_SMS_JSON.exists():
        # 兼容旧版：如果 data/sms.json 不存在但根目录有，使用根目录的
        SMS_JSON_PATH = LEGACY_SMS_JSON
    else:
        # 都不存在，使用新的默认位置 data/sms.json
        SMS_JSON_PATH = default_sms_json
SMS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)

# sms.db / DATABASE_PATH
_db_env = os.getenv('DATABASE_PATH')
if _db_env:
    DATABASE_PATH = Path(_db_env).resolve()
elif LEGACY_SMS_DB.exists():
    DATABASE_PATH = LEGACY_SMS_DB.resolve()
else:
    DATABASE_PATH = (DATA_DIR / 'sms.db').resolve()
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
# 确保后续代码默认读取同一路径
os.environ.setdefault('DATABASE_PATH', str(DATABASE_PATH))

# 输出与日志目录（保持旧位置，可通过环境变量自定义）
OUTPUTS_DIR = Path(os.getenv('OUTPUTS_DIR', BASE_DIR / 'outputs')).resolve()
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

LOGS_DIR = Path(os.getenv('LOGS_DIR', BASE_DIR / 'logs')).resolve()
LOGS_DIR.mkdir(parents=True, exist_ok=True)

