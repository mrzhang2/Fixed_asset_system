# 固定资产管理系统 - 代码结构文档

## 1. 项目概述

**技术栈：** Python 3 + Flask + SQLAlchemy + MySQL 8 + Bootstrap 5 + Jinja2

**项目路径：** `E:\work\qclaw\fixed_asset_system\`

```
fixed_asset_system/          ← 项目根目录
├── app.py                   ← 主应用（路由 + 业务逻辑）
├── models.py                ← 数据库模型（ORM）
├── config.py                ← 多环境配置
├── run.py                   ← 生产启动脚本（ waitress）
├── requirements.txt         ← Python 依赖
├── README.md                ← 项目说明
├── logs/                    ← 日志输出目录
└── static/                  ← 静态资源
    ├── uploads/             ← 用户上传文件
    │   ├── photos/          ← 资产照片
    │   ├── qr/              ← 二维码图片
    │   └── attachments/     ← 附件
    └── css/                 ← 样式表（可选）

templates/                   ← Jinja2 模板
├── base.html                ← 基础布局
├── login.html               ← 登录页
├── index.html               ← 首页/仪表盘
├── error.html               ← 错误页
├── alerts/list.html         ← 预警列表
├── allocations/list.html    ← 领用/调拨
├── assets/
│   ├── list.html            ← 资产列表
│   ├── detail.html          ← 资产详情
│   ├── edit.html            ← 资产编辑
│   └── qr.html              ← 二维码展示
├── categories/list.html     ← 资产分类
├── departments/list.html    ← 部门管理
├── depreciation/list.html   ← 折旧台账
├── disposals/list.html      ← 报废处置
├── inbounds/
│   ├── list.html            ← 入库列表
│   └── edit.html            ← 入库单编辑
├── inventory/
│   ├── list.html            ← 盘点任务列表
│   └── detail.html          ← 盘点详情
├── logs/list.html           ← 操作日志
├── maintenance/list.html    ← 维保记录
├── purchases/
│   ├── list.html            ← 申购单列表
│   └── edit.html            ← 申购单编辑
├── reports/summary.html     ← 汇总报表
├── suppliers/list.html      ← 供应商管理
└── users/
    ├── list.html            ← 用户列表
    └── edit.html            ← 用户编辑
