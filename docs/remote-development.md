# 在两台电脑上继续开发

1. 在另一台 Windows 电脑登录有仓库访问权限的 GitHub 账号。在 PyCharm 欢迎页选“从版本控制获取”，粘贴仓库的 HTTPS 地址并克隆。也可在 GitHub 仓库的 **Code** 菜单复制地址，用 Git 克隆到任意目录。
2. 准备 Python 3.13 和 MySQL 8.0。打开克隆后的项目文件夹，双击 `setup.cmd` 安装依赖并生成 `.env`。在该电脑的 `.env` 中填写本机 MySQL 的 `DB_USER`、`DB_PASSWORD`，并配置一个项目专用的 `DB_NAME`。
3. 在 PyCharm 的项目解释器设置中选当前克隆目录下的 `.venv\Scripts\python.exe`，右击 `main.py` 运行。新库首次启动时按界面提示设置管理员。本地网站默认访问 `http://127.0.0.1:5173`。
4. 每次换电脑后先用 PyCharm 的 Git 拉取功能更新代码，或者在项目终端运行 `git pull --ff-only`。修改并验证后，先提交更改，再推送到 GitHub。尽量在一台电脑上提交并推送后再换另一台，减少合并冲突。

GitHub 同步代码、测试、迁移文件和项目说明。`.env`、虚拟环境及 `instance/` 下的图片和模型留在各自电脑，MySQL 的商品、账号和订单也独立保存。如果只需重建测试场景，在专用的本地演示库初始化后运行 `.venv\Scripts\python.exe manage.py seed-demo`，再运行 `train.cmd` 生成推荐模型。
