# AI 666 招生落地页（Python 标准库 + SQLite）

## 功能
- 课程介绍落地页
- 报名表单提交（写入 SQLite）
- 订单支付页（示例为“模拟支付”）
- 成功页
- 简易后台查看报名与支付状态

## 启动
```bash
python3 app.py
```

默认访问：
- 前台：http://127.0.0.1:8000
- 后台：http://127.0.0.1:8000/admin?token=ai666-admin

## 生产部署建议
当前为演示版：支付为模拟流程。上线时请替换为 Stripe/微信支付的正式 SDK，并将 SQLite 升级为 PostgreSQL/MySQL。