```

---

## 2. 后端架构

### 2.1 模型层（models.py）

```
db = SQLAlchemy()        ← 全局数据库实例
init_db()               ← 数据库初始化（建表 + 种子数据）
```

**核心模型（18个）：**

| 类名 | 表名 | 说明 |
|------|------|------|
| `User` | `fa_user` | 系统用户，含密码哈希 |
| `Role` | `fa_role` | 角色 |
| `Permission` | `fa_permission` | 权限点 |
| `RolePermission` | `fa_role_permission` | 角色↔权限关联表 |
| `Department` | `fa_department` | 部门（树形自关联） |
| `AssetCategory` | `fa_asset_category` | 资产分类（树形自关联） |
| `Asset` | `fa_asset` | **资产主档**（核心表，折旧字段） |
| `Supplier` | `fa_supplier` | 供应商 |
| `PurchaseRequest` | `fa_purchase_request` | 申购单 |
| `AssetInbound` | `fa_asset_inbound` | 入库单 |
| `InboundItem` | `fa_inbound_item` | 入库明细 |
| `AssetAllocation` | `fa_asset_allocation` | 领用/调拨单 |
| `AssetMaintenance` | `fa_asset_maintenance` | 维保记录 |
| `AssetDisposal` | `fa_asset_disposal` | 报废处置单 |
| `DepreciationRecord` | `fa_depreciation_record` | 月折旧记录 |
| `Inventory` | `fa_inventory` | 盘点任务 |
| `InventoryItem` | `fa_inventory_item` | 盘点明细 |
| `AssetLog` | `fa_asset_log` | 操作日志 |
| `AlertRule` | `fa_alert_rule` | 预警规则 |
| `Alert` | `fa_alert` | 预警记录 |
| `Attachment` | `fa_attachment` | 附件 |

**关键关系：**
- `Asset` → `AssetCategory`（多对一）：每个资产属于一个分类
- `Asset` → `Department`（多对一）：每个资产归属一个使用部门
- `Asset` → `AssetLog`（一对多）：每个资产有多条操作日志
- `PurchaseRequest` → `AssetInbound`（一对一）：申购通过后生成入库单
- `AssetAllocation`：领用（同一部门内）和调拨（跨部门）共用一张表

### 2.2 路由层（app.py）

**总计约 57 个路由**，按模块分类：

#### 认证与会话
| 路由 | 方法 | 说明 |
|------|------|------|
| `/login` | GET/POST | 登录 |
| `/logout` | GET | 登出 |

#### 首页
| 路由 | 方法 | 说明 |
|------|------|------|
| `/` | GET | 仪表盘（需登录） |

#### 用户管理
| 路由 | 方法 | 权限 | 说明 |
|------|------|------|------|
| `/users` | GET | user_view | 用户列表 |
| `/users/create` | POST | user_create | 新建用户 |
| `/users/<uid>/edit` | GET/POST | user_edit | 编辑用户 |

#### 部门管理
| 路由 | 方法 | 说明 |
|------|------|------|
| `/departments` | GET | 部门列表 |
| `/departments/create` | POST | 新建部门 |

#### 资产分类
| 路由 | 方法 | 说明 |
|------|------|------|
| `/categories` | GET | 分类列表 |
| `/categories/create` | POST | 新建分类 |

#### 资产管理（核心 CRUD）
| 路由 | 方法 | 说明 |
|------|------|------|
| `/assets` | GET | 资产列表（支持筛选/搜索） |
| `/assets/create` | GET/POST | 新增资产 |
| `/assets/<id>` | GET | 资产详情 |
| `/assets/<id>/edit` | GET/POST | 编辑资产 |
| `/assets/<id>/delete` | POST | 删除资产 |
| `/assets/<id>/qr` | GET | 查看资产二维码 |
| `/assets/export` | GET | 导出 Excel |

#### 供应商
| 路由 | 方法 | 说明 |
|------|------|------|
| `/suppliers` | GET | 供应商列表 |
| `/suppliers/create` | POST | 新建供应商 |

#### 资产流程（申购→入库→领用/调拨）
| 路由 | 方法 | 说明 |
|------|------|------|
| `/purchases` | GET | 申购单列表 |
| `/purchases/create` | GET/POST | 新建申购单 |
| `/purchases/<id>/approve` | POST | 审批申购单 |
| `/inbounds` | GET | 入库单列表 |
| `/inbounds/create` | GET/POST | 创建入库单（由审批通过的申购生成） |
| `/allocations` | GET | 领用/调拨列表 |
| `/allocations/create` | POST | 新建领用/调拨 |
| `/allocations/<id>/approve` | POST | 审批调拨 |

#### 维保与报废
| 路由 | 方法 | 说明 |
|------|------|------|
| `/maintenance` | GET | 维保记录列表 |
| `/maintenance/create` | POST | 新建维保记录 |
| `/maintenance/<id>/complete` | POST | 维保完成 |
| `/disposals` | GET | 报废处置列表 |
| `/disposals/create` | POST | 新建报废申请 |
| `/disposals/<id>/approve` | POST | 审批报废 |

#### 折旧管理
| 路由 | 方法 | 说明 |
|------|------|------|
| `/depreciation` | GET | 折旧台账 |
| `/depreciation/run` | POST | 执行月度折旧计提 |

#### 盘点
| 路由 | 方法 | 说明 |
|------|------|------|
| `/inventory` | GET | 盘点任务列表 |
| `/inventory/<id>` | GET | 盘点详情 |
| `/inventory/create` | POST | 创建盘点任务 |
| `/inventory/<inv_id>/check/<item_id>` | POST | 标记盘点项为已盘 |

#### 预警中心
| 路由 | 方法 | 说明 |
|------|------|------|
| `/alerts` | GET | 预警列表 |
| `/alerts/<id>/resolve` | POST | 处理预警 |
| `/alerts/generate` | GET/POST | 触发预警生成（按规则） |

#### 报表
| 路由 | 方法 | 说明 |
|------|------|------|
| `/reports/summary` | GET | 资产汇总报表 |
| `/reports/export` | GET | 导出月度资产台账 Excel |

#### 日志
| 路由 | 方法 | 说明 |
|------|------|------|
| `/logs` | GET | 操作日志 |

#### API（AJAX）
| 路由 | 方法 | 说明 |
|------|------|------|
| `/api/categories/<id>/depr_info` | GET | 获取分类的折旧参数 |
| `/api/assets` | GET | 资产下拉列表数据 |
| `/api/departments` | GET | 部门下拉列表数据 |

---

## 3. 权限体系

### 3.1 内置角色

| 角色 | 说明 |
|------|------|
| 系统管理员 | 全部权限 |
| 资产管理员 | 资产管理全流程 |
| 财务人员 | 折旧/报表权限 |
| 普通用户 | 查看/申领/维保 |

### 3.2 权限点清单

| 权限标识 | 说明 |
|------|------|
| `user_view` | 查看用户 |
| `user_create` | 新建用户 |
| `user_edit` | 编辑用户 |
| `asset_view` | 查看资产 |
| `asset_create` | 新增资产 |
| `asset_edit` | 编辑资产 |
| `asset_delete` | 删除资产 |
| `asset_qr` | 查看二维码 |
| `asset_export` | 导出资产 |
| `purchase_view` | 申购管理 |
| `purchase_approve` | 审批申购 |
| `inbound_view` | 入库管理 |
| `allocation_view` | 调拨管理 |
| `allocation_approve` | 审批调拨 |
| `maintenance_view` | 维保管理 |
| `maintenance_edit` | 编辑维保 |
| `disposal_view` | 报废管理 |
| `disposal_approve` | 审批报废 |
| `depreciation_run` | 执行折旧 |
| `inventory_view` | 盘点管理 |
| `inventory_edit` | 编辑盘点 |
| `alert_view` | 查看预警 |
| `alert_resolve` | 处理预警 |
| `report_view` | 查看报表 |
| `report_export` | 导出报表 |
| `system_config` | 系统配置 |
| `log_view` | 操作日志 |

---

## 4. 核心业务逻辑

### 4.1 资产编号规则

```
格式：{6位分类码}-{4位年份}-{8位流水号}
示例：020101-2026-00000001
```

由 `gen_code(category_code)` 函数自动生成。

### 4.2 折旧方法

| 方法 | 标识 | 说明 |
|------|------|------|
| 直线法 | `straight_line` | 每年折旧额 = 应折旧额 / 使用寿命 |
| 双倍余额递减法 | `double_decl` | 年折旧率 = 2 / 使用寿命，第1年最高 |
| 年数总和法 | `sum_year` | 逐年递减，每年 = (剩余年限/年数总和) × 应折旧额 |

### 4.3 资产流程图

```
申购 → [审批通过] → 入库 → [领用/调拨] → 使用中
                              ↓
                        [维保申请] → 维保中 → 返回使用中
                              ↓
                        [处置/报废] → 已处置
