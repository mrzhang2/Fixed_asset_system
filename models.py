"""
固定资产管理系统 - 数据库模型层
MySQL / Flask-SQLAlchemy ORM 定义
"""
from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
import re

db = SQLAlchemy()


# ──────────────────────────────────────────────
# 工具函数
# ──────────────────────────────────────────────
def validate_code(code: str) -> bool:
    """资产编号格式校验：6位分类码 + 8位流水号"""
    return bool(re.match(r'^\d{6}-\d{8}$', code))


# ──────────────────────────────────────────────
# 用户 & 权限
# ──────────────────────────────────────────────
class User(UserMixin, db.Model):
    """系统用户"""
    __tablename__ = 'fa_user'

    id            = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username      = db.Column(db.String(32), unique=True, nullable=False, index=True)
    realname      = db.Column(db.String(64), nullable=False)
    email         = db.Column(db.String(128), unique=True, nullable=False)
    phone         = db.Column(db.String(20))
    dept_id       = db.Column(db.Integer, db.ForeignKey('fa_department.id'), nullable=False)
    role_id       = db.Column(db.Integer, db.ForeignKey('fa_role.id'), nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    is_active     = db.Column(db.Boolean, default=True)
    created_at    = db.Column(db.DateTime, default=datetime.now)
    last_login    = db.Column(db.DateTime)

    department = db.relationship('Department', backref='users')
    role       = db.relationship('Role', backref='users')

    def set_password(self, pwd): self.password_hash = generate_password_hash(pwd)
    def check_password(self, pwd): return check_password_hash(self.password_hash, pwd)

    def is_admin(self): return self.role.name == '系统管理员'

    def can(self, permission: str) -> bool:
        if not self.role: return False
        return any(p.name == permission for p in self.role.permissions)

    def __repr__(self): return f'<User {self.username}>'


class Role(db.Model):
    """角色"""
    __tablename__ = 'fa_role'

    id   = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(32), unique=True, nullable=False)
    desc = db.Column(db.String(256))

    permissions = db.relationship('Permission', secondary='fa_role_permission', backref='roles')

    def has_permission(self, name: str) -> bool:
        return any(p.name == name for p in self.permissions)

    def __repr__(self): return f'<Role {self.name}>'


class Permission(db.Model):
    """权限点"""
    __tablename__ = 'fa_permission'

    id   = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    desc = db.Column(db.String(128))

    def __repr__(self): return f'<Permission {self.name}>'


class RolePermission(db.Model):
    """角色-权限关联表"""
    __tablename__ = 'fa_role_permission'
    role_id       = db.Column(db.Integer, db.ForeignKey('fa_role.id', ondelete='CASCADE'), primary_key=True)
    permission_id = db.Column(db.Integer, db.ForeignKey('fa_permission.id', ondelete='CASCADE'), primary_key=True)


# ──────────────────────────────────────────────
# 组织架构
# ──────────────────────────────────────────────
class Department(db.Model):
    """部门"""
    __tablename__ = 'fa_department'

    id   = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(16), unique=True, nullable=False)
    name = db.Column(db.String(64), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('fa_department.id'), nullable=True)

    parent   = db.relationship('Department', remote_side=[id], backref='children')
    location = db.Column(db.String(128))   # 办公地点

    def __repr__(self): return f'<Department {self.name}>'


# ──────────────────────────────────────────────
# 资产分类
# ──────────────────────────────────────────────
class AssetCategory(db.Model):
    """资产分类"""
    __tablename__ = 'fa_asset_category'

    id          = db.Column(db.Integer, primary_key=True)
    code        = db.Column(db.String(6), unique=True, nullable=False)   # 如 0101
    name        = db.Column(db.String(64), nullable=False)
    parent_id   = db.Column(db.Integer, db.ForeignKey('fa_asset_category.id'), nullable=True)
    depr_method = db.Column(db.String(16), default='straight_line')      # straight_line | double_decl | sum_year
    depr_years  = db.Column(db.Integer, default=5)                       # 折旧年限
    salvage_rate= db.Column(db.Numeric(5,4), default=0.05)               # 残值率
    is_active   = db.Column(db.Boolean, default=True)

    parent    = db.relationship('AssetCategory', remote_side=[id], backref='children')
    assets    = db.relationship('Asset', backref='category')

    def __repr__(self): return f'<AssetCategory {self.code} {self.name}>'


