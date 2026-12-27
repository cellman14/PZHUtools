/** 演示数据（合成，不含真实账号与真实抓包内容），仅 ?demo=1 时使用。 */
import type {
  Course, Message, News, Schedule, SchemaPage, Status, StudyCandidate, StudyDetail, StudyOverview,
  StudyTeacherOverview, Todo, ToolRecord,
} from './api';
import { addDays, dateKey, pad2 } from './format';

function at(offsetDays: number, hour: number, minute: number): string {
  const date = addDays(new Date(), offsetDays);
  return `${dateKey(date)}T${pad2(hour)}:${pad2(minute)}:00`;
}

export const demoStatus: Status = {
  accounts: { chaoxing: 'logged_in', jwci: 'logged_in', zx: 'logged_in' },
  providers: [
    { id: 'chaoxing', label: '学习通', auth: 'cookies' },
    { id: 'jwci', label: '教务系统', auth: 'cookies' },
    { id: 'zx', label: '企业微信/智行', auth: 'token' },
  ],
  tools: 5,
  migration: { schema_version: 1, legacy_import_at: '2026-12-07T02:00:00+08:00' },
};

const examDate = addDays(new Date(), 3);

export const demoCountdownCard: SchemaPage = {
  type: 'page',
  blocks: [
    {
      type: 'list',
      items: [{
        title: '高等数学（A）',
        subtitle: `${examDate.getMonth() + 1} 月 ${examDate.getDate()} 日 · 09:00-11:00 · 明理楼 A302 · 12 号座`,
        meta: '1/3 场 · 点击选择',
        level: 'L1',
      }],
    },
    { type: 'countdown', target: at(3, 9, 0), label: '距离考试' },
  ],
};

export const demoTodos: Todo[] = [
  { id: 't1', title: '提交《数据结构》实验报告三', course: '数据结构', kind: 'work', status: '待提交', deadline: at(0, 23, 59), url: null, level: 'L1' },
  { id: 't2', title: '复习 Unit 6 听力并完成跟读', course: '大学英语（三）', kind: 'work', status: '待提交', deadline: at(0, 22, 0), url: null, level: 'L1' },
  { id: 't3', title: '计算机网络 第三章习题 3-1 ~ 3-12', course: '计算机网络', kind: 'work', status: '待提交', deadline: at(1, 12, 0), url: null, level: 'L1' },
  { id: 't4', title: '概率论作业 5.1 ~ 5.8', course: '概率论', kind: 'work', status: '待提交', deadline: at(3, 23, 59), url: null, level: 'L1' },
  { id: 't5', title: '软件工程课程设计组队报名', course: '软件工程', kind: 'work', status: '待提交', deadline: at(9, 23, 59), url: null, level: 'L1' },
  { id: 't6', title: '提交体育免测申请', course: '体育', kind: 'work', status: '已逾期', deadline: at(-3, 23, 59), url: null, level: 'L1' },
];

export const demoMessages: Message[] = [
  { id: 'm1', title: '李慧 发布《数据结构》实验四通知', sender: '学习通知', sent_at: at(0, 10, 30), unread: true, summary: '实验四（图的遍历）已发布，请在 12 月 12 日 23:59 前提交。报告需包含邻接表构建、DFS 与 BFS 遍历序列与复杂度分析。', url: 'https://example.com/messages/m1', level: 'L1' },
  { id: 'm2', title: '2026-2027 学年第二学期选课预通知', sender: '教务通知', sent_at: at(-1, 16, 20), unread: true, summary: '第二学期选课将于 12 月 15 日 12:00 开放，分三轮进行。请提前核对培养方案中的学分要求。', url: 'https://example.com/messages/m2', level: 'L1' },
  { id: 'm3', title: '图书馆座位预约系统维护通知', sender: '图书馆', sent_at: at(-1, 9, 5), unread: true, summary: '12 月 9 日 00:00 – 06:00 系统进行例行维护，期间无法预约与签到。已预约座位自动保留。', url: 'https://example.com/messages/m3', level: 'L1' },
  { id: 'm4', title: '《计算机网络》第三次作业已批改', sender: '陈立', sent_at: at(-2, 15, 0), unread: false, summary: '第三次作业已批改完成，平均分 82.4。第 3-7 题失分较多，课上会集中讲解。', url: 'https://example.com/messages/m4', level: 'L1' },
];

