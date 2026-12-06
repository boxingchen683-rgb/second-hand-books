"""One-time, local administrator setup for the PyCharm entry point."""
import tkinter as tk
from tkinter import messagebox

from sqlalchemy.exc import SQLAlchemyError

from campus_market.admin_bootstrap import create_administrator, has_administrator


def ensure_initial_administrator(app):
    factory = app.extensions['session_factory']
    with factory() as db:
        if has_administrator(db):
            return True

    window = tk.Tk()
    window.title('校园闲置 · 首次设置管理员')
    window.geometry('470x350')
    window.resizable(False, False)
    window.configure(bg='#f7f8f3')

    frame = tk.Frame(window, bg='#f7f8f3', padx=28, pady=22)
    frame.pack(fill='both', expand=True)
    tk.Label(frame, text='创建网站管理员', bg='#f7f8f3', fg='#174d3d',
        font=('Microsoft YaHei UI', 17, 'bold')).pack(anchor='w')
    tk.Label(frame, text='这是平台登录账号，不是 MySQL 账号。请勿复用数据库密码。',
        bg='#f7f8f3', fg='#59665f', font=('Microsoft YaHei UI', 9)).pack(anchor='w', pady=(4, 15))

    username = tk.StringVar()
    password = tk.StringVar()
    confirmation = tk.StringVar()
    fields = [
        ('管理员账号（小写英文/数字/下划线）', username, None),
        ('管理员密码（至少10位，包含字母和数字）', password, '●'),
        ('再输入一次密码', confirmation, '●'),
    ]
    entries = []
    for label, value, mask in fields:
        tk.Label(frame, text=label, bg='#f7f8f3', fg='#253a31',
            font=('Microsoft YaHei UI', 9)).pack(anchor='w', pady=(2, 3))
        entry = tk.Entry(frame, textvariable=value, show=mask or '',
            font=('Microsoft YaHei UI', 10), relief='solid', bd=1)
        entry.pack(fill='x', ipady=5, pady=(0, 9))
        entries.append(entry)

    created = False

    def submit(_event=None):
        nonlocal created
        if password.get() != confirmation.get():
            messagebox.showerror('请检查密码', '两次输入的管理员密码不一致。', parent=window)
            confirmation.set('')
            entries[2].focus_set()
            return
        try:
            with factory() as db:
                create_administrator(db, username.get().strip(), password.get(), first_only=True)
                db.commit()
        except ValueError as error:
            messagebox.showerror('信息需要修改', str(error), parent=window)
            password.set('')
            confirmation.set('')
            entries[1].focus_set()
            return
        except SQLAlchemyError:
            messagebox.showerror('创建未完成', '数据库暂时无法保存管理员，请检查服务后重试。', parent=window)
            password.set('')
            confirmation.set('')
            return
        password.set('')
        confirmation.set('')
        created = True
        window.destroy()

    button = tk.Button(frame, text='创建账号并启动网站', command=submit,
        bg='#17624b', fg='white', activebackground='#124d3b',
        activeforeground='white', font=('Microsoft YaHei UI', 10, 'bold'),
        relief='flat', padx=12, pady=8)
    button.pack(anchor='e', pady=(7, 0))
    entries[0].focus_set()
    window.bind('<Return>', submit)
    window.mainloop()
    return created
