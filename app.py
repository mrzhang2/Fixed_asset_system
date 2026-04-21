"""
固定资产管理系统 - 主应用
Flask 路由 + 业务逻辑
"""
import os, json, io, random, string
from datetime import datetime, date, timedelta
from functools import wraps
from decimal import Decimal

from flask import (Flask, request, redirect, url_for, render_template,
                   flash, jsonify, send_file, abort, session)
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from sqlalchemy import or_, and_, func, text
from werkzeug.utils import secure_filename
import qrcode
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

from models import (db, User, Role, Department, AssetCategory, Asset,
                    Supplier, PurchaseRequest, AssetInbound, InboundItem,
                    AssetAllocation, AssetMaintenance, AssetDisposal,
                    DepreciationRecord, Inventory, InventoryItem, AssetLog,
                    AlertRule, Alert, Attachment, Permission, init_db)
from config import config

# ──────────────────────────────────────────────
# 应用初始化
# ──────────────────────────────────────────────
app = Flask(__name__)
app.config.from_object(config[os.environ.get('FLASK_ENV', 'default')])

db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ──────────────────────────────────────────────
# 工具函数
# ──────────────────────────────────────────────
def now_str(): return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
def today_str(): return date.today().isoformat()


def gen_code(category_code: str) -> str:
    """生成资产编号：分类码-8位流水号"""
    year = date.today().year
    prefix = f"{category_code}-{year}"
    existing = Asset.query.filter(Asset.code.like(f"{prefix}%")).order_by(Asset.code.desc()).first()
    if existing:
        seq = int(existing.code.split('-')[-1]) + 1
    else:
        seq = 1
    return f"{prefix}-{seq:08d}"


def log_action(asset_id, action, detail='', user_id=None):
    uid = user_id or (current_user.id if current_user.is_authenticated else 0)
    log = AssetLog(asset_id=asset_id, user_id=uid, action=action,
                   detail=detail, ip_address=request.remote_addr,
                   user_agent=request.headers.get('User-Agent', ''))
    db.session.add(log)


def make_qr(asset: Asset) -> str:
    data = json.dumps({
        'code': asset.code, 'name': asset.name,
        'category': asset.category.name if asset.category else '',
        'status': asset.status, 'dept': asset.dept.name if asset.dept else '',
    }, ensure_ascii=False)
    qr = qrcode.QRCode(version=2, error_correction=qrcode.constants.ERROR_CORRECT_M,
                       box_size=10, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color='black', back_color='white')
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    buf.seek(0)
    filename = f"qr_{asset.code}.png"
    static_path = os.path.join(app.config['UPLOAD_FOLDER'], 'qr')
    os.makedirs(static_path, exist_ok=True)
    path = os.path.join(static_path, filename)
    with open(path, 'wb') as f:
        f.write(buf.getvalue())
    return f"qr/{filename}"


def permission_required(*perms):
    def deco(f):
        @wraps(f)
        def fn(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('login'))
            if not any(current_user.can(p) for p in perms):
                flash('您没有权限执行此操作', 'danger')
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return fn
    return deco


def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']


# ──────────────────────────────────────────────
# 登录 / 登出
# ──────────────────────────────────────────────
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            if not user.is_active:
                flash('账号已被禁用', 'warning')
                return render_template('login.html')
            login_user(user, remember=True)
            user.last_login = datetime.now()
            db.session.commit()
            log_action(None, 'login', f'用户 {username} 登录系统')
            db.session.commit()
            next_p = request.args.get('next')
            return redirect(next_p or url_for('index'))
        flash('用户名或密码错误', 'danger')
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    log_action(None, 'logout', f'用户 {current_user.username} 退出')
    db.session.commit()
    logout_user()
    return redirect(url_for('login'))


# ──────────────────────────────────────────────
# 首页 / 仪表盘
# ──────────────────────────────────────────────
@app.route('/')
@login_required
def index():
    # 统计数字
    total_count   = Asset.query.count()
    total_value   = db.session.query(func.sum(Asset.original_value or 0)).scalar() or 0
    total_depr    = db.session.query(func.sum(Asset.accumulated_depr or 0)).scalar() or 0
    total_net     = db.session.query(func.sum(Asset.net_value or 0)).scalar() or 0

    status_stats = db.session.query(
        Asset.status, func.count(Asset.id)
    ).group_by(Asset.status).all()
    status_map = {s: c for s, c in status_stats}

    # 今日在保（保修期内）
    warranty_expiring = Asset.query.filter(
        Asset.warranty_months > 0,
        Asset.purchase_date <= date.today(),
        func.date_add(Asset.purchase_date, text('INTERVAL warranty_months MONTH')) >= date.today(),
        func.date_add(Asset.purchase_date, text('INTERVAL warranty_months - 30 DAY')) <= date.today(),
    ).count()

    # 待处理流程
    pending_reqs = PurchaseRequest.query.filter_by(status='pending').count()
    pending_allocs = AssetAllocation.query.filter_by(status='pending').count()
    pending_disposals = AssetDisposal.query.filter_by(status='pending').count()
    pending_tasks = pending_reqs + pending_allocs + pending_disposals

    # 预警
    active_alerts = Alert.query.filter_by(is_resolved=False).count()

    # 最近操作日志
    recent_logs = AssetLog.query.order_by(AssetLog.created_at.desc()).limit(10).all()

    # 按月折旧趋势（最近12个月）
    monthly_depr = db.session.query(
        DepreciationRecord.period,
        func.sum(DepreciationRecord.monthly_depr)
    ).group_by(DepreciationRecord.period)\
     .order_by(DepreciationRecord.period.desc()).limit(12).all()[::-1]

    return render_template('index.html',
        total_count=total_count, total_value=total_value,
        total_depr=total_depr, total_net=total_net,
        status_map=status_map, warranty_expiring=warranty_expiring,
        pending_tasks=pending_tasks, active_alerts=active_alerts,
        recent_logs=recent_logs, monthly_depr=monthly_depr,
        pending_reqs=pending_reqs, pending_allocs=pending_allocs, pending_disposals=pending_disposals,
        now=datetime.now,
    )