export const demoNews: News[] = [
  { id: 'n1', channel: 'tzgg', title: '关于 2026-2027 学年第二学期选课工作的通知', url: 'https://www.pzhu.cn/', published_at: dateKey(new Date()), department: '教务处', summary: '选课分三轮进行。', content_text: '各位同学：\n2026-2027 学年第二学期选课分三轮进行，请按通知时间登录教务系统完成选课。', attachments: [], images: [], pdf_url: '', level: 'L0' },
  { id: 'n2', channel: 'pdyw', title: '冬季校园招聘会将于 12 月 18 日举行', url: 'https://www.pzhu.cn/', published_at: dateKey(addDays(new Date(), -1)), department: '招生就业处', summary: '86 家企业参会。', content_text: '本次冬季校园招聘会共有 86 家企业参会，涵盖信息技术、智能制造、教育等行业。', attachments: [], images: [], pdf_url: '', level: 'L0' },
  { id: 'n3', channel: 'board', title: '图书馆元旦开放时间调整', url: 'https://board.pzhu.cn/', published_at: dateKey(addDays(new Date(), -2)), department: '图书馆', summary: '开放时间见馆内公告。', content_text: '元旦期间图书馆开放时间调整如下：1 月 1 日 09:00—17:00，1 月 2 日起恢复正常。', attachments: [], images: [], pdf_url: '', level: 'L0' },
];

const RAW: Array<[number, string, string, string, string, string]> = [
  [1, '08:00-09:40', '第一节', '高等数学（A）', '张明远', '明理楼 A302'],
  [1, '10:10-11:50', '第三节', '数据结构', '李慧', '信息楼 B205'],
  [1, '15:00-16:40', '第五节', '软件工程', '吴凡', '信息楼 B210'],
  [2, '08:00-09:40', '第一节', '大学英语（三）', '王倩', '外语楼 C101'],
  [2, '10:10-11:50', '第三节', '数据结构', '李慧', '信息楼 B205'],
  [2, '15:00-16:40', '第五节', '计算机网络', '陈立', '信息楼 B401'],
  [2, '17:00-18:40', '第七节', '体育（羽毛球）', '刘洋', '体育馆'],
  [2, '19:00-20:40', '第九节', '人工智能导论', '郑楠', '信息楼 B108'],
  [3, '08:00-09:40', '第一节', '概率论与数理统计', '赵敏', '明理楼 A201'],
  [3, '10:10-11:50', '第三节', '操作系统', '周涛', '信息楼 B307'],
  [3, '15:00-16:40', '第五节', '中国近现代史纲要', '孙浩', '明理楼 A105'],
  [4, '08:00-09:40', '第一节', '高等数学（A）', '张明远', '明理楼 A302'],
  [4, '10:10-11:50', '第三节', '计算机网络', '陈立', '信息楼 B401'],
  [4, '19:00-20:40', '第九节', '人工智能导论', '郑楠', '信息楼 B108'],
  [5, '08:00-09:40', '第一节', '大学英语（三）', '王倩', '外语楼 C101'],
  [5, '10:10-11:50', '第三节', '软件工程', '吴凡', '信息楼 B210'],
  [5, '17:00-18:40', '第七节', '体育（羽毛球）', '刘洋', '体育馆'],
];

const monday = new Date();
monday.setDate(monday.getDate() - ((monday.getDay() || 7) - 1));
monday.setHours(0, 0, 0, 0);
const week1 = addDays(monday, -13 * 7);