# ──────────────────────────────────────────────
# 资产主档
# ──────────────────────────────────────────────
class Asset(db.Model):
    """资产主档（卡片）"""
    __tablename__ = 'fa_asset'

    id             = db.Column(db.Integer, primary_key=True, autoincrement=True)
    code          = db.Column(db.String(20), unique=True, nullable=False, index=True)  # 资产编号
    name          = db.Column(db.String(128), nullable=False)
    category_id   = db.Column(db.Integer, db.ForeignKey('fa_asset_category.id'), nullable=False)
    spec_model    = db.Column(db.String(256))         # 规格型号
    unit          = db.Column(db.String(16))          # 计量单位
    purchase_date = db.Column(db.Date, nullable=False)
    purchase_price= db.Column(db.Numeric(14,2), nullable=False)   # 购置价格（含税）
    supplier_id   = db.Column(db.Integer, db.ForeignKey('fa_supplier.id'), nullable=True)
    brand         = db.Column(db.String(64))           # 品牌
    serial_no     = db.Column(db.String(64))           # 出厂序列号
    warranty_months=db.Column(db.Integer, default=0)   # 保修期（月）
    dept_id       = db.Column(db.Integer, db.ForeignKey('fa_department.id'))  # 使用部门
    location      = db.Column(db.String(128))          # 实际存放位置
    custodian_id  = db.Column(db.Integer, db.ForeignKey('fa_user.id'))         # 保管人
    status        = db.Column(db.String(16), default='stored')   # stored|in_use|maintenance|scrapped|transferred
    qr_data       = db.Column(db.String(1024))         # QR码数据（JSON）
    photo_path    = db.Column(db.String(256))           # 照片路径
    remark        = db.Column(db.Text)
    created_by    = db.Column(db.Integer, db.ForeignKey('fa_user.id'))
    created_at    = db.Column(db.DateTime, default=datetime.now)
    updated_at    = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    # 折旧相关（计算字段，定期刷新）
    original_value    = db.Column(db.Numeric(14,2))    # 原值
    salvage_value     = db.Column(db.Numeric(14,2))     # 残值
    depreciable_value = db.Column(db.Numeric(14,2))     # 应折旧额
    accumulated_depr  = db.Column(db.Numeric(14,2), default=0)   # 累计折旧
    net_value         = db.Column(db.Numeric(14,2))    # 净值
    depr_start_date   = db.Column(db.Date)             # 折旧开始日期
    useful_life_months=db.Column(db.Integer, default=60) # 使用寿命（月）
    depr_status       = db.Column(db.String(16), default='normal')  # normal|full|paused

    supplier  = db.relationship('Supplier', backref='assets')
    custodian = db.relationship('User', foreign_keys=[custodian_id])
    creator   = db.relationship('User', foreign_keys=[created_by])
    dept      = db.relationship('Department', foreign_keys=[dept_id])

    logs      = db.relationship('AssetLog', backref='asset', order_by='AssetLog.created_at.desc()')

    def current_depreciation(self) -> float:
        """计算当前月折旧额"""
        if self.depr_status == 'full':
            return 0.0
        months = (date.today().year - self.depr_start_date.year) * 12 + \
                 (date.today().month - self.depr_start_date.month) + 1
        months = max(0, min(months, self.useful_life_months))
        cat = self.category
        if cat.depr_method == 'straight_line':
            return float(self.depr_status == 'full' and 0 or self.depreciable_value / self.useful_life_months)
        elif cat.depr_method == 'double_decl':
            rate = 2.0 / self.useful_life_months
            total = 0
            remaining = float(self.depreciable_value)
            for m in range(months):
                monthly = remaining * rate
                total += monthly
                remaining -= monthly
            return total / months if months > 0 else 0
        return 0

    def __repr__(self): return f'<Asset {self.code} {self.name}>'