# ──────────────────────────────────────────────
# 用户管理
# ──────────────────────────────────────────────
@app.route('/users')
@permission_required('user_manage')
def user_list():
    page = request.args.get('page', 1, type=int)
    keyword = request.args.get('keyword', '').strip()
    dept_id = request.args.get('dept_id', type=int)
    role_id = request.args.get('role_id', type=int)

    q = User.query
    if keyword:
        q = q.filter(or_(User.username.contains(keyword),
                         User.realname.contains(keyword),
                         User.email.contains(keyword)))
    if dept_id:
        q = q.filter(User.dept_id == dept_id)
    if role_id:
        q = q.filter(User.role_id == role_id)
    pagination = q.order_by(User.id.desc()).paginate(page=page, per_page=20, error_out=False)

    return render_template('users/list.html',
        pagination=pagination,
        departments=Department.query.all(),
        roles=Role.query.all(),
        keyword=keyword, dept_id=dept_id, role_id=role_id,
    )


@app.route('/users/create', methods=['GET', 'POST'])
@permission_required('user_manage')
def user_create():
    if request.method == 'POST':
        data = request.form
        if User.query.filter_by(username=data['username']).first():
            flash('用户名已存在', 'danger')
            return redirect(url_for('user_create'))
        if User.query.filter_by(email=data['email']).first():
            flash('邮箱已存在', 'danger')
            return redirect(url_for('user_create'))
        user = User(
            username=data['username'], realname=data['realname'],
            email=data['email'], phone=data.get('phone', ''),
            dept_id=int(data['dept_id']), role_id=int(data['role_id']),
            is_active=data.get('is_active') == '1',
        )
        user.set_password(data['password'])
        db.session.add(user)
        db.session.commit()
        log_action(None, 'user_create', f'创建用户 {user.username}')
        db.session.commit()
        flash('用户创建成功', 'success')
        return redirect(url_for('user_list'))
    return render_template('users/edit.html', user=None,
                           departments=Department.query.all(),
                           roles=Role.query.all())


@app.route('/users/<int:uid>/edit', methods=['GET', 'POST'])
@permission_required('user_manage')
def user_edit(uid):
    user = User.query.get_or_404(uid)
    if request.method == 'POST':
        data = request.form
        user.realname = data['realname']
        user.email = data['email']
        user.phone = data.get('phone', '')
        user.dept_id = int(data['dept_id'])
        user.role_id = int(data['role_id'])
        user.is_active = data.get('is_active') == '1'
        if data.get('password'):
            user.set_password(data['password'])
        db.session.commit()
        log_action(None, 'user_edit', f'编辑用户 {user.username}')
        db.session.commit()
        flash('用户更新成功', 'success')
        return redirect(url_for('user_list'))
    return render_template('users/edit.html', user=user,
                           departments=Department.query.all(),
                           roles=Role.query.all())


# ──────────────────────────────────────────────
# 部门管理
# ──────────────────────────────────────────────
@app.route('/departments')
@permission_required('dept_manage')
def dept_list():
    depts = Department.query.all()
    return render_template('departments/list.html', depts=depts)


@app.route('/departments/create', methods=['POST'])
@permission_required('dept_manage')
def dept_create():
    dept = Department(code=request.form['code'], name=request.form['name'],
                      location=request.form.get('location', ''),
                      parent_id=request.form.get('parent_id') or None)
    db.session.add(dept)
    db.session.commit()
    flash('部门创建成功', 'success')
    return redirect(url_for('dept_list'))


# ──────────────────────────────────────────────
# 资产分类管理
# ──────────────────────────────────────────────
@app.route('/categories')
@permission_required('category_manage')
def category_list():
    cats = AssetCategory.query.all()
    return render_template('categories/list.html', categories=cats)


@app.route('/categories/create', methods=['POST'])
@permission_required('category_manage')
def category_create():
    cat = AssetCategory(
        code=request.form['code'], name=request.form['name'],
        parent_id=request.form.get('parent_id') or None,
        depr_method=request.form.get('depr_method', 'straight_line'),
        depr_years=int(request.form.get('depr_years', 5)),
        salvage_rate=Decimal(request.form.get('salvage_rate', '0.05')),
    )
    db.session.add(cat)
    db.session.commit()
    flash('分类创建成功', 'success')
    return redirect(url_for('category_list'))


