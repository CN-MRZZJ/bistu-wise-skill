<img src="assets/icon.svg" width="64" height="64" alt="">

# bistu-wise-skill

北京信息科技大学本科教务查询 Codex skill。支持个人课表、成绩、必修绩点、考试安排、教学周、校区、空闲教室和教务公告。

## 安装

将仓库克隆到 Codex 的用户技能目录。以 Windows PowerShell 的默认目录为例：

```powershell
git clone https://github.com/CN-MRZZJ/bistu-wise-skill.git "$HOME/.codex/skills/bistu-wise-skill"
```

可选择独立的 Python 版或基于上游 SDK 的 .NET 版。Python 版需要 Python 3.10 或更新版本，在仓库根目录运行：

```powershell
python -m pip install -r scripts/requirements.txt
python scripts/jwxt.py --help
```

### 查询必修绩点

```powershell
python scripts/jwxt.py gpa
```

Python 版的 `gpa` 命令使用现有教务登录配置，从个人学业进程报告读取 `requiredCourseGpa`（必修课平均学分绩点）和 `weightedAverageScore`（加权平均分）。数值以 JSON 字符串返回，保留教务系统的显示精度。该接口提供汇总值，逐门课程的计入情况需查看培养方案。

### 教室借用查询

借用前选教室的示例。查询沙河校区 2026 年 12 月 7 日第 3–4 节、容纳 20 人的候选教室：

```powershell
python scripts/jwxt.py borrow-rooms 10 2026-12-07 3 4 20
```

结果保留教室代码、学期、日期和节次，可供后续填写申请。该命令只读。

查询本人的历史借用记录及审批状态：

```powershell
python scripts/jwxt.py borrow-history
python scripts/jwxt.py borrow-history --term 2025-2026-2
```

.NET 版需要 .NET 10 SDK。两版的依赖初始化及凭据配置见 [SKILL.md](SKILL.md)。可在 Codex 中输入「`$bistu-wise-skill` 帮我查下周课表」或「`$bistu-wise-skill` 最近有什么教务公告」。

## 致谢

感谢 [ProjektMing/bistu-sdk](https://github.com/ProjektMing/bistu-sdk) 的作者和贡献者。.NET 版使用其 SDK 完成信息科大统一身份认证与教务查询，公告查询和独立 Python 版参考了其接口文档。