# ──────────────────────────────────────────────
# 供应商
# ──────────────────────────────────────────────
class Supplier(db.Model):
    """供应商"""
    __tablename__ = 'fa_supplier'

    id       = db.Column(db.Integer, primary_key=True)
    name     = db.Column(db.String(128), nullable=False)
    code     = db.Column(db.String(32), unique=True)
    contact  = db.Column(db.String(64))
    phone    = db.Column(db.String(20))
    email    = db.Column(db.String(128))
    address  = db.Column(db.String(256))
    bank     = db.Column(db.String(64))    # 开户行
    account  = db.Column(db.String(32))    # 银行账号
    tax_no   = db.Column(db.String(32))    # 税号
    is_active= db.Column(db.Boolean, default=True)
    remark   = db.Column(db.Text)

    def __repr__(self): return f'<Supplier {self.name}>'


# ──────────────────────────────────────────────
# 流程：申购 → 入库 → 领用 → 调拨 → 维保 → 报废
# ──────────────────────────────────────────────
class PurchaseRequest(db.Model):
    """申购单"""
    __tablename__ = 'fa_purchase_request'

    id           = db.Column(db.Integer, primary_key=True, autoincrement=True)
    req_no       = db.Column(db.String(32), unique=True, nullable=False)
    category_id  = db.Column(db.Integer, db.ForeignKey('fa_asset_category.id'))
    name         = db.Column(db.String(128), nullable=False)
    spec_model   = db.Column(db.String(256))
    quantity     = db.Column(db.Integer, default=1)
    est_price    = db.Column(db.Numeric(14,2))
    reason       = db.Column(db.Text, nullable=False)
    dept_id      = db.Column(db.Integer, db.ForeignKey('fa_department.id'), nullable=False)
    requester_id = db.Column(db.Integer, db.ForeignKey('fa_user.id'), nullable=False)
    approver_id  = db.Column(db.Integer, db.ForeignKey('fa_user.id'))
    status       = db.Column(db.String(16), default='pending')  # pending|approved|rejected|closed
    approver_comment = db.Column(db.Text)
    approved_at  = db.Column(db.DateTime)
    created_at   = db.Column(db.DateTime, default=datetime.now)

    department = db.relationship('Department', backref='purchase_requests')
    requester  = db.relationship('User', foreign_keys=[requester_id])
    approver   = db.relationship('User', foreign_keys=[approver_id])

    def __repr__(self): return f'<PurchaseRequest {self.req_no}>'


class AssetInbound(db.Model):
    """入库单"""
    __tablename__ = 'fa_asset_inbound'

    id             = db.Column(db.Integer, primary_key=True, autoincrement=True)
    inbound_no     = db.Column(db.String(32), unique=True, nullable=False)
    purchase_req_id= db.Column(db.Integer, db.ForeignKey('fa_purchase_request.id'))
    invoice_no     = db.Column(db.String(64))   # 发票号
    invoice_amount = db.Column(db.Numeric(14,2))
    handler_id     = db.Column(db.Integer, db.ForeignKey('fa_user.id'), nullable=False)
    warehouse      = db.Column(db.String(64))   # 仓库
    inbound_date   = db.Column(db.Date, nullable=False)
    remark         = db.Column(db.Text)
    created_at     = db.Column(db.DateTime, default=datetime.now)

    handler  = db.relationship('User', backref='inbounds')
    purchase_req = db.relationship('PurchaseRequest', backref='inbound')
    items    = db.relationship('InboundItem', backref='inbound', cascade='all, delete-orphan')

    def __repr__(self): return f'<AssetInbound {self.inbound_no}>'


class InboundItem(db.Model):
    """入库明细"""
    __tablename__ = 'fa_inbound_item'

    id          = db.Column(db.Integer, primary_key=True, autoincrement=True)
    inbound_id  = db.Column(db.Integer, db.ForeignKey('fa_asset_inbound.id'), nullable=False)
    asset_id    = db.Column(db.Integer, db.ForeignKey('fa_asset.id'), nullable=False)
    quantity    = db.Column(db.Integer, default=1)
    unit_price  = db.Column(db.Numeric(14,2))  # 入库单价

    asset = db.relationship('Asset', backref='inbound_items')

    def __repr__(self): return f'<InboundItem {self.id}>'


