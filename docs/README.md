# h2code 文档 / h2code documentation

文档按两个板块组织：

- [开发与维护 h2code](h2code/README.md)：框架内核（runtime、data、module、process、server、error、thread、KAI、测试、格式规范、调试、跨平台、限制）；跨平台先看 [CROSS_PLATFORM.md](h2code/CROSS_PLATFORM.md)。
- [开发与维护 project](project/README.md)：**固定 4 份文档（不再新增）**——[README.md](project/README.md)（创建项目、标准骨架 5 文件 + api/static、**先写文档+开源合规、每个项目 LICENSE/NOTICE/OPEN_SOURCE.md、二次改动登记**、复用 sys 壳/菜单自动、**ctx/h2code API 调用、模块加载硬性规定**、入口/handler）、[SYS.md](project/SYS.md)（sys 后台/角色/文件/DataManager/FRP 入口/限制/测试）、[EXAMPLE.md](project/EXAMPLE.md)（example 示例：UI/K 线/三级菜单/通信/角色页/本地登录/404）、[UI_GUIDE.md](project/UI_GUIDE.md)（统一 UI 分层、加元素、表单、CSS/样式、新增样式/组件/图标/JS）。FRP 文档在 [project/sys/frp/README.md](../project/sys/frp/README.md)；UI 库完整 API 在 [project/sys/admin/ui/README.md](../project/sys/admin/ui/README.md)。

- **范围**：根文档只记录 h2code 核心与官方项目 `project/example`、`project/sys`。其它 `project/*` 由根 `install.py` 扫描安装，其说明、依赖、开源与法律文件保留在各自项目目录，不在根文档逐项列出。
- **开源与归属**：官方项目各有 LICENSE + NOTICE + OPEN_SOURCE.md；根 [NOTICE](../NOTICE) 汇总官方项目第三方归属与二次改动；作者 Schear.kai <Schear.kai@gmail.com>。
- 根目录 [README.md](../README.md) 只放 h2code 定位与快速开始；具体规则在各板块内维护。项目自己的长期说明放 `project/<id>/README.md`。
- 当前 h2code 版本、版本纪律与更新记录见 [docs/h2code/README.md](h2code/README.md)；跨平台命令与平台差异见 [CROSS_PLATFORM.md](h2code/CROSS_PLATFORM.md)。
- FRP 远端测试说明：仓库不提供本地 frps 夹具；相关测试仅在设置 `H2CODE_FRPS_TEST_ADDR`（+ `H2CODE_FRPS_TEST_TOKEN`）时连接远端地址运行，否则 skip；见 [project/sys/frp/README.md](../project/sys/frp/README.md) 与 [h2code TESTING.md](h2code/TESTING.md)。