const weekly = RAW.map(([day, time, period, course, teacher, room]) => ({
  week: 14,
  day_index: day,
  date: dateKey(addDays(monday, day - 1)),
  time,
  period,
  course: `${course} · ${teacher}`,
  room,
}));

export const demoSchedule: Schedule = {
  semester: '2026 秋季学期',
  week1_monday: dateKey(week1),
  weekly,
  daily: weekly,
  reason: null,
  level: 'L1',
};

export const demoCourses: Course[] = Array.from(new Set(RAW.map((row) => row[3]))).map((name, index) => {
  const row = RAW.find((item) => item[3] === name)!;
  return {
    id: `demo-course-${index}`,
    name,
    teacher: row[4],
    room: row[5],
    weekday: row[0],
    periods: row[2],
    weeks: '1-18',
    level: 'L1',
  };
});

export const demoTools: ToolRecord[] = [
  {
    id: 'pzhutools/timetable', name: '课表', version: '1.0.0', api: 1, state: 'enabled',
    summary: '周课表、当前周次与今日课程',
    capabilities: { data: ['schedule'], ui: ['page'] },
    pages: [{ name: 'index', title: '课表' }],
  },
  {
    id: 'pzhutools/tasks', name: '待办', version: '1.0.0', api: 1, state: 'enabled',
    summary: '待办列表、状态与截止倒计时',
    capabilities: { data: ['todo'], ui: ['page'] },
    pages: [{ name: 'index', title: '待办' }],
  },
  {
    id: 'pzhutools/inbox', name: '收件箱', version: '1.0.0', api: 1, state: 'enabled',
    summary: '消息列表与未读数',
    capabilities: { data: ['message'], ui: ['page'] },
    pages: [{ name: 'index', title: '收件箱' }],
  },
  {
    id: 'pzhutools/news', name: '校园公告', version: '1.0.0', api: 1, state: 'enabled',
    summary: '公告频道筛选与手动刷新',
    capabilities: { data: ['news'], ui: ['page'] },
    pages: [{ name: 'index', title: '校园公告' }],
  },
  {
    id: 'cellman14/exam-countdown', name: '考试倒计时', version: '0.2.0', api: 1, state: 'enabled',
    source: 'community',
    summary: '智行考务 + 教务考试安排 + 手动考试统一倒计时，首页卡片，考前提醒',
    capabilities: { data: ['schedule', 'exam'], storage: ['kv'], jobs: true, notify: true, ui: ['page', 'card'] },
    pages: [{ name: 'index', title: '考试倒计时' }, { name: 'card', title: '考试倒计时' }],
  },
  {
    id: 'pzhutools/toolbox', name: '格式转换', version: '0.1.0', api: 1, state: 'enabled',
    source: 'community',
    summary: 'Word / Excel / HTML / TXT 与 Markdown 互转，全部在浏览器内完成',
    capabilities: { ui: ['iframe'] },
    presentation: { label: '格式转换', group: 'platform', icon: 'convert', order: 40 },
  },
];

const demoSummary = {
  course_id: '254655578',
  class_id: '152971240',
  name: 'JAVA WEB应用开发实训',
  task_total: 86,
  task_done: 52,
  task_percent: 60,
  task_rank: 35,
  class_size: 43,
  sign_total: 2,
  sign_attended: 2,
  sign_absent: 0,
  sign_percent: 100,
  work_total: 14,
  work_done: 13,
  work_score: 93.8,
  scanned_at: '2026-12-09T06:00:00+08:00',
  ended: false,
  level: 'L1' as const,
};

export const demoStudyOverview: StudyOverview = {
  scanned_at: demoSummary.scanned_at,
  items: [demoSummary],
  level: 'L1',
};