class AssetAllocation(db.Model):
    """调拨单"""
    __tablename__ = 'fa_asset_allocation'

    id             = db.Column(db.Integer, primary_key=True, autoincrement=True)
    alloc_no       = db.Column(db.String(32), unique=True, nullable=False)
    asset_id       = db.Column(db.Integer, db.ForeignKey('fa_asset.id'), nullable=False)
    from_dept_id   = db.Column(db.Integer, db.ForeignKey('fa_department.id'))
    to_dept_id     = db.Column(db.Integer, db.ForeignKey('fa_department.id'), nullable=False)
    from_location  = db.Column(db.String(128))
    to_location    = db.Column(db.String(128), nullable=False)
    reason         = db.Column(db.Text)
    applicant_id   = db.Column(db.Integer, db.ForeignKey('fa_user.id'), nullable=False)
    approver_id    = db.Column(db.Integer, db.ForeignKey('fa_user.id'))
    status         = db.Column(db.String(16), default='pending')  # pending|approved|rejected
    created_at     = db.Column(db.DateTime, default=datetime.now)
    executed_at    = db.Column(db.DateTime)

    asset      = db.relationship('Asset', backref='allocations')
    applicant  = db.relationship('User', foreign_keys=[applicant_id])
    approver   = db.relationship('User', foreign_keys=[approver_id])
    from_dept  = db.relationship('Department', foreign_keys=[from_dept_id])
    to_dept    = db.relationship('Department', foreign_keys=[to_dept_id])

    def __repr__(self): return f'<AssetAllocation {self.alloc_no}>'


class AssetMaintenance(db.Model):
    """维保记录"""
    __tablename__ = 'fa_asset_maintenance'

    id           = db.Column(db.Integer, primary_key=True, autoincrement=True)
    asset_id     = db.Column(db.Integer, db.ForeignKey('fa_asset.id'), nullable=False)
    maint_type   = db.Column(db.String(16), nullable=False)  # repair|inspection|calibration|insurance
    desc         = db.Column(db.Text, nullable=False)
    cost         = db.Column(db.Numeric(14,2), default=0)
    start_date   = db.Column(db.Date, nullable=False)
    end_date     = db.Column(db.Date)
    provider     = db.Column(db.String(128))   # 维修商
    handler_id   = db.Column(db.Integer, db.ForeignKey('fa_user.id'))
    status       = db.Column(db.String(16), default='scheduled')  # scheduled|in_progress|completed|cancelled
    result       = db.Column(db.Text)
    created_at   = db.Column(db.DateTime, default=datetime.now)

    asset   = db.relationship('Asset', backref='maintenance_records')
    handler = db.relationship('User', backref='maintenance_handled')

    def __repr__(self): return f'<AssetMaintenance {self.id}>'


class AssetDisposal(db.Model):
    """处置/报废单"""
    __tablename__ = 'fa_asset_disposal'

    id             = db.Column(db.Integer, primary_key=True, autoincrement=True)
    disposal_no    = db.Column(db.String(32), unique=True, nullable=False)
    asset_id       = db.Column(db.Integer, db.ForeignKey('fa_asset.id'), nullable=False)
    disposal_type  = db.Column(db.String(16), nullable=False)  # scrap|transfer|sell|writeoff
    reason         = db.Column(db.Text, nullable=False)
    net_value      = db.Column(db.Numeric(14,2))   # 账面净值
    disposal_amount= db.Column(db.Numeric(14,2))   # 处置金额
    applicant_id   = db.Column(db.Integer, db.ForeignKey('fa_user.id'), nullable=False)
    approver_id    = db.Column(db.Integer, db.ForeignKey('fa_user.id'))
    status         = db.Column(db.String(16), default='pending')  # pending|approved|rejected|completed
    approved_at    = db.Column(db.DateTime)
    executed_at    = db.Column(db.DateTime)
    created_at     = db.Column(db.DateTime, default=datetime.now)

    asset     = db.relationship('Asset', backref='disposals')
    applicant = db.relationship('User', foreign_keys=[applicant_id])
    approver  = db.relationship('User', foreign_keys=[approver_id])

    def __repr__(self): return f'<AssetDisposal {self.disposal_no}>'


