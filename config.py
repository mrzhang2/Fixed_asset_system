"""
应用配置
支持多环境：development / production
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    """基础配置"""
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'fixed-asset-system-secret-key-2025'

    # 数据库
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'mysql+pymysql://root:123456@localhost:3306/fixed_asset_system?charset=utf8mb4'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True,
        'pool_recycle': 3600,
        'pool_size': 10,
        'max_overflow': 20,
    }

    # 分页
    PER_PAGE = 20

    # 上传配置
    UPLOAD_FOLDER    = os.path.join(BASE_DIR, 'static', 'uploads')
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024   # 50MB
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'xlsx', 'xls', 'doc', 'docx'}
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

    # 折旧相关
    DEPRECIATION_DAY = 1   # 每月1日自动折旧

    # 日志
    LOG_FILE = os.path.join(BASE_DIR, 'logs', 'app.log')
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)


class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_ECHO = False


class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_ECHO = False


config = {
    'development': DevelopmentConfig,
    'production':  ProductionConfig,
    'default':     DevelopmentConfig,
}