export const demoStudyCandidates: StudyCandidate[] = [
  {
    course_id: demoSummary.course_id, class_id: demoSummary.class_id, name: demoSummary.name,
    teacher: '张会', ended: false, status: 'active', scanned_at: demoSummary.scanned_at,
    task_total: demoSummary.task_total, task_done: demoSummary.task_done, task_percent: demoSummary.task_percent,
    task_rank: demoSummary.task_rank, class_size: demoSummary.class_size,
    sign_total: demoSummary.sign_total, sign_attended: demoSummary.sign_attended, sign_percent: demoSummary.sign_percent,
    work_total: demoSummary.work_total, work_done: demoSummary.work_done, work_score: demoSummary.work_score,
    in_term: true, level: 'L1',
  },
  {
    course_id: 'demo-2', class_id: 'demo-class-2', name: '数据结构', teacher: '张会',
    ended: false, status: 'completed', scanned_at: demoSummary.scanned_at,
    task_total: 30, task_done: 30, task_percent: 100, task_rank: 5, class_size: 40,
    sign_total: 8, sign_attended: 8, sign_percent: 100,
    work_total: 6, work_done: 6, work_score: 92.5, in_term: false, level: 'L1',
  },
  {
    course_id: 'demo-3', class_id: 'demo-class-3', name: '大学物理', teacher: '张会',
    ended: true, status: 'ended', scanned_at: demoSummary.scanned_at,
    task_total: 24, task_done: 24, task_percent: 100, task_rank: 2, class_size: 38,
    sign_total: 6, sign_attended: 6, sign_percent: 100,
    work_total: 4, work_done: 4, work_score: 88, in_term: false, level: 'L1',
  },
];

const demoHabit = {
  teacher: '张会',
  total: 2,
  courses: [demoSummary.name],
  methods: [{ label: '二维码签到', count: 1 }, { label: '手势签到', count: 1 }],
  statuses: [{ label: '已签', count: 2 }],
  phases: [{ label: '课前', count: 1 }, { label: '课中', count: 1 }],
  typical_before_minutes: 5,
  typical_during_minutes: 12,
  typical_after_minutes: null,
  common_starts: [{ label: '10:12', count: 1 }, { label: '10:15', count: 1 }],
  weekdays: [{ label: '周一', count: 1 }, { label: '周二', count: 1 }],
  periods: [{ label: '上午', count: 2 }],
  last: at(-7, 10, 12),
  average_gap_days: 7.0,
  recent: [
    { name: '第十次课签到', course: demoSummary.name, started_at: at(-14, 10, 5), status: '已签', sign_type: '二维码签到', timing_phase: '课前', timing_minutes: 5 },
    { name: '第十一次课签到', course: demoSummary.name, started_at: at(-7, 10, 12), status: '已签', sign_type: '手势签到', timing_phase: '课中', timing_minutes: 12 },
  ],
  level: 'L1' as const,
};

export const demoStudyDetail: StudyDetail = {
  summary: demoSummary,
  sign_records: [],
  task_points: [
    { chapter: 'maven', label: '1.1', name: 'Maven安装.mp4', kind: '视频', status: '未完成', duration: '5.6分钟', watched: '0.0分钟', complete_time: '', level: 'L1' },
    { chapter: 'maven', label: '1.2', name: 'jdk的安装.mp4', kind: '视频', status: '已完成', duration: '4.0分钟', watched: '4.0分钟', complete_time: '2026-12-01 20:14', level: 'L1' },
  ],
  warnings: [],
  habits: [demoHabit],
  level: 'L1',
};

demoStudyDetail.sign_records = [
  { active_id: '1', name: '第十次课签到', teacher: demoHabit.teacher, started_at: at(-14, 10, 5), status: '已签', sign_type: '二维码签到', timing_phase: '课前', timing_minutes: 5, level: 'L1' },
  { active_id: '2', name: '第十一次课签到', teacher: demoHabit.teacher, started_at: at(-7, 10, 12), status: '已签', sign_type: '手势签到', timing_phase: '课中', timing_minutes: 12, level: 'L1' },
];

export const demoStudyTeachers: StudyTeacherOverview = {
  habits: [demoHabit],
  courses: demoStudyCandidates.length,
  sign_total: 2,
  unmatched: 0,
  level: 'L1',
};