# ──────────────────────────────────────────────
# 折旧记录（月度折旧）
# ──────────────────────────────────────────────
class DepreciationRecord(db.Model):
    """折旧记录（每月自动生成）"""
    __tablename__ = 'fa_depreciation_record'

    id              = db.Column(db.Integer, primary_key=True, autoincrement=True)
    asset_id        = db.Column(db.Integer, db.ForeignKey('fa_asset.id'), nullable=False)
    period          = db.Column(db.String(7), nullable=False)   # YYYY-MM
    original_value  = db.Column(db.Numeric(14,2))
    monthly_depr    = db.Column(db.Numeric(14,2))
    accumulated_depr= db.Column(db.Numeric(14,2))
    net_value       = db.Column(db.Numeric(14,2))
    created_at      = db.Column(db.DateTime, default=datetime.now)

    asset = db.relationship('Asset', backref='depreciation_records')

    __table_args__ = (
        db.UniqueConstraint('asset_id', 'period', name='uix_asset_period'),
    )

    def __repr__(self): return f'<DepreciationRecord {self.asset_id} {self.period}>'


# ──────────────────────────────────────────────
# 盘点
# ──────────────────────────────────────────────
class Inventory(db.Model):
    """盘点计划"""
    __tablename__ = 'fa_inventory'

    id           = db.Column(db.Integer, primary_key=True, autoincrement=True)
    plan_no      = db.Column(db.String(32), unique=True, nullable=False)
    name         = db.Column(db.String(128), nullable=False)
    dept_id      = db.Column(db.Integer, db.ForeignKey('fa_department.id'))
    start_date   = db.Column(db.Date, nullable=False)
    end_date     = db.Column(db.Date)
    handler_ids  = db.Column(db.Text)   # JSON: [user_id, ...]
    status       = db.Column(db.String(16), default='active')  # active|completed|cancelled
    result_summary = db.Column(db.Text)
    created_by   = db.Column(db.Integer, db.ForeignKey('fa_user.id'))
    created_at   = db.Column(db.DateTime, default=datetime.now)

    creator   = db.relationship('User', backref='inventories')
    department= db.relationship('Department', backref='inventories')
    items     = db.relationship('InventoryItem', backref='inventory', cascade='all, delete-orphan')

    def __repr__(self): return f'<Inventory {self.plan_no}>'


class InventoryItem(db.Model):
    """盘点明细"""
    __tablename__ = 'fa_inventory_item'

    id           = db.Column(db.Integer, primary_key=True, autoincrement=True)
    inventory_id = db.Column(db.Integer, db.ForeignKey('fa_inventory.id'), nullable=False)
    asset_id     = db.Column(db.Integer, db.ForeignKey('fa_asset.id'), nullable=False)
    check_status = db.Column(db.String(16), default='unchecked')  # unchecked|ok|missing|damaged
    actual_location = db.Column(db.String(128))
    actual_custodian_id = db.Column(db.Integer, db.ForeignKey('fa_user.id'))
    remark       = db.Column(db.Text)
    checked_by   = db.Column(db.Integer, db.ForeignKey('fa_user.id'))
    checked_at   = db.Column(db.DateTime)

    asset     = db.relationship('Asset', backref='inventory_items')
    checked_by_user = db.relationship('User', foreign_keys=[checked_by])

    def __repr__(self): return f'<InventoryItem {self.id}>'


# ──────────────────────────────────────────────
# 操作日志
# ──────────────────────────────────────────────
class AssetLog(db.Model):
    """操作日志（审计追踪）"""
    __tablename__ = 'fa_asset_log'

    id         = db.Column(db.Integer, primary_key=True, autoincrement=True)
    asset_id   = db.Column(db.Integer, db.ForeignKey('fa_asset.id'), nullable=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('fa_user.id'), nullable=False)
    action     = db.Column(db.String(32), nullable=False)   # create|update|transfer|maintain|dispose|approve|reject
    detail     = db.Column(db.Text)
    ip_address = db.Column(db.String(64))
    user_agent = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=datetime.now, index=True)

    user  = db.relationship('User', backref='asset_logs')
    def __repr__(self): return f'<AssetLog {self.action} by {self.user_id}>'


