# pcr-friends

HoshinoBot 的公主连结**游戏内好友**功能插件。账号解析、登录、过码与共享登录会话全部复用
[pcr-account](https://github.com/cofedream/pcr-account)；本仓库只负责好友指令、输出格式与错误提示。

首版提供三条**查询**命令与五条**写**命令（`加好友`、`同意好友`、`拒绝好友`、`取消申请`、
`删好友`），群聊和私聊都可用；不注册 `好友帮助` 指令，帮助由宿主自带的 `帮助pcr好友` /
`帮助好友` 展示。

## 安装

1. 作为外部插件放进 HoshinoBot 的模块目录（或软链到已有 checkout）：

   ```bash
   ln -s /path/to/pcr-friends HoshinoBot/hoshino/modules/pcr-friends
   ```

   目录名带连字符没问题：Hoshino 按 `MODULES_ON` 加载插件目录。

2. 安装依赖。好友协议（查询 `friend_list` / `friend_pending_list` / `friend_request_list`，
   写操作 `friend_request` / `friend_accept` / `friend_reject` / `friend_cancel` /
   `friend_remove`）由 `pcr-account` 提供，`pcr-friends` 不复制账号库、登录或会话逻辑：

   ```bash
   pip install -r requirements.txt
   ```

   **当前 `requirements.txt` 还没有 pin `pcr-account` 版本**：带好友协议的新版本尚未发布，
   最终固定的版本/tag 在工单 06 确认后再写进依赖声明。发布前的本地开发与验证用下面任一方式
   复用本地 `pcr-account` checkout：

   ```bash
   pip install -e /path/to/pcr-account
   # 或者不安装，直接把库目录放进 PYTHONPATH：
   PYTHONPATH=/path/to/pcr-account/lib python -m pytest
   ```

   不要用 `@main` 之类会漂移的引用；发布后应固定到不可变 tag，并让 bot 的 venv 里只装
   同一个 `pcr-account` 发行版（kanna、pcr-query 与本插件共用）。

3. 在 HoshinoBot 的 `config.py` 里把 `pcr-friends` 加进 `MODULES_ON`：

   ```python
   MODULES_ON = {
       # ...
       'pcr-friends',
   }
   ```

4. 重启 bot。

插件注册的服务名是 `好友`，bundle 是 `pcr好友`，**默认启用且可见**。Hoshino 会把每个服务的
开关状态记在 `~/.hoshino/service_config/<服务名>.json`；群管理员可以用 botmanage 的
`启用 好友` / `禁用 好友` 逐群开关，也可以用 `lssv` 看状态。

## 命令

所有好友指令在**群聊和私聊都可用**，只操作发送者本人的默认绑定账号。

### 查询命令

| 命令 | 别名 | 作用 | 列表标题 |
| --- | --- | --- | --- |
| `查好友` | `好友列表` | 查看好友列表 | `好友 N 人` |
| `查好友申请` | `收到的申请` | 查看待我确认的申请 | `待我确认的申请 N 条` |
| `查已发申请` | `发出的申请` | 查看我发出的申请 | `我发出的申请 N 条` |

### 写命令

| 命令 | 别名 | 作用 | 示例 |
| --- | --- | --- | --- |
| `加好友 <viewer_id>` | — | 向指定玩家发送好友申请 | `加好友 1234567890123` |
| `同意好友 <viewer_id>` | `接受好友` | 同意待我确认的申请 | `同意好友 1234567890123` |
| `拒绝好友 <viewer_id>` | — | 拒绝待我确认的申请 | `拒绝好友 1234567890123` |
| `取消申请 <viewer_id>` | `取消好友申请` | 取消我发出的申请 | `取消申请 1234567890123` |
| `删好友 <viewer_id>` | `删除好友` | 删除好友 | `删好友 1234567890123` |

- 群聊走 Service 触发器，私聊注册对应的全局 `on_command`，两边共用同一套账号解析、
  目标校验与调用逻辑。三条查询用全匹配（`on_fullmatch`），五条写命令用前缀匹配
  （`on_prefix`）接 13 位数字参数。
- 写目标只接受完整的 13 位 ASCII 数字 `viewer_id`，不接受昵称、列表序号或其他文本。
  目标缺失、非法、附带额外的**纯文本**参数或一次给出多个目标时直接拒绝，**不会发出游戏请求**。
- 写命令只解析消息里的**纯文本**参数（图片、@ 等非文本段不算参数，也不会被当成目标）：
  纯文本必须恰好是一个 13 位数字；目标后附带图片或 @ 不改变校验，仍按该 `viewer_id`
  执行，只有多出来的纯文本参数才会被拒绝。
- 每条写指令只处理一个目标，不提供批量、全部同意、清空好友等入口。
- **不做二次确认**：指令发出即执行。成功反馈包含动作和目标 `viewer_id`（如
  `已向 1234567890123 发送好友申请。`）；失败时返回可读错误并记录日志，不会谎报成功。
- 五条写命令分别调用 `friend_request`、`friend_accept`、`friend_reject`、`friend_cancel`、
  `friend_remove`，并传入 `target_viewer_id`。
- 本版不注册 `好友帮助` 指令；要操作其他绑定账号请先用 pcr-account 的 `切换默认账号`
  切换默认账号。

### 输出格式

三条查询每次指令都实时请求游戏接口，按接口返回顺序输出文字列表，方便复制 `viewer_id`；
写命令只返回一行成功或失败反馈。查询列表示例：

```
好友 2 人
1234567890123 栞栞 Lv.310 最近登录 2023-11-15 06:13 战力 1234567
4567890123456 凯露 Lv.280 最近登录 未知 战力 999
```

- 顶部数量取接口返回列表的**实际长度**，不使用语义未确认的 `FriendInfo.friend_num`，
  也不显示好友上限。
- 每行依次是 `viewer_id`、昵称、`Lv.等级`、`最近登录 时间`、`战力 total_power`。
- `last_login_time` 按 **Asia/Shanghai** 转成 `YYYY-MM-DD HH:MM`；字段缺失或时间非法时
  显示「未知」。
- 列表顺序与接口返回一致；首版只输出文字，不出图片表格。
- 列表数据不写数据库、不做缓存、不定时刷新、不推送；每次指令都重新请求接口。

## 账号与权限

- 所有好友指令（查询与写操作）只用每次消息发送者的 QQ 找**默认绑定账号**，不解析 @ 作为
  目标，也不支持查询或操作别人绑定的账号。
- 消息 @ 了其他群成员（不含 @bot 和 @全体成员）时，指令会被拒绝并提示只操作本人账号，
  不会发出游戏请求。**这条提示只对实际到达插件的消息生效**：HoshinoBot 宿主在进入响应链
  之前会按 `_addressed_elsewhere` 跳过“@ 了别人且未 @ 本 bot”的群消息
  （`hoshino/msghandler.py`），这类消息插件收不到、也不会回复；只有消息同时 @ 了别人和本
  bot（或 @全体成员）时才会到达插件并被拒绝。
- 写命令的目标只能是 13 位数字 `viewer_id`，不能通过 @ 别人或昵称指定目标。
- 没有绑定账号时提示先绑定（发送【绑定账号帮助】查看绑定方式），不调用游戏接口。
- 好友指令不需要群管理权限，群成员都可以操作自己的账号。

## 平台限制

首版好友功能（查询与写操作）**只支持 B服 / 渠道服**。默认账号是台服时，指令会直接回复
“当前好友功能只支持 B服/渠道服”，不会调用游戏接口。pcr-account 的 `重登pcr` 不受此限制，
按 pcr-account 现有平台能力工作。

## 登录与顶号

- 查询与写操作统一通过 pcr-account 的 `AccountService.query(account)` **默认路径**获取客户端：
  有效的共享登录会话会被复用，没有会话时按正常流程登录；**绝不传 `is_force=True`**。
- 共享会话被顶号（`SessionTakenOverError`）或请求中遇到会话失效（`SessionExpiredError`）时，
  两者给同一条会话失效提示，都不自动强制重登，而是提示用户：若已退出游戏，发送【重登pcr】
  后重试。否则请等游戏下线后再试。
- 只有用户明确发送 pcr-account 的 `重登pcr` 才会强制重登；该指令会顶掉正在游戏中的玩家，
  不做二次确认。
- 登录可能触发 B 站过码通知，沿用 pcr-account 现有的过码通知通道，本插件不新增通知机制。
- 游戏维护时，pcr-account 的客户端抛出 `MaintenanceError`（有开服时间时附带开服时间）。
  本插件不把维护当作会话失效，不触发重登、续期或过码；查询与写命令都直接返回其可读维护
  文案（不加“查询失败/操作失败”前缀），日志只记一行 WARNING，不输出 ERROR 堆栈。维护文案
  的具体格式由 pcr-account 的 `MaintenanceError` 负责。
- 网络错误或普通 API 错误不会伪装成功：可读错误会回给用户，异常堆栈记入日志。

## 帮助入口

本插件**不注册 `好友帮助`**；帮助说明来自 Service 的 `help_`，由宿主自带帮助命令展示：

- `帮助pcr好友`：bundle `pcr好友` 的服务列表；
- `帮助好友`：服务 `好友` 的完整说明。

## 仍待实测的方向映射

`friend/pending_list` 与 `friend/request_list` 的收发方向还没有真实账号验证。首版按字面含义
假设：

- “待我确认的申请” → `friend_pending_list` 的 `pending_list`；
- “我发出的申请” → `friend_request_list` 的 `request_list`。

方向集中在 `friends/queries.py` 的 `INCOMING_ENDPOINT` / `OUTGOING_ENDPOINT` 两个常量里；
工单 06 用真实账号只读冒烟若发现方向相反，只对调这两个常量并回归测试即可。写操作的真实验证
由用户手动完成，自动化测试不拿真实账号做写操作。

## 开发与测试

测试全部离线运行：使用假账号服务、假客户端、假响应与最小 hoshino/nonebot 桩，不启动完整
bot、不连数据库与游戏服、不联网、不使用真实凭据。

```bash
# 在仓库根目录；把 /path/to/pcr-account/lib 换成你的本地 pcr-account checkout
PYTHONPATH=/path/to/pcr-account/lib python -m pytest
```

覆盖范围：三条查询与五条写命令的命令名/别名、群聊/私聊入口、默认账号解析、无绑定、台服拒绝、
@ 别人拒绝（消息到达插件时）、会话顶号/会话失效提示、13 位数字目标校验（缺失/非法/附带额外
纯文本参数/多个目标时不发请求）、
每条写命令只发一个带正确 `target_viewer_id` 的请求且不传 `is_force=True`、写成功/失败文案与
日志、列表数量/字段格式/空列表、时间格式、方向映射、每条命令只发一个请求且不缓存、游戏维护
时的可读文案与单行 WARNING（不写 ERROR 堆栈）、普通异常时日志记录异常。写操作不进行真实
账号调用，真实验证由工单 06 的人工步骤完成。

仓库结构：

```text
pcr-friends/
├── __init__.py          # Hoshino 插件入口（壳）
├── service.py           # Service("好友") + 群聊触发器 / 私聊全局命令
├── friends/
│   ├── queries.py       # 方向映射与三条查询
│   ├── writes.py        # 五条写命令表、13 位目标校验、写接口调用
│   ├── access.py        # 默认账号、平台限制、query() 默认路径共用入口
│   ├── texts.py         # 列表标题、字段格式、时间与错误提示
│   └── mentions.py      # @ 别人检测（@bot、@全体成员不算）
├── tests/
├── requirements.txt     # pcr-account 版本待工单 06 固定
└── requirements-dev.txt
```
