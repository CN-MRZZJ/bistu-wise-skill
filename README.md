<img src="assets/icon.svg" width="64" height="64" alt="">

# bistu-wise-skill

北京信息科技大学本科教务查询 Codex skill。支持个人课表、成绩、考试安排、教学周、校区、空闲教室和教务公告。

## 安装

将仓库克隆到 Codex 的用户技能目录。以 Windows PowerShell 的默认目录为例：

```powershell
git clone https://github.com/CN-MRZZJ/bistu-wise-skill.git "$HOME/.codex/skills/bistu-wise-skill"
```

首次运行需要 Git、.NET 10 SDK 和网络连接。依赖初始化及凭据配置见 [SKILL.md](SKILL.md)。可在 Codex 中输入「`$bistu-wise-skill` 帮我查下周课表」或「`$bistu-wise-skill` 最近有什么教务公告」。
