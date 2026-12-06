from pathlib import Path
import secrets
root=Path(__file__).resolve().parents[1]
target=root/'.env'
if target.exists():
    print('已有本地配置，保留原文件。')
else:
    source=(root/'.env.example').read_text(encoding='utf-8')
    target.write_text(source.replace('replace-with-a-long-random-secret',secrets.token_hex(32)),encoding='utf-8')
    print('已生成本地 .env，请在电脑上填写MySQL账号与密码。')
