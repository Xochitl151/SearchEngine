"""
合并 JSON 文件脚本
功能：合并指定文件夹内的 JSON 文件到 data/sms.json（或 SMS_JSON_PATH 指定的位置）
"""
# ==================== 导入模块 ====================
import json
import glob
import os
import sys
from pathlib import Path

# 导入日志工具模块
from utils.logger import setup_logging, get_logger
from utils.data_processor import process_data
from paths import SMS_JSON_PATH, OUTPUTS_DIR, BASE_DIR

# 初始化日志
setup_logging(log_dir='logs')
logger = get_logger(__name__)


def merge_json_files():
    """
    合并指定文件夹内的 JSON 到项目 data 目录中的 sms.json。
    用法：
      python merge.py [源目录]
    - 若提供源目录参数，则只合并该目录下的 *.json（排除 sms.json）。
    - 若不提供，则优先使用 outputs/；若不存在则使用当前目录。
    """
    # 1) 确定源目录
    if len(sys.argv) > 1:
        src_dir = Path(sys.argv[1]).resolve()
    else:
        src_dir = OUTPUTS_DIR if OUTPUTS_DIR.exists() else BASE_DIR

    json_files = [f for f in glob.glob(str(src_dir / '*.json')) if Path(f).name != SMS_JSON_PATH.name]
    source_label = str(src_dir)

    if not json_files:
        logger.error(f"错误：{source_label} 未找到可合并的 JSON 文件")
        return

    logger.info(f"在 {source_label} 找到 {len(json_files)} 个JSON文件：")
    for f in json_files:
        logger.info(f"  - {f}")

    # 合并所有JSON文件的数据
    all_data = []

    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

                # 处理不同的JSON格式
                if isinstance(data, list):
                    all_data.extend(data)
                elif isinstance(data, dict):
                    all_data.append(data)
                else:
                    logger.warning(f"  警告：{json_file} 格式未知，跳过")
                    continue

                logger.info(f"  [OK] {json_file}: 读取 {len(data) if isinstance(data, list) else 1} 条数据")

        except Exception as e:
            logger.error(f"  [FAIL] 读取 {json_file} 失败: {e}", exc_info=True)
    
    # 统一数据处理：验证 -> 清洗 -> 去重
    logger.info("")
    logger.info("开始数据处理（验证、清洗、去重）...")
    all_data = process_data(
        all_data,
        validate=True,      # 验证数据格式
        clean=True,          # 清洗数据
        deduplicate=True,    # 去重
        deduplicate_method='url'  # 使用URL去重
    )
    logger.info(f"数据处理完成: 最终 {len(all_data)} 条有效数据")

    # 2) 输出到统一的数据目录（paths.SMS_JSON_PATH）
    output_file = SMS_JSON_PATH
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(all_data, f, ensure_ascii=False, indent=2)
        
        logger.info("")
        logger.info("合并完成！")
        logger.info(f"总数据条数：{len(all_data)}")
        logger.info(f"输出文件：{output_file}")
        logger.info(f"文件大小：{os.path.getsize(output_file) / 1024:.2f} KB")
        
        # 显示数据预览
        if all_data:
            logger.info("")
            logger.info("数据预览（前2条）：")
            for i, item in enumerate(all_data[:2], 1):
                logger.info(f"")
                logger.info(f"第{i}条数据：")
                for key in list(item.keys())[:3]:
                    value = str(item.get(key, ''))[:100]
                    logger.info(f"  {key}: {value}")
    except Exception as e:
        logger.error(f"保存合并文件失败: {e}", exc_info=True)


if __name__ == '__main__':
    try:
        logger.info("=" * 50)
        logger.info("JSON 文件合并工具开始运行")
        logger.info("=" * 50)
        merge_json_files()
        logger.info("=" * 50)
        logger.info("合并工具运行完成")
        logger.info("=" * 50)
    except KeyboardInterrupt:
        logger.info("用户中断操作")
    except Exception as e:
        logger.error(f"程序异常退出: {e}", exc_info=True)