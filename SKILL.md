---
name: bistu-wise-skill
description: 查询北京信息科技大学（BISTU、北信科）本科教务系统的个人课表、成绩、必修绩点、考试、教学周、空闲教室、借用候选教室和教务公告。适用于“今天有什么课”“我的必修绩点是多少”“最近一场考试在哪”“上学期成绩”“明天第 3–4 节哪里有空教室”“选一间 20 人能借用的教室”“最近有选课通知吗”等问题。
---

# BISTU 本科教务查询

从本文件所在目录运行 `dotnet run --file scripts/jwxt.cs -- <查询参数>` 或 `python scripts/jwxt.py <查询参数>`。两版使用相同的凭据设置并返回 JSON。必修绩点、借用候选教室和历史记录查询使用 Python 版，其余命令两版均支持。Python 版部分响应字段保留教务 API 的原始类型和名称。首次运行按下文准备对应依赖。

使用用户本人授权的校内账号。在执行进程中读取 `BISTU_USERNAME` 和 `BISTU_PASSWORD`。支持 T3 Code 的环境中，缺少凭据时用安全凭据工具收集，再仅向查询进程注入。禁止将凭据放进普通聊天、命令参数、项目文件或日志。每次命令独立登录，重复使用本轮已经取得的查询结果。认证失败时停止自动重试，以免锁定账号。

| 查询参数 | 用途 |
| --- | --- |
| `terms` | 查学期列表。按当前学期标记选择默认学期。 |
| `weeks TERM` | 查该学期的教学周和实际起止日期。 |
| `campuses TERM` | 查该学期个人排课校区及代码。 |
| `schedule TERM CAMPUS [WEEK]` | 查指定周课表。省略周次时查询整个学期。 |
| `grades [TERM]` | 查指定学期或当前学期的个人成绩。 |
| `gpa` | Python 版。读取个人学业进程报告的必修课平均学分绩点和加权平均分。 |
| `exams TERM` | 查已安排、未安排的个人考试。 |
| `announcements` | 查学生教务首页公告及未读数。 |
| `rooms CAMPUS DATE FIRST_SECTION LAST_SECTION [MIN_SEATS] [PAGE]` | 查指定校区、日期和连续节次的空教室。日期用 YYYY-MM-DD，默认至少 1 座，第一页。 |
| `borrow-rooms CAMPUS DATE FIRST_SECTION LAST_SECTION PEOPLE [PAGE]` | Python 版。按单日、连续节次和实际使用人数查询借用候选教室，保留原始教室记录，并附带对应学期和节次。 |
| `borrow-history [--term TERM] [--page PAGE]` | Python 版。查当前账号的教室借用记录，默认跨学期查询第一页。 |

- **日期和学期**。用北京时间解释“今天”“明天”“本周”。日期查课表时，用校历返回的起止日期定位周次。日期落在学期之外时，先核对相邻学期。当前学期缺失或“上学期”是否指小学期会改变结果时，用学期名称确认范围。
- **课表**。用户指定校区时查该校区。未指定时覆盖该学期所有个人排课校区，合并重复记录。按日期查询时按星期和教学周筛选，按上课时间或节次排序。只有具备对应日期信息的课程才放进当天时间表。时间缺失时保留节次。
- **考试**。按日期和起始时间排序已安排的考试。“最近一场”默认找尚未结束的考试。给出课程、日期、时间、考场和座位。单独说明待安排或带资格备注的记录。
- **成绩**。给出学期、课程、成绩、学分和通过状态。原样保留等级成绩及空值。只有用户要求且规则明确时才计算汇总值。
- **必修绩点**。用 `gpa` 读取教务汇总值。若某项未返回，说明该项缺失。这个报告接口未返回逐门计入名单。
- **公告**。按用户关注的主题筛选公告。有发布日期时按时间倒序列出，给出标题、日期及教务返回的链接。未读总数使用接口返回的 `unreadCount`。只有单条公告带已读状态时才逐条标注。
- **空教室**。明确校区、日期和起止节次。可以先用个人排课校区匹配用户提供的校区名称。用户给的是钟点时，只有确认该校区相应节次后才转换。按用户意图取所需页数，并给出教室、教学楼、座位数及实际查询范围。结果反映查询时的可用情况。
- **借用选教室**。使用 `borrow-rooms` 获取候选，展示教室、座位数和查询时间。需要后续填写申请时，保留所选行的原始字段。此命令只查询候选教室，申请资格和审批结果以教务系统为准。
- **借用历史**。使用 `borrow-history` 查询自己的记录，按需筛选学期。展示借用日期、时段、教室和教务端审核状态 `SHZT_DISPLAY`。
- **错误与空结果**。脚本退出码 2 表示参数或凭据缺失问题，退出码 1 表示查询失败。仅在成功响应中确认某范围内无记录。

## 首次运行

### Python

需要 Python 3.10 或更新版本。安装依赖后可以直接调用。

```powershell
python -m pip install -r scripts/requirements.txt
python scripts/jwxt.py --help
```

### .NET

需要 .NET 10 SDK、Git 和首次获取依赖时的网络。若 `scripts/.bistu-sdk/src/Bistu.Jwxt/ProjektMing.Bistu.Jwxt.csproj` 尚不存在，从本 skill 根目录依次运行以下命令，每步成功后再继续。使用固定提交以保证接口匹配。

```powershell
git init scripts/.bistu-sdk
git -C scripts/.bistu-sdk fetch --depth 1 https://github.com/ProjektMing/bistu-sdk.git 65536dfe14333bf0b31ea0d42e9848fb9394560d
git -C scripts/.bistu-sdk checkout --detach FETCH_HEAD
dotnet run --file scripts/jwxt.cs -- --help
```

接口依据见 [固定版本的 BISTU API 文档](https://github.com/ProjektMing/bistu-sdk/blob/65536dfe14333bf0b31ea0d42e9848fb9394560d/docs/api.md)。