# ──────────────────────────────────────────────
# 资产主档
# ──────────────────────────────────────────────
@app.route('/assets')
@login_required
def asset_list():
    page = request.args.get('page', 1, type=int)
    keyword = request.args.get('keyword', '').strip()
    status  = request.args.get('status', '').strip()
    cat_id  = request.args.get('category_id', type=int)
    dept_id = request.args.get('dept_id', type=int)

    q = Asset.query
    if keyword:
        q = q.filter(or_(Asset.code.contains(keyword),
                         Asset.name.contains(keyword),
                         Asset.serial_no.contains(keyword)))
    if status:
        q = q.filter(Asset.status == status)
    if cat_id:
        q = q.filter(Asset.category_id == cat_id)
    if dept_id:
        q = q.filter(Asset.dept_id == dept_id)
    if not current_user.is_admin():
        q = q.filter(Asset.dept_id == current_user.dept_id)

    pagination = q.order_by(Asset.created_at.desc()).paginate(page=page, per_page=20, error_out=False)
    return render_template('assets/list.html',
        pagination=pagination,
        categories=AssetCategory.query.all(),
        departments=Department.query.all(),
        keyword=keyword, status=status, cat_id=cat_id, dept_id=dept_id,
    )


@app.route('/assets/create', methods=['GET', 'POST'])
@permission_required('asset_create')
def asset_create():
    if request.method == 'POST':
        data = request.form
        cat = AssetCategory.query.get(int(data['category_id']))
        purchase_date = datetime.strptime(data['purchase_date'], '%Y-%m-%d').date()
        purchase_price = Decimal(data['purchase_price'])

        # 折旧计算
        salvage = purchase_price * cat.salvage_rate
        depr_value = purchase_price - salvage
        depr_months = cat.depr_years * 12

        # 生成编号
        code = gen_code(cat.code)

        asset = Asset(
            code=code, name=data['name'], category_id=int(data['category_id']),
            spec_model=data.get('spec_model', ''), unit=data.get('unit', '台'),
            purchase_date=purchase_date, purchase_price=purchase_price,
            original_value=purchase_price, salvage_value=salvage,
            depreciable_value=depr_value, net_value=depr_value,
            accumulated_depr=Decimal('0'),
            depr_start_date=purchase_date, useful_life_months=depr_months,
            depr_status='normal',
            supplier_id=data.get('supplier_id') or None,
            brand=data.get('brand', ''), serial_no=data.get('serial_no', ''),
            warranty_months=int(data.get('warranty_months') or 0),
            dept_id=data.get('dept_id') or None,
            location=data.get('location', ''),
            custodian_id=data.get('custodian_id') or None,
            status='stored',
            remark=data.get('remark', ''),
            created_by=current_user.id,
        )

        # 处理照片上传
        photo = request.files.get('photo')
        if photo and allowed_file(photo.filename):
            fname = secure_filename(f"{code}_{photo.filename}")
            photo.save(os.path.join(app.config['UPLOAD_FOLDER'], 'photos', fname))
            asset.photo_path = f"photos/{fname}"

        # 生成二维码
        db.session.add(asset)
        db.session.flush()
        asset.qr_data = make_qr(asset)

        log_action(asset.id, 'create', f'创建资产卡片 {code}')
        db.session.commit()
        flash(f'资产 {code} 创建成功', 'success')
        return redirect(url_for('asset_detail', asset_id=asset.id))
    return render_template('assets/edit.html', asset=None,
        categories=AssetCategory.query.all(),
        departments=Department.query.all(),
        suppliers=Supplier.query.all(),
        users=User.query.all(),
    )


@app.route('/assets/<int:asset_id>')
@login_required
def asset_detail(asset_id):
    asset = Asset.query.get_or_404(asset_id)
    logs = AssetLog.query.filter_by(asset_id=asset_id).order_by(AssetLog.created_at.desc()).limit(50).all()
    attachments = Attachment.query.filter_by(ref_type='asset', ref_id=asset_id).all()
    return render_template('assets/detail.html', asset=asset, logs=logs, attachments=attachments, now=datetime.now)


@app.route('/assets/<int:asset_id>/edit', methods=['GET', 'POST'])
@permission_required('asset_edit')
def asset_edit(asset_id):
    asset = Asset.query.get_or_404(asset_id)
    if request.method == 'POST':
        data = request.form
        asset.name = data['name']
        asset.spec_model = data.get('spec_model', '')
        asset.unit = data.get('unit', '台')
        asset.brand = data.get('brand', '')
        asset.serial_no = data.get('serial_no', '')
        asset.warranty_months = int(data.get('warranty_months') or 0)
        asset.dept_id = data.get('dept_id') or None
        asset.location = data.get('location', '')
        asset.custodian_id = data.get('custodian_id') or None
        asset.remark = data.get('remark', '')
        if data.get('status'):
            asset.status = data['status']
        photo = request.files.get('photo')
        if photo and allowed_file(photo.filename):
            fname = secure_filename(f"{asset.code}_{photo.filename}")
            photo.save(os.path.join(app.config['UPLOAD_FOLDER'], 'photos', fname))
            asset.photo_path = f"photos/{fname}"
        log_action(asset.id, 'update', '更新资产信息', current_user.id)
        db.session.commit()
        flash('资产更新成功', 'success')
        return redirect(url_for('asset_detail', asset_id=asset.id))
    return render_template('assets/edit.html', asset=asset,
        categories=AssetCategory.query.all(),
        departments=Department.query.all(),
        suppliers=Supplier.query.all(),
        users=User.query.all(),
    )