# ──────────────────────────────────────────────
# 预警规则
# ──────────────────────────────────────────────
class AlertRule(db.Model):
    """预警规则"""
    __tablename__ = 'fa_alert_rule'

    id        = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name      = db.Column(db.String(64), nullable=False)
    alert_type= db.Column(db.String(32), nullable=False)  # warranty|maintenance|depreciation|transfer
    threshold_days = db.Column(db.Integer, default=30)
    is_active = db.Column(db.Boolean, default=True)
    created_at= db.Column(db.DateTime, default=datetime.now)

    alerts = db.relationship('Alert', backref='rule')

    def __repr__(self): return f'<AlertRule {self.name}>'


class Alert(db.Model):
    """预警记录"""
    __tablename__ = 'fa_alert'

    id         = db.Column(db.Integer, primary_key=True, autoincrement=True)
    rule_id    = db.Column(db.Integer, db.ForeignKey('fa_alert_rule.id'), nullable=False)
    asset_id   = db.Column(db.Integer, db.ForeignKey('fa_asset.id'), nullable=False)
    alert_msg  = db.Column(db.String(256), nullable=False)
    is_resolved= db.Column(db.Boolean, default=False)
    resolved_by= db.Column(db.Integer, db.ForeignKey('fa_user.id'))
    resolved_at= db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.now, index=True)

    asset      = db.relationship('Asset', backref='alerts')
    resolver   = db.relationship('User', foreign_keys=[resolved_by])

    def __repr__(self): return f'<Alert {self.alert_msg}>'


# ──────────────────────────────────────────────
# 附件
# ──────────────────────────────────────────────
class Attachment(db.Model):
    """附件（流程附件、资产图片等）"""
    __tablename__ = 'fa_attachment'

    id          = db.Column(db.Integer, primary_key=True, autoincrement=True)
    ref_type    = db.Column(db.String(32), nullable=False)   # asset|inbound|disposal|maintenance
    ref_id      = db.Column(db.Integer, nullable=False)
    filename    = db.Column(db.String(256), nullable=False)
    file_path   = db.Column(db.String(512), nullable=False)
    file_size   = db.Column(db.Integer)        # bytes
    mime_type   = db.Column(db.String(64))
    uploaded_by = db.Column(db.Integer, db.ForeignKey('fa_user.id'))
    uploaded_at = db.Column(db.DateTime, default=datetime.now)

    uploader = db.relationship('User', backref='attachments')

    def __repr__(self): return f'<Attachment {self.filename}>'