```

### 4.4 预警触发规则

| 规则 | 触发条件 |
|------|------|
| 保修期预警 | 保修期到期前 30 天内 |
| 折旧预警 | 当月折旧额 > 0（可扩展） |
| 盘点超期预警 | 盘点任务超期未完成（可扩展） |

---

## 5. 配置说明（config.py）

```python
SECRET_KEY          # Flask会话密钥（生产环境必须替换）
DATABASE_URL        # MySQL连接字符串
SQLALCHEMY_ENGINE_OPTIONS  # 连接池配置
UPLOAD_FOLDER       # 上传文件存储路径
MAX_CONTENT_LENGTH  # 最大上传文件大小（默认50MB）
DEPRECIATION_DAY    # 折旧计提日（每月1号）
PER_PAGE            # 分页每页条数（默认20）
```

**环境切换：** 通过 `FLASK_ENV` 环境变量切换 `development` / `production`

---

## 6. 依赖说明

| 包名 | 用途 |
|------|------|
| `flask` | Web框架 |
| `flask-sqlalchemy` | ORM |
| `flask-login` | 用户认证会话 |
| `pymysql` | MySQL驱动 |
| `cryptography` | SSL/TLS支持 |
| `qrcode` | 二维码生成 |
| `openpyxl` | Excel导出 |
| `werkzeug` | WSGI工具（含密码哈希） |
| `waitress` | Windows生产WSGI服务器 |

---

*文档版本：1.0 | 更新日期：2026-04-21*