@app.route('/assets/<int:asset_id>/delete', methods=['POST'])
@permission_required('asset_delete')
def asset_delete(asset_id):
    asset = Asset.query.get_or_404(asset_id)
    if asset.status not in ('stored', 'scrapped'):
        flash('只有闲置/报废状态的资产才可删除', 'danger')
        return redirect(url_for('asset_detail', asset_id=asset_id))
    log_action(None, 'delete', f'删除资产 {asset.code}', current_user.id)
    db.session.delete(asset)
    db.session.commit()
    flash('资产已删除', 'success')
    return redirect(url_for('asset_list'))


@app.route('/assets/<int:asset_id>/qr')
@login_required
def asset_qr(asset_id):
    asset = Asset.query.get_or_404(asset_id)
    if not asset.qr_data:
        asset.qr_data = make_qr(asset)
        db.session.commit()
    return render_template('assets/qr.html', asset=asset)


@app.route('/assets/export')
@permission_required('asset_export')
def asset_export():
    assets = Asset.query.all()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = '资产台账'
    headers = ['资产编号', '资产名称', '分类', '规格型号', '购置日期', '购置价格',
               '原值', '累计折旧', '净值', '使用部门', '保管人', '使用状态', '存放地点']
    ws.append(headers)
    for a in assets:
        ws.append([
            a.code, a.name,
            a.category.name if a.category else '',
            a.spec_model or '',
            a.purchase_date.strftime('%Y-%m-%d') if a.purchase_date else '',
            float(a.purchase_price or 0),
            float(a.original_value or 0),
            float(a.accumulated_depr or 0),
            float(a.net_value or 0),
            a.dept.name if a.dept else '',
            a.custodian.realname if a.custodian else '',
            a.status, a.location or '',
        ])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True,
                     download_name=f'资产台账_{date.today().isoformat()}.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


# ──────────────────────────────────────────────
# 供应商管理
# ──────────────────────────────────────────────
@app.route('/suppliers')
@permission_required('asset_view')
def supplier_list():
    suppliers = Supplier.query.all()
    return render_template('suppliers/list.html', suppliers=suppliers)


@app.route('/suppliers/create', methods=['POST'])
@permission_required('asset_create')
def supplier_create():
    s = Supplier(
        name=request.form['name'], code=request.form.get('code', ''),
        contact=request.form.get('contact', ''), phone=request.form.get('phone', ''),
        email=request.form.get('email', ''), address=request.form.get('address', ''),
        bank=request.form.get('bank', ''), account=request.form.get('account', ''),
        tax_no=request.form.get('tax_no', ''),
    )
    db.session.add(s)
    db.session.commit()
    flash('供应商创建成功', 'success')
    return redirect(url_for('supplier_list'))


# ──────────────────────────────────────────────
# 采购申请
# ──────────────────────────────────────────────
@app.route('/purchases')
@permission_required('purchase_view')
def purchase_list():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', '').strip()
    q = PurchaseRequest.query
    if status:
        q = q.filter(PurchaseRequest.status == status)
    pagination = q.order_by(PurchaseRequest.created_at.desc()).paginate(page=page, per_page=20, error_out=False)
    return render_template('purchases/list.html', pagination=pagination, status=status)


@app.route('/purchases/create', methods=['GET', 'POST'])
@permission_required('purchase_create')
def purchase_create():
    if request.method == 'POST':
        data = request.form
        seq = PurchaseRequest.query.count() + 1
        req_no = f"PR-{date.today().strftime('%Y%m%d')}-{seq:04d}"
        pr = PurchaseRequest(
            req_no=req_no, category_id=int(data['category_id']) if data.get('category_id') else None,
            name=data['name'], spec_model=data.get('spec_model', ''),
            quantity=int(data.get('quantity', 1)),
            est_price=Decimal(data.get('est_price') or 0),
            reason=data['reason'], dept_id=int(data['dept_id']),
            requester_id=current_user.id,
        )
        db.session.add(pr)
        db.session.commit()
        log_action(None, 'purchase_create', f'创建申购单 {req_no}', current_user.id)
        db.session.commit()
        flash(f'申购单 {req_no} 已提交', 'success')
        return redirect(url_for('purchase_list'))
    return render_template('purchases/edit.html', pr=None,
        categories=AssetCategory.query.all(),
        departments=Department.query.all(),
    )


@app.route('/purchases/<int:pr_id>/approve', methods=['POST'])
@permission_required('purchase_approve')
def purchase_approve(pr_id):
    pr = PurchaseRequest.query.get_or_404(pr_id)
    action = request.form.get('action')
    comment = request.form.get('comment', '')
    if action == 'approve':
        pr.status = 'approved'
    else:
        pr.status = 'rejected'
    pr.approver_id = current_user.id
    pr.approver_comment = comment
    pr.approved_at = datetime.now()
    log_action(None, f'purchase_{action}', f'{pr.req_no} 审批结果: {pr.status}', current_user.id)
    db.session.commit()
    flash(f'申购单 {pr.req_no} 已{("通过" if action=="approve" else "驳回")}', 'success')
    return redirect(url_for('purchase_list'))


# ──────────────────────────────────────────────
# 入库管理
# ──────────────────────────────────────────────
@app.route('/inbounds')
@permission_required('inbound_view')
def inbound_list():
    page = request.args.get('page', 1, type=int)
    pagination = AssetInbound.query.order_by(AssetInbound.created_at.desc()).paginate(page=page, per_page=20, error_out=False)
    return render_template('inbounds/list.html', pagination=pagination)


