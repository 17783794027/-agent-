# jqweb - JoinQuant Web 管理平台

参考 [breakhearts/jqcli](https://github.com/breakhearts/jqcli) 和 [17783794027/jqcli](https://github.com/17783794027/jqcli) 设计开发。
仅用于个人学习与研究。

## 功能

- 聚宽账号登录/管理
- 策略列表/查看/编辑
- 回测运行/结果查看/统计图表
- 收益曲线、回撤、月度收益可视化
- 社区文章浏览与策略克隆

## 启动

```bash
cd jqweb
pip install -r requirements.txt
cp .env.example .env   # 填入聚宽账号
python app.py
```

访问 http://localhost:5000
