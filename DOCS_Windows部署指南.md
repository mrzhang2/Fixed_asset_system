# 固定资产管理系统 - Windows Server 部署指南

> 适用环境：Windows Server 2019/2022 | Windows 10/11 Pro  
> 数据库：MySQL 8.x | Python 3.10+  
> 部署方式：本地开发调试 / IIS + Waitress / 开机自启动服务

---

## 一、环境准备

### 1.1 安装 Python

下载 Python 3.10 或更高版本（推荐 3.12）：

https://www.python.org/downloads/windows/

**安装时勾选：**
- ☑ Add Python to PATH（添加到环境变量）
- ☑ Install pip
- ☑ Install PEP 514 compliant Windows environment

安装完成后验证：
```powershell
python --version
pip --version
```

### 1.2 安装 MySQL 8.x

**下载：** https://dev.mysql.com/downloads/mysql/

选择 Windows (x86, 64-bit), MSI Installer

**安装选项（推荐）：**
- Setup Type: Server only（仅服务器）
- 或 Developer Default（含客户端）

**配置：**
- Port: 3306（默认）
- Root Password: 设置一个强密码（记住它！）
- MySQL Server Data Files: 选择数据存放盘符

安装完成后验证：
```powershell
mysql --version
mysql -u root -p
```

### 1.3 创建数据库

登录 MySQL 后执行：
```sql
CREATE DATABASE fixed_asset_system
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

验证：
```sql
SHOW DATABASES;
```

---

## 二、项目部署

### 2.1 下载项目代码

将项目代码复制到服务器，例如：
```
D:\Apps\fixed_asset_system\
```

### 2.2 安装 Python 依赖

打开 PowerShell（管理员）：

```powershell
cd D:\Apps\fixed_asset_system
pip install -r requirements.txt
```

**如果网络较慢，可以使用国内镜像：**
```powershell
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

**完整依赖列表（requirements.txt）：**
```
flask>=3.0.0
flask-sqlalchemy>=3.1.0
flask-login>=0.6.3
pymysql>=1.1.0
cryptography>=41.0.0
qrcode>=8.0
Pillow>=10.0.0
openpyxl>=3.1.0
werkzeug>=3.0.0
waitress>=2.1.0
```

### 2.3 修改配置文件

编辑 `config.py`，修改以下内容：

```python
# 数据库连接（生产环境务必修改密码！）
SQLALCHEMY_DATABASE_URI = 'mysql+pymysql://root:你的MySQL密码@localhost:3306/fixed_asset_system?charset=utf8mb4'

# Flask会话密钥（生产环境务必替换！）
SECRET_KEY = 'your-secret-key-here-change-this-in-production'
```

> ⚠️ SECRET_KEY 用于加密用户会话，生产环境请使用随机字符串：
> ```python
> import secrets
> SECRET_KEY = secrets.token_hex(32)
> ```

---

## 三、初始化数据库

### 3.1 创建表结构和初始数据

在项目目录下运行：

```powershell
cd D:\Apps\fixed_asset_system
python -c "
from app import app, db
from models import init_db

with app.app_context():
    db.create_all()
    init_db()
    print('数据库初始化完成！')
"
```

**预期输出：** `数据库初始化完成！`

**如果遇到错误：**
- 检查 MySQL 服务是否运行：`net start mysql`
- 检查数据库连接字符串是否正确
- 检查 MySQL 用户权限

---

## 四、启动方式

### 方案A：直接运行（开发/测试用）

```powershell
cd D:\Apps\fixed_asset_system
python app.py
```

输出：
```
 * Running on http://127.0.0.1:5000
 * Running on http://服务器IP:5000
```

### 方案B：使用 run.py（推荐生产用）

```powershell
cd D:\Apps\fixed_asset_system
python run.py
```

使用 `waitress` WSGI 服务器，支持多线程，性能更稳定。

---

## 五、开机自启动配置

### 5.1 使用 Windows 任务计划程序（推荐）

**步骤：**

1. 打开「任务计划程序」
2. 点击「创建基本任务...」
3. 填写：
   - 名称：`固定资产管理系统`
   - 触发器：计算机启动时
4. 操作：启动程序
   - 程序：`python.exe` 完整路径
   - 参数：`run.py`
   - 起始位置：`D:\Apps\fixed_asset_system`
5. 勾选「使用最高权限运行」
6. 完成

**python.exe 路径示例：**
```
C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe
```

可在 PowerShell 中查找：
```powershell
where.exe python
```

### 5.2 使用 NSSM（Non-Sucking Service Manager）

NSSM 可以将任意程序注册为 Windows 服务。

**下载：** https://nssm.cc/download

**注册服务：**
```powershell
nssm install FixedAssetSystem D:\Apps\fixed_asset_system\run.py
nssm set FixedAssetSystem AppDirectory D:\Apps\fixed_asset_system
nssm set FixedAssetSystem DisplayName "固定资产管理系统"
nssm set FixedAssetSystem Description "企业固定资产管理系统 Web 服务"
nssm set FixedAssetSystem Start SERVICE_AUTO_START
```

**启动服务：**
```powershell
net start FixedAssetSystem
```

**停止服务：**
```powershell
net stop FixedAssetSystem
```

### 5.3 开机自启动脚本示例