@app.route('/inbounds/create', methods=['GET', 'POST'])
@permission_required('inbound_create')
def inbound_create():
    if request.method == 'POST':
        data = request.form
        seq = AssetInbound.query.count() + 1
        inbound_no = f"IN-{date.today().strftime('%Y%m%d')}-{seq:04d}"
        ib = AssetInbound(
            inbound_no=inbound_no,
            purchase_req_id=int(data['purchase_req_id']) if data.get('purchase_req_id') else None,
            invoice_no=data.get('invoice_no', ''),
            invoice_amount=Decimal(data.get('invoice_amount') or 0),
            handler_id=current_user.id,
            warehouse=data.get('warehouse', ''),
            inbound_date=datetime.strptime(data['inbound_date'], '%Y-%m-%d').date(),
            remark=data.get('remark', ''),
        )
        db.session.add(ib)
        db.session.flush()

        # 为每件入库资产创建卡片
        asset_names = data.getlist('asset_name')
        for i, name in enumerate(asset_names):
            if not name.strip():
                continue
            cat_id = int(data.getlist('cat_id')[i] or 1)
            unit_price = Decimal(data.getlist('unit_price')[i] or data.get('invoice_amount', 0))
            cat = AssetCategory.query.get(cat_id)
            purchase_price = unit_price

            # 折旧计算
            salvage = purchase_price * (cat.salvage_rate or Decimal('0.05'))
            depr_value = purchase_price - salvage
            code = gen_code(cat.code)

            asset = Asset(
                code=code, name=name, category_id=cat_id,
                spec_model=data.getlist('spec_model')[i] or '',
                unit=data.getlist('unit')[i] or '台',
                purchase_date=ib.inbound_date,
                purchase_price=purchase_price,
                original_value=purchase_price,
                salvage_value=salvage,
                depreciable_value=depr_value,
                net_value=depr_value,
                accumulated_depr=Decimal('0'),
                depr_start_date=ib.inbound_date,
                useful_life_months=(cat.depr_years or 5) * 12,
                depr_status='normal',
                supplier_id=int(data.get('supplier_id') or 0) or None,
                status='stored',
                created_by=current_user.id,
            )
            db.session.add(asset)
            db.session.flush()
            asset.qr_data = make_qr(asset)
            item = InboundItem(inbound_id=ib.id, asset_id=asset.id, quantity=1, unit_price=unit_price)
            db.session.add(item)
            log_action(asset.id, 'inbound', f'入库单 {inbound_no}', current_user.id)

        db.session.commit()
        flash(f'入库单 {inbound_no} 已创建，{len(asset_names)} 件资产已入库', 'success')
        return redirect(url_for('inbound_list'))
    return render_template('inbounds/edit.html', ib=None,
        categories=AssetCategory.query.all(),
        suppliers=Supplier.query.all(),
        purchase_requests=PurchaseRequest.query.filter(PurchaseRequest.status=='approved').all(),
    )


# ──────────────────────────────────────────────
# 调拨管理
# ──────────────────────────────────────────────
@app.route('/allocations')
@permission_required('allocation_view')
def allocation_list():
    page = request.args.get('page', 1, type=int)
    pagination = AssetAllocation.query.order_by(AssetAllocation.created_at.desc()).paginate(page=page, per_page=20, error_out=False)
    return render_template('allocations/list.html', pagination=pagination)


@app.route('/allocations/create', methods=['POST'])
@permission_required('allocation_view')
def allocation_create():
    data = request.form
    seq = AssetAllocation.query.count() + 1
    alloc_no = f"AL-{date.today().strftime('%Y%m%d')}-{seq:04d}"
    asset = Asset.query.get(int(data['asset_id']))
    alloc = AssetAllocation(
        alloc_no=alloc_no, asset_id=int(data['asset_id']),
        from_dept_id=asset.dept_id,
        to_dept_id=int(data['to_dept_id']),
        from_location=asset.location or '',
        to_location=data.get('to_location', ''),
        reason=data.get('reason', ''),
        applicant_id=current_user.id,
    )
    db.session.add(alloc)
    db.session.commit()
    flash(f'调拨单 {alloc_no} 已提交', 'success')
    return redirect(url_for('allocation_list'))


@app.route('/allocations/<int:alloc_id>/approve', methods=['POST'])
@permission_required('allocation_approve')
def allocation_approve(alloc_id):
    alloc = AssetAllocation.query.get_or_404(alloc_id)
    action = request.form.get('action')
    alloc.approver_id = current_user.id
    if action == 'approve':
        alloc.status = 'approved'
        alloc.executed_at = datetime.now()
        # 执行调拨
        asset = alloc.asset
        asset.dept_id = alloc.to_dept_id
        asset.location = alloc.to_location
        log_action(asset.id, 'transfer', f'调拨至 {alloc.to_dept.name}', current_user.id)
    else:
        alloc.status = 'rejected'
    db.session.commit()
    flash(f'调拨单 {alloc.alloc_no} 已{"批准执行" if action=="approve" else "驳回"}', 'success')
    return redirect(url_for('allocation_list'))


# ──────────────────────────────────────────────
# 维保管理
# ──────────────────────────────────────────────
@app.route('/maintenance')
@permission_required('maintenance_view')
def maintenance_list():
    page = request.args.get('page', 1, type=int)
    pagination = AssetMaintenance.query.order_by(AssetMaintenance.created_at.desc()).paginate(page=page, per_page=20, error_out=False)
    return render_template('maintenance/list.html', pagination=pagination)


