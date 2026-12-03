package com.pzhutools.app.data

import java.time.DayOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneId
import java.time.temporal.TemporalAdjusters

object DemoData {

    fun dashboard(): DashboardData {
        val today = LocalDate.now()
        val now = LocalDateTime.now()
        val monday = today.minusWeeks(13)
            .with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY))
        val todayIndex = today.dayOfWeek.value

        fun at(days: Long, hour: Int, minute: Int = 0): Instant =
            LocalDateTime.of(today.plusDays(days), LocalTime.of(hour, minute))
                .atZone(ZoneId.systemDefault())
                .toInstant()

        val courses = buildList {
            add(course("高等数学 A2", "王老师", "明理楼 A301", 1, "1-2", "08:00-09:40", "1-16周"))
            add(course("大学物理", "李老师", "笃行楼 B204", 1, "3-4", "10:00-11:40", "1-16周"))
            add(course("数据结构", "陈老师", "致远楼 C402", 2, "1-2", "08:00-09:40", "1-16周"))
            add(course("大学体育（羽毛球）", "赵老师", "风雨操场", 2, "5-6", "14:00-15:40", "1-16周"))
            add(course("计算机网络", "刘老师", "致远楼 C305", 3, "3-4", "10:00-11:40", "1-16周"))
            add(course("大学英语", "周老师", "明理楼 B202", 3, "5-6", "14:00-15:40", "1-16周"))
            add(course("高等数学 A2", "王老师", "明理楼 A301", 4, "1-2", "08:00-09:40", "1-16周"))
            add(course("数据结构", "陈老师", "致远楼 C402", 4, "3-4", "10:00-11:40", "1-16周"))
            add(course("大学英语", "周老师", "明理楼 B202", 4, "5-6", "14:00-15:40", "1-16周"))
            add(course("操作系统", "孙老师", "致远楼 C401", 5, "1-2", "08:00-09:40", "1-16周"))
            add(
                course(
                    "数据结构实验", "陈老师", "实验楼 D203", 5, "3-4", "10:00-11:40", "3-16周",
                    source = "experimental", experiment = "实验三",
                ),
            )
            add(course("职业生涯规划", "何老师", "明理楼 A105", 6, "1-2", "08:00-09:40", "1-8周"))
        }

        val tasks = listOf(
            TaskItem(
                id = "work-1",
                kind = "work",
                title = "数据结构实验三：二叉树的遍历",
                status = "未提交",
                course = "数据结构",
                deadline = now.plusHours(8).atZone(ZoneId.systemDefault()).toInstant(),
                leftRaw = "剩余 8 小时",
                url = "https://mooc1.chaoxing.com/work/doHomeWorkNew?courseId=demo",
            ),
            TaskItem(
                id = "work-2",
                kind = "work",
                title = "大学物理章节测验（第 5 章）",
                status = "未开始",
                course = "大学物理",
                deadline = at(2, 23, 59),
                leftRaw = "剩余 2 天",
                url = "https://mooc1.chaoxing.com/work/doHomeWorkNew?courseId=demo",
            ),
            TaskItem(
                id = "work-3",
                kind = "work",
                title = "高等数学 A2 作业 7.3",
                status = "待重做",
                course = "高等数学 A2",
                deadline = at(1, 18),
                leftRaw = "剩余 1 天",
                url = "https://mooc1.chaoxing.com/work/doHomeWorkNew?courseId=demo",
            ),
            TaskItem(
                id = "work-4",
                kind = "work",
                title = "大学英语单元测试 Unit 6",
                status = "未提交",
                course = "大学英语",
                deadline = at(4, 22),
                leftRaw = "剩余 4 天",
                url = "https://mooc1.chaoxing.com/work/doHomeWorkNew?courseId=demo",
            ),
            TaskItem(
                id = "exam-1",
                kind = "exam",
                title = "计算机网络期中考试",
                status = "未开始",
                course = "计算机网络",
                deadline = at(6, 14, 30),
                leftRaw = "6 天后",
                url = "https://mooc1.chaoxing.com/exam-ans/exam/test/reVersionTestStartNew?courseId=demo",
            ),
        )

        val messages = listOf(
            MessageItem(
                id = "msg-1",
                title = "作业提交提醒",
                content = "《数据结构实验三：二叉树的遍历》将于今天 23:59 截止，请合理安排时间完成提交。",
                sender = "数据结构 · 陈老师",
                sentAt = now.minusHours(2).toString(),
                unread = true,
                url = "https://mooc1.chaoxing.com/work/doHomeWorkNew?courseId=demo",
            ),
            MessageItem(
                id = "msg-2",
                title = "课程调课通知",
                content = "本周五《操作系统》课程调整至实验楼 C401 上课，请同学们相互转告。",
                sender = "操作系统 · 孙老师",
                sentAt = now.minusHours(20).toString(),
                unread = true,
                url = "https://mooc1.chaoxing.com/",
            ),
            MessageItem(
                id = "msg-3",
                title = "期中教学检查",
                content = "学院将于第 15 周开展期中教学检查，请各班学习委员提前整理好作业与实验报告。",
                sender = "计算机学院教务办",
                sentAt = now.minusDays(1).toString(),
                unread = false,
                url = "https://www.pzhu.cn/",
            ),
            MessageItem(
                id = "msg-4",
                title = "图书馆闭馆通知",
                content = "因设备检修，图书馆三楼自习区本周六暂停开放，其他区域正常开放。",
                sender = "图书馆",
                sentAt = now.minusDays(2).toString(),
                unread = false,
                url = "https://www.pzhu.cn/",
            ),
        )

        val news = listOf(
            NewsItem(
                id = "news-1",
                title = "关于 2026 年寒假放假安排的通知",
                url = "https://www.pzhu.cn/xngg/tzgg.htm",
                publishedAt = today.toString(),
                department = "党政办公室",
                channel = "tzgg",
                snippet = "根据学校教学计划安排，现将 2026 年寒假放假时间及有关事项通知如下，请各单位提前做好工作安排。",
            ),
            NewsItem(
                id = "news-2",
                title = "我校学子在 2026 年中国大学生计算机设计大赛中获佳绩",
                url = "https://www.pzhu.cn/index/pdyw.htm",
                publishedAt = today.minusDays(1).toString(),
                department = "党委宣传部",
                channel = "pdyw",
                snippet = "近日，2026 年中国大学生计算机设计大赛全国总决赛落下帷幕，我校参赛团队获得一等奖 2 项、二等奖 3 项。",
            ),
            NewsItem(
                id = "news-3",
                title = "图书馆寒假借阅服务安排",
                url = "https://board.pzhu.cn/",
                publishedAt = today.minusDays(1).toString(),
                department = "图书馆",
                channel = "board",
                snippet = "寒假期间图书馆开放时间为每周二、周四 9:00—16:00，借阅图书可顺延至开学后两周内归还。",
            ),
            NewsItem(
                id = "news-4",
                title = "关于开展期末教学检查工作的通知",
                url = "https://www.pzhu.cn/xngg/tzgg.htm",
                publishedAt = today.minusDays(2).toString(),
                department = "教务处",
                channel = "tzgg",
                snippet = "为进一步规范教学秩序，提高教学质量，学校决定在第 15—16 周开展期末教学检查工作。",
            ),
            NewsItem(
                id = "news-5",
                title = "攀枝花学院 2027 届毕业生就业双选会邀请函",
                url = "https://board.pzhu.cn/",
                publishedAt = today.minusDays(3).toString(),
                department = "招生就业处",
                channel = "board",
                snippet = "学校拟定于 12 月 20 日举办 2027 届毕业生就业双选会，诚邀各用人单位来校选聘优秀毕业生。",
            ),
        )

        val sources = listOf(
            SourceItem("chaoxing-pending", "学习通待办", "chaoxing", "pending", 0, "", tasks.size),
            SourceItem("chaoxing-messages", "学习通消息", "chaoxing", "messages", 0, "", messages.size),
            SourceItem("pzhunews-pdyw", "攀大要闻", "pzhunews", "pdyw", 0, "", 1),
            SourceItem("pzhunews-tzgg", "通知公告", "pzhunews", "tzgg", 0, "", 2),
            SourceItem("pzhunews-board", "公告栏", "pzhunews", "board", 0, "", 2),
            SourceItem("jwci-schedule", "教务课表", "jwci", "schedule", 0, "", courses.size),
        )

        return DashboardData(
            tasks = tasks,
            messages = messages,
            news = news,
            courses = courses,
            sources = sources,
            semester = "2026—2027 学年秋季学期",
            week1Monday = monday,
            scheduleSource = "demo",
            scheduleUpdatedAt = now.toString(),
            online = false,
            lastSync = Instant.now(),
            error = null,
            needLogin = false,
        ).let { data ->
            // Keep the demo focused on the current day so the overview always has content.
            if (data.todayCourses.isEmpty()) {
                data.copy(
                    courses = data.courses + listOf(
                        course("自习与复盘", "—", "图书馆 4F", todayIndex, "1-2", "08:00-09:40", "1-16周"),
                    ),
                )
            } else {
                data
            }
        }
    }

    private fun course(
        name: String,
        teacher: String,
        room: String,
        dayIndex: Int,
        period: String,
        time: String,
        weeks: String,
        source: String = "theory",
        experiment: String = "",
    ): CourseItem = CourseItem(
        id = "$name-$dayIndex-$period",
        course = name,
        teacher = teacher,
        room = room,
        dayIndex = dayIndex,
        period = period,
        time = time,
        weeks = weeks,
        source = source,
        experiment = experiment,
    )
}
