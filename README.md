# 固定资产管理系统

企业级固定资产全生命周期管理平台，基于 Flask 单体架构开发。

## 功能模块

- ✅ 资产台账管理（一物一码）
- ✅ 资产申购 / 入库 / 领用 / 归还
- ✅ 资产调拨（跨部门）
- ✅ 资产处置与报废
- ✅ 维修保养与维保提醒
- ✅ 资产盘点（计划 + 执行 + 差异处理）
- ✅ 折旧管理（直线法 / 双倍余额递减 / 年数总和法）
- ✅ 业财一体化（自动生成财务凭证）
- ✅ 多维度报表与可视化看板
- ✅ RBAC 权限体系 + 操作日志
- ✅ 预警通知
- ✅ RESTful API

## 快速启动

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 启动服务（首次启动自动初始化数据库和种子数据）
python app.py

# 3. 打开浏览器
# http://127.0.0.1:5000
```

## 默认账号

| 角色 | 用户名 | 密码 |
|------|--------|------|
| 系统管理员 | admin | admin123 |
| 财务审核员 | finance | finance123 |
| 部门资产管理员 | deptadmin | dept123 |
| 普通员工 | employee | emp123 |

## 技术栈

- 后端：Python Flask + SQLAlchemy + Flask-Login
- 前端：Bootstrap 5 + Jinja2 + Chart.js
- 数据库：SQLite（默认，可切换 MySQL/PostgreSQL）
- 标签生成：qrcode

## 目录结构

```
fixed_asset_system/
├── app.py              # 主应用入口
├── models.py           # 数据库模型
├── requirements.txt    # 依赖
├── static/             # 静态资源
├── templates/          # Jinja2 模板
└── uploads/            # 上传文件目录
```