@app.route('/maintenance/create', methods=['POST'])
@permission_required('maintenance_create')
def maintenance_create():
    data = request.form
    mt = AssetMaintenance(
        asset_id=int(data['asset_id']),
        maint_type=data['maint_type'],
        desc=data['desc'],
        cost=Decimal(data.get('cost') or 0),
        start_date=datetime.strptime(data['start_date'], '%Y-%m-%d').date(),
        end_date=datetime.strptime(data['end_date'], '%Y-%m-%d').date() if data.get('end_date') else None,
        provider=data.get('provider', ''),
        handler_id=current_user.id,
    )
    db.session.add(mt)
    # 更新资产状态
    asset = Asset.query.get(int(data['asset_id']))
    asset.status = 'maintenance'
    log_action(asset.id, 'maintenance', f'维保：{mt.maint_type}', current_user.id)
    db.session.commit()
    flash('维保记录已创建', 'success')
    return redirect(url_for('maintenance_list'))


@app.route('/maintenance/<int:mt_id>/complete', methods=['POST'])
@permission_required('maintenance_create')
def maintenance_complete(mt_id):
    mt = AssetMaintenance.query.get_or_404(mt_id)
    mt.status = 'completed'
    mt.result = request.form.get('result', '')
    asset = mt.asset
    asset.status = 'in_use'
    log_action(asset.id, 'maintenance_complete', f'维保完成：{mt.result}', current_user.id)
    db.session.commit()
    flash('维保已完成', 'success')
    return redirect(url_for('maintenance_list'))


# ──────────────────────────────────────────────
# 报废/处置
# ──────────────────────────────────────────────
@app.route('/disposals')
@permission_required('disposal_view')
def disposal_list():
    page = request.args.get('page', 1, type=int)
    pagination = AssetDisposal.query.order_by(AssetDisposal.created_at.desc()).paginate(page=page, per_page=20, error_out=False)
    return render_template('disposals/list.html', pagination=pagination)


@app.route('/disposals/create', methods=['POST'])
@permission_required('disposal_view')
def disposal_create():
    data = request.form
    seq = AssetDisposal.query.count() + 1
    disposal_no = f"DP-{date.today().strftime('%Y%m%d')}-{seq:04d}"
    asset = Asset.query.get(int(data['asset_id']))
    dp = AssetDisposal(
        disposal_no=disposal_no, asset_id=int(data['asset_id']),
        disposal_type=data['disposal_type'],
        reason=data['reason'],
        net_value=asset.net_value,
        disposal_amount=Decimal(data.get('disposal_amount') or 0),
        applicant_id=current_user.id,
    )
    db.session.add(dp)
    db.session.commit()
    flash(f'处置单 {disposal_no} 已提交', 'success')
    return redirect(url_for('disposal_list'))


@app.route('/disposals/<int:dp_id>/approve', methods=['POST'])
@permission_required('disposal_approve')
def disposal_approve(dp_id):
    dp = AssetDisposal.query.get_or_404(dp_id)
    action = request.form.get('action')
    dp.approver_id = current_user.id
    if action == 'approve':
        dp.status = 'completed'
        dp.executed_at = datetime.now()
        dp.approved_at = datetime.now()
        asset = dp.asset
        asset.status = 'scrapped'
        log_action(asset.id, 'dispose', f'处置：{dp.disposal_type}', current_user.id)
    else:
        dp.status = 'rejected'
    db.session.commit()
    flash(f'处置单 {dp.disposal_no} 已{"批准" if action=="approve" else "驳回"}', 'success')
    return redirect(url_for('disposal_list'))


# ──────────────────────────────────────────────
# 折旧
# ──────────────────────────────────────────────
@app.route('/depreciation')
@permission_required('report_view')
def depreciation_list():
    page = request.args.get('page', 1, type=int)
    period = request.args.get('period', '').strip()
    q = DepreciationRecord.query
    if period:
        q = q.filter(DepreciationRecord.period == period)
    pagination = q.order_by(DepreciationRecord.period.desc(), DepreciationRecord.asset_id)\
                  .paginate(page=page, per_page=30, error_out=False)
    return render_template('depreciation/list.html', pagination=pagination, period=period)


@app.route('/depreciation/run', methods=['POST'])
@permission_required('asset_edit')
def run_depreciation():
    """执行月度折旧计算"""
    period = request.form.get('period', date.today().strftime('%Y-%m'))
    # 检查是否已执行
    existing = DepreciationRecord.query.filter_by(period=period).first()
    if existing:
        flash(f'{period} 期折旧已执行，请先清除历史记录', 'warning')
        return redirect(url_for('depreciation_list'))

    assets = Asset.query.filter(
        Asset.status.in_(['stored', 'in_use']),
        Asset.depr_status == 'normal',
        Asset.depr_start_date <= date.today(),
    ).all()

    count = 0
    for asset in assets:
        cat = asset.category
        monthly = float(asset.depreciable_value) / asset.useful_life_months \
                  if cat.depr_method == 'straight_line' else float(asset.depreciable_value) * (2.0 / asset.useful_life_months) / 12

        new_accum = float(asset.accumulated_depr or 0) + monthly
        new_net = float(asset.original_value) - new_accum
        if new_net <= float(asset.salvage_value):
            new_net = float(asset.salvage_value)
            monthly = new_net - (float(asset.original_value) - float(asset.accumulated_depr or 0))
            asset.depr_status = 'full'

        asset.accumulated_depr = Decimal(str(round(new_accum, 2)))
        asset.net_value = Decimal(str(round(new_net, 2)))

        record = DepreciationRecord(
            asset_id=asset.id, period=period,
            original_value=asset.original_value,
            monthly_depr=Decimal(str(round(monthly, 2))),
            accumulated_depr=asset.accumulated_depr,
            net_value=asset.net_value,
        )
        db.session.add(record)
        count += 1

    log_action(None, 'depreciation_run', f'执行折旧 {period}，共 {count} 条记录', current_user.id)
    db.session.commit()
    flash(f'{period} 期折旧计算完成，共处理 {count} 条资产', 'success')
    return redirect(url_for('depreciation_list'))


