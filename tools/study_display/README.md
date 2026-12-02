# 数学整题页展示接口

数学维护本科题页、内容修订与回环服务。公共浏览器由全局项目维护。读取 `~/Library/Application Support/KaoyanStudyDisplay/ready.json` 中的 owner、status、contract_hash 和调用数组。使用本科 math_page.py 提交精确题目、来源、范围、版本和展示意图。查看题页、切题和同题续讲使用 present，定位本轮区块；明确只保存或后台备课使用 update_only。链接由 link_argv 签发。

本目录保留旧路径的调用转接与数学服务安装入口。公共维护源码位于本机 T3 项目维护的 global_browser 目录。共享版本和屏幕绑定只由该项目发布。回滚保留题页与原生学习数据。
