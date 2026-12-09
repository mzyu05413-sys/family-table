# 整体改造与本地验收记录

执行日期：2026-12-09。工作分支：`main`；基准提交：`c1c1591`。
版本仍为 v3.0.0；此次改动保留在当前工作区，构建元信息 `dirty: true`，没有创建新提交、推送远程、生成部署包或操作生产服务器。

## 实际改动

| 文件 | 改动 |
| --- | --- |
| `backend/menus.py`（新增） | 菜单计算／差异预览、版本检查、快照与清单事务写入；保留旧条目 ID、购入量和别名展示；旧单位清单兼容。 |
| `backend/main.py` | 接入原子确认；新增预览接口；勾选携带 revision；详情同一读事务取得菜单与清单版本；冰箱允许零余量；构建版本接口。 |
| `backend/ingredients.py`、`backend/ingredient_rules.json`（新增） | 标准食材键、单位、正余量与临期规则；家庭分类／位置偏好与冲突选择。 |
| `backend/v2.py` | 推荐只使用正余量、未过期、单位匹配批次；采购和补货共用入库位置规则；扣库及补货使用相同食材键。 |
| `src/ingredients.ts`（新增）、`src/store.ts` | 共用规则，统一可用量与首页／冰箱批次计数。 |
| `src/pages/home/index.vue` | 明确选择餐次、取消不创建；确认差异与份数调整；已购差额核对；入库选择和已入库显示；历史空态／返回位置；关于页构建信息；登录加载时避免过早创建。 |
| `src/components/DishCard.vue`、`src/types.ts`、`src/style.css` | 日期餐别投票文案、窄屏布局、新清单／版本字段。 |
| `src/version.ts`（新增）、`vite.config.ts` | 生成前端、后端及两种构建的版本／日期／Git 信息；无 Git 显示未知。 |
| `package.json`、`package-lock.json` | 添加构建代码所需 `@types/node`。 |
| `.gitignore`、`deploy/package_release.py` | 忽略本地生成的后端构建记录；打包脚本纳入运行必需 JSON 规则和构建信息（本次未执行打包）。 |
| `tests/test_workflow.py`、`tests/test_v2.py` | 增加事务、并发、别名、旧清单、入库、双人晚餐、完成路径和版本回归；更新原有勾选调用携带 revision。 |
| `tests/browser-two-person-dinner.cjs`（新增） | 两个独立账号／上下文，用页面完成安排、投票／撤回／提交、主厨确认、采购、改份数预览／取消／确认、核对差额、入库、完成与扣库。 |
| `tests/browser-inventory-rules.cjs`（新增） | 批次计数／筛选、临期推荐用完消失、历史搜索／餐别／滚动恢复、关闭餐次切换、短信入口开关、前后端版本对照。 |
| `tests/browser-daily-meals.cjs`、`browser-v2.cjs`、`browser-dish-actions.cjs`、`browser-weather.cjs` | 支持 `FAMILY_TEST_URL` 临时预览；等待登录加载完成；原完整流程增加首次入库位置选择。 |
| `README.md`、`deploy/ITERATION-PLAN.md`、本文 | 更新业务规则、临时库启动方法和实际验证结果，删除“重新确认清空已购”的旧说明。 |

## 场景与证据