# ──────────────────────────────────────────────
# 盘点
# ──────────────────────────────────────────────
@app.route('/inventory')
@permission_required('inventory_view')
def inventory_list():
    page = request.args.get('page', 1, type=int)
    pagination = Inventory.query.order_by(Inventory.created_at.desc()).paginate(page=page, per_page=20, error_out=False)
    return render_template('inventory/list.html', pagination=pagination)


@app.route('/inventory/<int:inv_id>')
@permission_required('inventory_view')
def inventory_detail(inv_id):
    inv = Inventory.query.get_or_404(inv_id)
    return render_template('inventory/detail.html', inv=inv)


@app.route('/inventory/create', methods=['POST'])
@permission_required('inventory_create')
def inventory_create():
    data = request.form
    seq = Inventory.query.count() + 1
    plan_no = f"INV-{date.today().strftime('%Y%m%d')}-{seq:04d}"
    inv = Inventory(
        plan_no=plan_no, name=data['name'],
        dept_id=int(data['dept_id']) if data.get('dept_id') else None,
        start_date=datetime.strptime(data['start_date'], '%Y-%m-%d').date(),
        end_date=datetime.strptime(data['end_date'], '%Y-%m-%d').date() if data.get('end_date') else None,
        handler_ids=json.dumps([int(x) for x in data.getlist('handler_ids')]),
        created_by=current_user.id,
    )
    db.session.add(inv)
    db.session.flush()

    # 自动生成盘点明细（指定部门的所有资产）
    assets = Asset.query.filter(
        Asset.dept_id == inv.dept_id,
        Asset.status.in_(['stored', 'in_use']),
    ).all() if inv.dept_id else Asset.query.filter(Asset.status.in_(['stored', 'in_use'])).all()
    for a in assets:
        item = InventoryItem(inventory_id=inv.id, asset_id=a.id)
        db.session.add(item)
    db.session.commit()
    flash(f'盘点计划 {plan_no} 已创建，含 {len(assets)} 件资产', 'success')
    return redirect(url_for('inventory_detail', inv_id=inv.id))


@app.route('/inventory/<int:inv_id>/check/<int:item_id>', methods=['POST'])
@permission_required('inventory_execute')
def inventory_check(inv_id, item_id):
    item = InventoryItem.query.get_or_404(item_id)
    data = request.form
    item.check_status = data['check_status']
    item.actual_location = data.get('actual_location', '')
    item.remark = data.get('remark', '')
    item.checked_by = current_user.id
    item.checked_at = datetime.now()
    db.session.commit()
    return jsonify({'ok': True})


# ──────────────────────────────────────────────
# 预警
# ──────────────────────────────────────────────
@app.route('/alerts')
@login_required
def alert_list():
    page = request.args.get('page', 1, type=int)
    resolved = request.args.get('resolved', '0')
    q = Alert.query
    if resolved == '0':
        q = q.filter(Alert.is_resolved == False)
    pagination = q.order_by(Alert.created_at.desc()).paginate(page=page, per_page=20, error_out=False)
    return render_template('alerts/list.html', pagination=pagination, resolved=resolved)


@app.route('/alerts/<int:alert_id>/resolve', methods=['POST'])
@permission_required('alert_resolve')
def alert_resolve(alert_id):
    alert = Alert.query.get_or_404(alert_id)
    alert.is_resolved = True
    alert.resolved_by = current_user.id
    alert.resolved_at = datetime.now()
    db.session.commit()
    flash('预警已处理', 'success')
    return redirect(url_for('alert_list'))


@app.route('/alerts/generate', methods=['GET', 'POST'])
@permission_required('system_config')
def generate_alerts():
    """生成预警：保修期到期 + 折旧即将提完"""
    rules = AlertRule.query.filter_by(is_active=True).all()
    count = 0
    today = date.today()
    # 保修期预警（30天内到期）
    warranty_assets = Asset.query.filter(
        Asset.warranty_months > 0,
        Asset.status.in_(['stored', 'in_use']),
    ).all()
    for asset in warranty_assets:
        exp_date = asset.purchase_date + timedelta(days=asset.warranty_months * 30)
        days_left = (exp_date - today).days
        if 0 < days_left <= 30:
            existing = Alert.query.filter_by(asset_id=asset.id, rule_id=rules[0].id if rules else None,
                                              is_resolved=False).first()
            if not existing:
                alert = Alert(
                    rule_id=rules[0].id if rules else 1,
                    asset_id=asset.id,
                    alert_msg=f'资产 {asset.code} 保修期将在 {days_left} 天后到期（{exp_date}）',
                )
                db.session.add(alert)
                count += 1

    db.session.commit()
    flash(f'已生成 {count} 条预警', 'success')
    return redirect(url_for('alert_list'))