# ──────────────────────────────────────────────
# 初始化数据
# ──────────────────────────────────────────────
def init_db(app):
    """创建所有表并插入初始化数据"""
    with app.app_context():
        db.create_all()

        if User.query.count() == 0:
            # 角色
            roles_data = [
                ('系统管理员', '拥有全部权限'),
                ('资产管理员', '资产日常管理'),
                ('部门主管', '本部门资产审批'),
                ('财务人员', '折旧和报表查看'),
                ('普通员工', '查看和申请'),
            ]
            roles = {}
            for name, desc in roles_data:
                r = Role(name=name, desc=desc)
                db.session.add(r)
                db.session.flush()
                roles[name] = r

            # 权限
            permissions_data = [
                'asset_view', 'asset_create', 'asset_edit', 'asset_delete',
                'asset_print', 'asset_export',
                'purchase_view', 'purchase_approve', 'purchase_create',
                'inbound_view', 'inbound_create', 'inbound_confirm',
                'allocation_view', 'allocation_approve',
                'maintenance_view', 'maintenance_create',
                'disposal_view', 'disposal_approve',
                'report_view', 'report_export',
                'user_manage', 'dept_manage', 'category_manage',
                'system_config', 'log_view',
                'inventory_view', 'inventory_create', 'inventory_execute',
                'alert_view', 'alert_resolve',
            ]
            perms = {}
            for name in permissions_data:
                p = Permission(name=name)
                db.session.add(p)
                db.session.flush()
                perms[name] = p

            # 角色-权限映射
            role_perms = {
                '系统管理员': permissions_data,
                '资产管理员': ['asset_view','asset_create','asset_edit','asset_print','asset_export',
                               'purchase_view','purchase_approve','purchase_create',
                               'inbound_view','inbound_create','inbound_confirm',
                               'allocation_view','allocation_approve',
                               'maintenance_view','maintenance_create',
                               'disposal_view','disposal_approve',
                               'report_view','report_export',
                               'inventory_view','inventory_create','inventory_execute',
                               'alert_view','alert_resolve','log_view'],
                '部门主管':   ['asset_view','asset_print',
                               'purchase_view','purchase_approve',
                               'allocation_view','allocation_approve',
                               'disposal_view','disposal_approve'],
                '财务人员':   ['asset_view','report_view','report_export'],
                '普通员工':   ['asset_view'],
            }
            for role_name, perm_list in role_perms.items():
                for pname in perm_list:
                    rp = RolePermission(role_id=roles[role_name].id, permission_id=perms[pname].id)
                    db.session.add(rp)

            # 部门
            depts_data = [
                ('D001', '总经理办公室'),
                ('D002', '财务部'),
                ('D003', '人力资源部'),
                ('D004', 'IT部'),
                ('D005', '市场营销部'),
                ('D006', '采购部'),
            ]
            depts = {}
            for code, name in depts_data:
                d = Department(code=code, name=name)
                db.session.add(d)
                db.session.flush()
                depts[name] = d

            # 资产分类
            categories_data = [
                ('0101', '土地、房屋及构筑物', 1, 50, 0.05),
                ('0201', '通用设备 - 计算机设备', 2, 3, 0.05),
                ('0202', '通用设备 - 办公设备', 2, 5, 0.05),
                ('0203', '通用设备 - 车辆', 2, 8, 0.05),
                ('0301', '专用设备', 2, 10, 0.05),
                ('0401', '文物和陈列品', 1, 0, 0.0),
                ('0501', '图书、档案', 1, 10, 0.05),
                ('0601', '家具、用具', 5, 5, 0.05),
            ]
            for code, name, method, years, salvage in categories_data:
                cat = AssetCategory(code=code, name=name, depr_method=('straight_line' if method==1 else 'double_decl' if method==2 else 'sum_year'),
                                   depr_years=years, salvage_rate=salvage)
                db.session.add(cat)
                db.session.flush()

            # 用户（默认密码统一为 123456）
            users_data = [
                ('admin',   '张系统', 'admin@company.com',    '13800000001', depts['总经理办公室'].id, roles['系统管理员'].id),
                ('operator','李管理', 'op@company.com',       '13800000002', depts['IT部'].id,        roles['资产管理员'].id),
                ('finance', '王财务', 'finance@company.com',   '13800000003', depts['财务部'].id,      roles['财务人员'].id),
                ('dept_mgr','赵主管', 'dm@company.com',        '13800000004', depts['市场营销部'].id, roles['部门主管'].id),
                ('staff',   '刘员工', 'staff@company.com',     '13800000005', depts['IT部'].id,        roles['普通员工'].id),
            ]
            for un, rn, em, ph, did, rid in users_data:
                u = User(username=un, realname=rn, email=em, phone=ph, dept_id=did, role_id=rid)
                u.set_password('123456')
                db.session.add(u)

            # 供应商
            suppliers_data = [
                ('联想（北京）', 'S001', '张经理', '010-12345678', 'lenovo@sup.com'),
                ('华为技术',    'S002', '李经理', '0755-12345678', 'huawei@sup.com'),
                ('得力集团',    'S003', '王经理', '0574-12345678', 'deli@sup.com'),
            ]
            for name, code, contact, phone, email in suppliers_data:
                s = Supplier(name=name, code=code, contact=contact, phone=phone, email=email)
                db.session.add(s)

            db.session.commit()
            print('[初始化] 数据库初始化完成！默认账号: admin / 123456')
        else:
            print('[初始化] 数据已存在，跳过初始化')
