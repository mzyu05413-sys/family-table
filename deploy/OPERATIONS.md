# 家庭协作优化

新增主厨协作、餐次状态筛选、重复餐次提示与服务端事务校验。
仍沿用 v3.0 包名。更新前请保留上一个部署包。

## 每日备份（服务器执行）

```bash
sudo cp /home/ubuntu/family-table-web/deploy/family-table-backup.service /etc/systemd/system/
sudo cp /home/ubuntu/family-table-web/deploy/family-table-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now family-table-backup.timer
```

每日服务器时间 04:00 备份 data，短暂停止服务以保持数据库与图片一致。
备份位于 /home/ubuntu/family-table-backups，目前不自动删除；需监控磁盘，并定期复制到其他设备。
安装任务不等于已完成恢复演练。

升级使用独立虚拟环境，升级失败后尝试恢复代码、数据及旧环境。失败时务必检查服务日志及 health 接口，不能仅凭脚本退出判断恢复成功。
旧环境与升级备份保留，确认运行稳定后再人工清理。