# ──────────────────────────────────────────────
# 报表
# ──────────────────────────────────────────────
@app.route('/reports/summary')
@permission_required('report_view')
def report_summary():
    # 按分类统计
    cat_stats = db.session.query(
        AssetCategory.name,
        func.count(Asset.id).label('count'),
        func.sum(Asset.original_value or 0).label('orig'),
        func.sum(Asset.accumulated_depr or 0).label('depr'),
        func.sum(Asset.net_value or 0).label('net'),
    ).join(Asset).group_by(AssetCategory.id).all()

    # 按状态统计
    status_stats = db.session.query(
        Asset.status, func.count(Asset.id), func.sum(Asset.net_value or 0)
    ).group_by(Asset.status).all()

    # 按部门统计
    dept_stats = db.session.query(
        Department.name,
        func.count(Asset.id).label('count'),
        func.sum(Asset.net_value or 0).label('net'),
    ).join(Asset).group_by(Department.id).all()

    # 折旧汇总
    depr_summary = db.session.query(
        func.sum(DepreciationRecord.monthly_depr).label('total')
    ).scalar() or 0

    return render_template('reports/summary.html',
        cat_stats=cat_stats, status_stats=status_stats,
        dept_stats=dept_stats, depr_summary=depr_summary,
    )


@app.route('/reports/export')
@permission_required('report_export')
def report_export():
    wb = openpyxl.Workbook()
    # Sheet1: 资产台账
    ws1 = wb.active
    ws1.title = '资产台账'
    headers = ['编号', '名称', '分类', '购置日期', '原值', '累计折旧', '净值', '状态', '使用部门']
    ws1.append(headers)
    for a in Asset.query.all():
        ws1.append([a.code, a.name, a.category.name if a.category else '',
                    a.purchase_date.strftime('%Y-%m-%d') if a.purchase_date else '',
                    float(a.original_value or 0), float(a.accumulated_depr or 0),
                    float(a.net_value or 0), a.status,
                    a.dept.name if a.dept else ''])
    # Sheet2: 折旧记录
    ws2 = wb.create_sheet('折旧记录')
    ws2.append(['资产编号', '名称', '期间', '月折旧额', '累计折旧', '净值'])
    for r in DepreciationRecord.query.all():
        ws2.append([r.asset.code, r.asset.name, r.period,
                    float(r.monthly_depr), float(r.accumulated_depr), float(r.net_value)])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True,
                     download_name=f'固定资产报表_{date.today().isoformat()}.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


# ──────────────────────────────────────────────
# 操作日志
# ──────────────────────────────────────────────
@app.route('/logs')
@permission_required('log_view')
def log_list():
    page = request.args.get('page', 1, type=int)
    action = request.args.get('action', '').strip()
    q = AssetLog.query
    if action:
        q = q.filter(AssetLog.action == action)
    pagination = q.order_by(AssetLog.created_at.desc()).paginate(page=page, per_page=50, error_out=False)
    return render_template('logs/list.html', pagination=pagination, action=action)


# ──────────────────────────────────────────────
# API: 下拉数据
# ──────────────────────────────────────────────
@app.route('/api/categories/<int:cat_id>/depr_info')
def api_depr_info(cat_id):
    cat = AssetCategory.query.get_or_404(cat_id)
    return jsonify({
        'method': cat.depr_method, 'years': cat.depr_years,
        'salvage_rate': float(cat.salvage_rate),
    })


@app.route('/api/assets')
def api_assets():
    keyword = request.args.get('q', '')
    assets = Asset.query.filter(
        or_(Asset.code.contains(keyword), Asset.name.contains(keyword)),
        Asset.status.in_(['stored', 'in_use'])
    ).limit(20).all()
    return jsonify([{'id': a.id, 'code': a.code, 'name': a.name, 'status': a.status} for a in assets])


@app.route('/api/departments')
def api_departments():
    depts = Department.query.all()
    return jsonify([{'id': d.id, 'name': d.name} for d in depts])


# ──────────────────────────────────────────────
# Jinja2 模板全局函数
# ──────────────────────────────────────────────
def _get_pending_count(flow):
    from models import PurchaseRequest, AssetAllocation, AssetDisposal
    if flow == 'purchase': return PurchaseRequest.query.filter_by(status='pending').count()
    if flow == 'allocation': return AssetAllocation.query.filter_by(status='pending').count()
    if flow == 'disposal': return AssetDisposal.query.filter_by(status='pending').count()
    return 0

@app.context_processor
def inject_globals():
    return dict(get_pending_count=_get_pending_count,
               today=date.today().isoformat(),
               current_month=date.today().strftime('%Y-%m'))


# ──────────────────────────────────────────────
# 错误处理
# ──────────────────────────────────────────────
@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', message='页面不存在', code=404), 404


@app.errorhandler(500)
def server_error(e):
    return render_template('error.html', message='服务器错误', code=500), 500


# ──────────────────────────────────────────────
# 启动入口
# ──────────────────────────────────────────────
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        init_db(app)
    # use_reloader=False 避免 Windows 下双进程重启崩溃
    # debug=False 保证服务器稳定，代码修改后需手动重启
    app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)
