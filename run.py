"""生产级启动脚本 - 使用 waitress 替代 Flask 内置服务器"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from app import app

if __name__ == '__main__':
    print("=" * 50)
    print("固定资产管理系统启动中...")
    print("访问地址: http://127.0.0.1:5000")
    print("默认账号: admin / 123456")
    print("=" * 50)
    # waitress 替代 Flask 开发服务器，稳定且支持多线程
    from waitress import serve
    serve(app, host='0.0.0.0', port=5000, threads=4)
