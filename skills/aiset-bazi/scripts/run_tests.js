// 生产验证套件：对照万年历/天文事实核查排盘结果
'use strict';
const { execFileSync } = require('child_process');
const path = require('path');

const SCRIPT = path.join(__dirname, 'bazi_pan.js');

function run(args) {
  const out = execFileSync('node', [SCRIPT, ...args], { encoding: 'utf8', maxBuffer: 10 * 1024 * 1024 });
  return JSON.parse(out);
}

let pass = 0, failCount = 0;
function check(name, actual, expect) {
  const ok = JSON.stringify(actual) === JSON.stringify(expect);
  console.log(`${ok ? 'PASS' : 'FAIL'} | ${name}`);
  if (!ok) { failCount++; console.log('  期望:', JSON.stringify(expect), '\n  实际:', JSON.stringify(actual)); }
  else pass++;
}

// T1 基准：1990-06-15 12:30 惠东 → 庚午 壬午 辛亥 甲午（万年历核对）
const t1 = run(['--gender', 'male', '--year', '1990', '--month', '6', '--day', '15', '--hour', '12', '--minute', '30', '--city', '惠州市', '--district', '惠东县']);
check('T1 四柱(庚午壬午辛亥甲午)', [t1.pillars.year.ganZhi, t1.pillars.month.ganZhi, t1.pillars.day.ganZhi, t1.pillars.time.ganZhi], ['庚午', '壬午', '辛亥', '甲午']);
check('T1 农历(五月廿三)', t1.lunar.display, '一九九〇年五月廿三');
check('T1 真太阳时分钟为整数', /^\d{2}$/.test(t1.trueSolarTime.correctedTime.split(':')[1] && t1.trueSolarTime.correctedTime.split(' ')[1].split(':')[1]), true);
check('T1 区县回退地级市经度', [t1.meta.location.lngSource, t1.meta.location.lng], ['city', 114.4]);

// T2 节气/立春分界：2024-02-04 立春 16:26，前后年柱应不同
const t2a = run(['--gender', 'female', '--year', '2024', '--month', '2', '--day', '4', '--hour', '10', '--city', '北京市']);
const t2b = run(['--gender', 'female', '--year', '2024', '--month', '2', '--day', '4', '--hour', '18', '--city', '北京市']);
check('T2 立春前年柱(癸卯)', t2a.pillars.year.ganZhi, '癸卯');
check('T2 立春后年柱(甲辰)', t2b.pillars.year.ganZhi, '甲辰');

// T3 农历输入：农历1990五月廿三 → 公历1990-06-15，四柱同 T1
const t3 = run(['--gender', 'male', '--calendar', 'lunar', '--year', '1990', '--month', '5', '--day', '23', '--hour', '12', '--minute', '30', '--city', '惠州市']);
check('T3 农历转公历', t3.clockDate, '1990-06-15');
check('T3 四柱与T1一致', [t3.pillars.year.ganZhi, t3.pillars.month.ganZhi, t3.pillars.day.ganZhi], ['庚午', '壬午', '辛亥']);

// T4 闰月：2023闰二月初一（公历2023-03-22）
const t4 = run(['--gender', 'female', '--calendar', 'lunar', '--year', '2023', '--month', '2', '--day', '1', '--leap', 'true', '--hour', '10', '--city', '杭州市']);
check('T4 闰二月转公历(2023-03-22)', t4.clockDate, '2023-03-22');

// T5 真太阳时跨日：乌鲁木齐 2010-01-05 00:30 → 校正约前一日22:20，日柱回退
const t5 = run(['--gender', 'male', '--year', '2010', '--month', '1', '--day', '5', '--hour', '0', '--minute', '30', '--city', '乌鲁木齐市']);
check('T5 跨日(crossDay)', t5.trueSolarTime.crossDay, true);
const [d5, h5] = [t5.solarDate, t5.trueSolarTime.correctedTime.split(' ')[1]];
check('T5 日柱用校正后日期', d5, '2010-01-04');
check('T5 时柱为亥时(校正后22:2x)', t5.pillars.time.ganZhi.endsWith('亥'), true);

// T6 降级盘：无时辰
const t6 = run(['--gender', 'female', '--year', '1985', '--month', '8', '--day', '20', '--city', '成都市']);
check('T6 降级标记', t6.meta.degraded, true);
check('T6 时柱为null', t6.pillars.time, null);

// T7 归属校验：惠东县属于惠州市 → 无 warning；伪造归属 → warning
const t7 = run(['--gender', 'male', '--year', '1990', '--month', '6', '--day', '15', '--hour', '12', '--province', '广东省', '--city', '惠州市', '--district', '惠东县']);
check('T7 行政归属通过', t7.meta.location.divisionWarning, null);

// T8 喜用神与缺失：庚午 壬午 辛亥 甲午 → 无严格缺失、身弱、喜土金
check('T8 五行无缺失', t1.missing, []);
check('T8 日主身弱', t1.dayMaster.strengthCn, '身弱');
check('T8 喜用神[土金]', t1.favorable.xi, ['earth', 'metal']);

// T9 大运顺排（阳男）：壬午月后首步癸未
check('T9 首步大运(癸未)', t1.daYun[0].ganZhi, '癸未');

console.log(`\n结果: ${pass} 通过, ${failCount} 失败`);
process.exit(failCount > 0 ? 1 : 0);