创建 `start_server.bat`：
```batch
@echo off
cd /d D:\Apps\fixed_asset_system
start "固定资产管理系统" python run.py
exit
```

将此快捷方式放入：
- `C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Startup`（所有用户）
- `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`（当前用户）

---

## 六、配置防火墙（允许外部访问）

如果需要从其他机器访问，需开放端口 5000：

### 图形界面方式：
控制面板 → Windows Defender 防火墙 → 高级设置 → 入站规则 → 新建规则
- 规则类型：端口
- 协议：TCP
- 端口：5000
- 操作：允许连接
- 配置文件：域+专用
- 名称：`固定资产管理系统 Web`

### 命令行方式：
```powershell
New-NetFirewallRule -DisplayName "固定资产管理系统" `
  -Direction Inbound -Protocol TCP `
  -LocalPort 5000 -Action Allow `
  -Profile Domain,Private
```

---

## 七、反向代理配置（可选，推荐生产环境）

### 7.1 使用 Nginx（可选）

将 Flask 服务部署在内网端口，用 Nginx 反向代理到 80/443：

```nginx
server {
    listen 80;
    server_name assets.yourcompany.com;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # 上传文件大小限制
    client_max_body_size 50m;
}
```

### 7.2 使用 IIS + URL Rewrite（可选）

IIS 需要安装 URL Rewrite 模块和 ARR（Application Request Routing）模块。

---

## 八、备份策略

### 8.1 数据库备份（每日自动）

创建 `backup_db.bat`：
```batch
@echo off
set DATE_STR=%date:~0,4%%date:~5,2%%date:~8,2%
set BACKUP_DIR=D:\Backups\MySQL
mkdir %BACKUP_DIR% 2>nul
mysqldump -u root -p你的密码 fixed_asset_system > "%BACKUP_DIR%\fa_%DATE_STR%.sql"
echo 备份完成: %DATE_STR%
```

加入任务计划程序，每天凌晨 2:00 执行。

### 8.2 完整备份（包括上传文件）

```batch
@echo off
set DATE_STR=%date:~0,4%%date:~5,2%%date:~8,2%
set BACKUP_DIR=D:\Backups\FixedAsset
mkdir %BACKUP_DIR% 2>nul

:: 备份数据库
mysqldump -u root -p你的密码 fixed_asset_system > "%BACKUP_DIR%\db_%DATE_STR%.sql"

:: 备份上传文件
xcopy "D:\Apps\fixed_asset_system\static\uploads" "%BACKUP_DIR%\uploads_%DATE_STR%\" /E /I /Y

echo 完整备份完成: %DATE_STR%
```

### 8.3 保留策略（PowerShell）

删除超过 30 天的备份：
```powershell
$backupDir = "D:\Backups\MySQL"
$cutoff = (Get-Date).AddDays(-30)
Get-ChildItem $backupDir -Filter "*.sql" | Where-Object { $_.LastWriteTime -lt $cutoff } | Remove-Item
```

---

## 九、安全加固

### 9.1 修改默认密码

登录系统后立即修改 `admin` 密码。

### 9.2 修改 SECRET_KEY

```python
# config.py
SECRET_KEY = os.environ.get('SECRET_KEY') or 'your-production-secret-key'
```

生产环境通过环境变量注入：
```powershell
$env:FLASK_ENV = 'production'
$env:SECRET_KEY = 'your-random-secret-here'
```

### 9.3 限制访问来源

在路由器/防火墙层面限制只有内网可以访问 5000 端口。

### 9.4 HTTPS 配置（推荐）

使用 Nginx 代理并配置 SSL 证书，或使用 IIS 配置 HTTPS。

---

## 十、日志管理

### 10.1 应用日志

日志文件位置：`D:\Apps\fixed_asset_system\logs\app.log`

### 10.2 日志轮转（防止日志过大）

使用 `python-logstash` 或 Windows 的 LogRotate：
```powershell
# PowerShell：当日志超过 100MB 时自动截断
$logFile = "D:\Apps\fixed_asset_system\logs\app.log"
if ((Get-Item $logFile).Length -gt 100MB) {
    $archive = $logFile -replace "\.log$", "_$(Get-Date -Format 'yyyyMMdd').log"
    Move-Item $logFile $archive
}
```

---

## 十一、常见问题排查

| 问题 | 排查步骤 |
|------|------|
| 页面无法访问 | 检查防火墙、确认端口未被占用 `netstat -ano \| findstr 5000` |
| 数据库连接失败 | 确认 MySQL 运行 `net start mysql`、密码正确 |
| 上传图片失败 | 确认 `static/uploads/photos/` 目录存在且有写入权限 |
| 502 Bad Gateway | 如果用 Nginx，检查 upstream 端口配置 |
| 服务无法启动 | 用命令行直接运行看报错信息 `python run.py` |
| 依赖安装失败 | 换国内镜像源，或检查 Python 版本 |

**调试模式启动（可看到详细错误）：**
```powershell
$env:FLASK_ENV = 'development'
python app.py
```

**查看服务器启动日志：**
```powershell
python run.py 2>&1 | Tee-Object -File D:\Apps\fixed_asset_system\startup.log
```

---

*文档版本：1.0 | 更新日期：2026-04-21*