- **确认与并发**：重复确认、顺序改变返回原清单；菜单和份数实际变化需明确确认；旧 revision 写入 409；并发改份数与勾选只允许一个旧版本写入成功，刷新重试后两项结果均保留。无变化确认与勾选可同时成功。
- **原子性**：分别在首次确认和改量时，注入“已写清单、未写菜单”的异常；事务回滚，已有菜单／快照／清单保持原版，首次写入不留下孤立清单。
- **旧数据**：无 revision 按 0 读取；旧 kg／g 清单改量保留实际购入量；旧清单包含同种食材的两个别名时，两条已购事实都保留。
- **食材**：番茄 1 个抵扣西红柿 2 个后只缺 1 个；两菜合并再抵扣一次；100 g 与个分列并提示；过期、零余量、单位不匹配的临期批次不增加推荐分数／理由；其他家庭库存不参与计算。
- **库存**：12 批／可用 10／临期 3／过期 2；新增零余量临期批次后为 13／10／3／2。临期横幅跳转后正好 3 行；可用和过期筛选分别 10 和 2 行。
- **入库**：单餐与常备补货的食用油均沿用调料／常温；新设置／冲突需选择一次；重复和并发请求不会重复增加库存。
- **双人 UI**：甲安排明日晚餐、乙在自己的浏览器选餐投票并提交；甲在 16 秒内看到乙已提交，只有 1 票，后天午餐不变。乙勾选西红柿后甲从页面重试同次确认，两端清单只缺 1 个且 ID／已购保持。乙入库及模拟重试后，两人的 API 读到番茄合计 2 个、鸡蛋 4 个；甲采购页面在 16 秒内显示已入库。
- **改份数 UI**：已购 1 个后改成 4 人份，预览显示原购 1 个／新需采购 3 个；取消不写入。确认后乙看到差额提示；改回 2 人份仍保留已购 1 个，核对后正常入库。
- **三套相同晚餐数据**：完成用餐只更新历史、库存不变；跳过采购与入库也能完成；做饭扣库后番茄／油／盐为 0，鸡蛋为 1。重复操作均只有 1 条完成历史且不再扣库。
- **餐次与历史**：未选餐次点击菜品先选餐；关闭选择器或退出新建表单不创建、不投票；点击已确认餐次的投票入口可换餐。新家庭显示安排第一餐；筛选无结果显示清空筛选；返回保留搜索、餐别和滚动。
- **原覆盖**：成员不参加、主厨权限、访客／家庭隔离、历史菜谱快照、按份数计算、收藏、头像、定位天气继续保留并回归。
- **身份与短信入口**：浏览器展示清理数据后可能需要重新加入家庭的提示；模拟服务端开关为真／假，手机号和验证码输入随之出现／隐藏，未实际调用短信服务。
- **版本**：H5、微信构建和后端元信息均为 v3.0.0／2026-12-09／c1c1591，含未提交改动；没有 Git 的临时源码副本 H5 构建成功，commit 为“未知”。

## 执行环境与命令

后端：项目 `.venv`，Python 3.12。前端：本机系统 Node 存在动态库加载问题，实际使用 Codex 自带 Node 运行 npm；没有更改全局 Node。
浏览器：Playwright + 本机 Chrome，390×844 视口，独立上下文。pytest 自动创建临时 SQLite；浏览器只连接 `/private/tmp/family-overhaul-20261209-final/preview.sqlite`。

```sh
cd /Users/admin/family-table
export PATH=/Users/admin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin:$PATH
.venv/bin/python -m pytest -q
npm run typecheck
npm run build
npm run build:mp-weixin
```

结果：**32 passed**；类型检查、H5 构建、微信小程序构建成功。pytest 有 2 条现有依赖弃用提示（Starlette/httpx 和 AnyIO），没有失败测试。

预览命令：

```sh
DATABASE_PATH=/private/tmp/family-overhaul-20261209-final/preview.sqlite ENABLE_DEMO=1 \
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8093 --no-access-log
```

以下脚本均实际运行；使用 `FAMILY_TEST_URL=http://127.0.0.1:8093`，`NODE_PATH=/Users/admin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules`，Node 取上面的 PATH。

```sh
node tests/browser-daily-meals.cjs
node tests/browser-v2.cjs
node tests/browser-dish-actions.cjs
node tests/browser-weather.cjs
node tests/browser-two-person-dinner.cjs
node tests/browser-inventory-rules.cjs
```

六个脚本通过。双人脚本分别输出 complete、cook、skip 三条 PASS；两个现有轮询周期为 16 秒，并未通过调大轮询超时规避同步问题。构建元信息另在不含 `.git` 的临时源码副本中通过实际 H5 构建校验。

## 构建与设备验收分开记录

- **已验证**：本地 Python／TypeScript、H5 和 mp-weixin 编译、Chrome 移动视口交互、临时数据库的事务与双人状态。
- **仍需设备验证**：微信开发者工具／iOS／Android 真机的登录、合法 HTTPS 域名、隐私与定位授权、选择器和软键盘、安全区域、相册上传、分享。没有 AppID／真机操作，本次不宣称微信发布验收通过。
- **未执行**：短信开通、生产数据库迁移／部署、部署包生成、远程推送。
