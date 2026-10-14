#!/usr/bin/env node
/**
 * 八字排盘生产级脚本
 *
 * 能力（对应项目 README L78-80 的生产化要求）：
 *   1. 精确公历/农历互转 —— lunar-javascript（1900-2100，含闰月/大小月/节气到秒）
 *   2. 万年历级四柱 —— EightChar 按节气/立春分界，日柱为万年历口径
 *   3. 精确时区处理 —— 真太阳时（经度差 + Spencer 均时差），出生地覆盖全国省市县
 *
 * 用法：
 *   node bazi_pan.js --gender male --calendar solar \
 *     --year 1990 --month 6 --day 15 --hour 12 --minute 30 \
 *     --province 广东省 --city 惠州市 --district 惠东县 [--sect 2]
 *
 *   农历：--calendar lunar --year 1990 --month 5 --day 23 [--leap true]
 *   未知时辰：省略 --hour（输出降级盘 degraded=true）
 * 输出：JSON（stdout）
 */
'use strict';

const fs = require('fs');
const path = require('path');

let Solar, Lunar;
try {
  ({ Solar, Lunar } = require('lunar-javascript'));
} catch (e) {
  fail('缺少依赖 lunar-javascript，请先执行: cd scripts && npm install');
}
let CHINA_LOCATION = null;
try {
  CHINA_LOCATION = require('china-location/dist/location.json');
} catch (e) {
  /* china-location 未安装时降级：跳过行政归属校验 */
}

/* ============ 常量表 ============ */

const GAN = ['甲', '乙', '丙', '丁', '戊', '己', '庚', '辛', '壬', '癸'];
const ZHI = ['子', '丑', '寅', '卯', '辰', '巳', '午', '未', '申', '酉', '戌', '亥'];

const GAN_WUXING = { 甲: 'wood', 乙: 'wood', 丙: 'fire', 丁: 'fire', 戊: 'earth', 己: 'earth', 庚: 'metal', 辛: 'metal', 壬: 'water', 癸: 'water' };
const ZHI_WUXING = { 子: 'water', 丑: 'earth', 寅: 'wood', 卯: 'wood', 辰: 'earth', 巳: 'fire', 午: 'fire', 未: 'earth', 申: 'metal', 酉: 'metal', 戌: 'earth', 亥: 'water' };

/** 地支藏干（本气, 中气, 余气），与 references/bazi-rules.md 藏干表一致 */
const ZHI_HIDE = {
  子: ['癸'], 丑: ['己', '癸', '辛'], 寅: ['甲', '丙', '戊'], 卯: ['乙'],
  辰: ['戊', '乙', '癸'], 巳: ['丙', '庚', '戊'], 午: ['丁', '己'], 未: ['己', '丁', '乙'],
  申: ['庚', '壬', '戊'], 酉: ['辛'], 戌: ['戊', '辛', '丁'], 亥: ['壬', '甲'],
};
const HIDE_WEIGHT = [1.0, 0.5, 0.3]; // 本气/中气/余气
const MONTH_QI_BOOST = 1.5;          // 月支本气额外加权（月令当旺）

const WX_CN = { wood: '木', fire: '火', earth: '土', metal: '金', water: '水' };
const WX_ORDER = ['wood', 'fire', 'earth', 'metal', 'water'];

/** 五行生克：GENERATES[a]=a 所生；OVERCOMES[a]=a 所克 */
const GENERATES = { wood: 'fire', fire: 'earth', earth: 'metal', metal: 'water', water: 'wood' };
const OVERCOMES = { wood: 'earth', earth: 'water', water: 'fire', fire: 'metal', metal: 'wood' };

/* ============ 工具函数 ============ */

function fail(msg) {
  process.stdout.write(JSON.stringify({ ok: false, error: msg }, null, 2));
  process.exit(1);
}

function parseArgs(argv) {
  const args = {};
  for (let i = 2; i < argv.length; i++) {
    if (!argv[i].startsWith('--')) continue;
    const key = argv[i].slice(2);
    const next = argv[i + 1];
    if (next === undefined || next.startsWith('--')) { args[key] = 'true'; continue; }
    args[key] = next;
    i++;
  }
  return args;
}

const opt = (s) => (s || '').trim();

/** 地名规范化：剥离行政后缀，用于 CSV 匹配 */
function normName(s) {
  return opt(s)
    .replace(/维吾尔|回族|壮族|哈萨克|柯尔克孜|傣族|景颇|傈僳|藏族|苗族|侗族|彝族|蒙古|族/g, '')
    .replace(/特别行政区|自治区|自治州|自治县|地区|林区|盟/g, '')
    .replace(/[省市县区旗]/g, '')
    .replace(/\s+/g, '');
}

/** 在 CSV 中查找经度：优先区县(级市/县) → 地级市 → 省会 */
function resolveLongitude(province, city, district) {
  const csvPath = path.join(__dirname, '..', 'references', 'city-longitude.csv');
  let rows;
  try {
    rows = fs.readFileSync(csvPath, 'utf8').split(/\r?\n/).filter(Boolean).slice(1)
      .map((line) => { const [p, c, lng] = line.split(','); return { p: normName(p), c: normName(c), lng: parseFloat(lng), rawP: p, rawC: c }; });
  } catch (e) { fail('无法读取 city-longitude.csv: ' + csvPath); }

  const tryMatch = (pred, source) => {
    const hit = rows.find(pred);
    return hit ? { lng: hit.lng, source, label: `${hit.rawP}${hit.rawC}` } : null;
  };
  const dn = normName(district), cn = normName(city), pn = normName(province);

  if (dn) {
    const scope = cn ? rows.filter((r) => r.p === pn) : rows;
    let hit = tryMatch((r) => r.c === dn, 'district');
    if (!hit) hit = tryMatch((r) => r.c.includes(dn) || dn.includes(r.c), 'district-fuzzy');
    if (hit) return hit;
  }
  if (cn) {
    let pool = pn ? rows.filter((r) => r.p === pn) : rows;
    let hit = tryMatch((r) => pool.includes(r) && r.c === cn, 'city');
    if (!hit) hit = tryMatch((r) => pool.includes(r) && (r.c.includes(cn) || cn.includes(r.c)), 'city-fuzzy');
    if (hit) return hit;
  }
  if (pn) {
    // 省会（各表首行即省会/首府）
    let hit = tryMatch((r) => r.p === pn, 'province-capital');
    if (hit) return hit;
  }
  return null;
}

/** 行政归属校验（china-location）：区县是否属于所给地级市 */
function verifyDivision(province, city, district) {
  const result = { verified: false, warning: null };
  if (!CHINA_LOCATION) return result;
  try {
    const pn = opt(province), cn = opt(city), dn = opt(district);
    let prov = null;
    if (pn) {
      const key = Object.keys(CHINA_LOCATION).find((k) => normName(CHINA_LOCATION[k].name) === normName(pn));
      if (!key) { result.warning = `省级「${pn}」未在行政区划数据中找到，请核对名称`; return result; }
      prov = CHINA_LOCATION[key];
    }
    let cityNode = null;
    if (cn) {
      const pool = prov ? prov.cities : null;
      const scan = (cities) => Object.values(cities || {}).find((c) => normName(c.name) === normName(cn) || normName(c.name).includes(normName(cn)) || normName(cn).includes(normName(c.name)));
      cityNode = pool ? scan(pool) : (prov ? scan(prov.cities) : null);
      if (!cityNode && !prov) {
        for (const k of Object.keys(CHINA_LOCATION)) { const f = scan(CHINA_LOCATION[k].cities); if (f) { cityNode = f; prov = CHINA_LOCATION[k]; break; } }
      }
      if (!cityNode) { result.warning = `城市「${cn}」未找到，请核对（如直轄市请省级与城市同名传入）`; return result; }
    }
    if (dn && cityNode) {
      const ds = Object.values(cityNode.districts || {}).map(normName);
      const d = normName(dn);
      if (!ds.includes(d) && !ds.some((x) => x.includes(d) || d.includes(x))) {
        result.warning = `区县「${dn}」不属于${(prov && prov.name) || ''}${(cityNode.name) || ''}，请核对`;
        return result;
      }
    }
    result.verified = true;
    result.warning = null;
  } catch (e) { /* 校验失败不阻塞排盘 */ }
  return result;
}

/* ---- 真太阳时（纯civil算术，不依赖环境时区） ---- */

const MDAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
const isLeapY = (y) => (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;
const daysInMonth = (y, m) => (m === 2 && isLeapY(y) ? 29 : MDAYS[m - 1]);
const dayOfYear = (y, m, d) => { let n = d; for (let i = 1; i < m; i++) n += daysInMonth(y, i); return n; };

/** Spencer 均时差（分钟），输入公历年月日 */
function equationOfTime(y, m, d) {
  const B = (2 * Math.PI * (dayOfYear(y, m, d) - 81)) / 364;
  return 9.87 * Math.sin(2 * B) - 7.53 * Math.cos(B) - 1.5 * Math.sin(B);
}

/** 将 civil 时间戳偏移 min 分钟（四舍五入到整分钟，处理跨日/跨月/跨年） */
function addMinutes(y, mo, d, h, mi, min) {
  let total = Math.round((h * 60 + mi) + min);
  let dayShift = Math.floor(total / 1440);
  total -= dayShift * 1440;
  let dd = d + dayShift;
  let mm = mo, yy = y;
  while (dd > daysInMonth(yy, mm)) { dd -= daysInMonth(yy, mm); if (++mm > 12) { mm = 1; yy++; } }
  while (dd < 1) { if (--mm < 1) { mm = 12; yy--; } dd += daysInMonth(yy, mm); }
  return { year: yy, month: mm, day: dd, hour: Math.floor(total / 60), minute: total % 60 };
}

/**
 * 真太阳时校正。EoT 用迭代一次（跨日时用新日期重算）。
 * 返回 null（缺参数）或校正明细。
 */
function applyTrueSolarTime(y, mo, d, h, mi, lng) {
  const lngOffset = (lng - 120) * 4; // 分钟
  const eot1 = equationOfTime(y, mo, d);
  const step1 = addMinutes(y, mo, d, h, mi, lngOffset + eot1);
  const eot2 = equationOfTime(step1.year, step1.month, step1.day);
  const correction = lngOffset + eot2;
  const t = addMinutes(y, mo, d, h, mi, correction);
  const crossDay = t.year !== y || t.month !== mo || t.day !== d;
  // 时辰边界（奇数小时整点，即 23:00/01:00...）距离
  const totalMin = t.hour * 60 + t.minute;
  let m = (totalMin - 60) % 120;
  if (m < 0) m += 120;
  const distToBoundary = Math.min(m, 120 - m);
  return {
    applied: true,
    clockTime: `${y}-${pad(mo)}-${pad(d)} ${pad(h)}:${pad(mi)}`,
    longitude: lng,
    lngOffsetMin: round1(lngOffset),
    eotMin: round1(eot2),
    correctionMin: round1(correction),
    correctedTime: `${t.year}-${pad(t.month)}-${pad(t.day)} ${pad(t.hour)}:${pad(t.minute)}`,
    crossDay,
    boundaryWarning: distToBoundary < 15,
    boundaryDistanceMin: distToBoundary,
  };
}
const pad = (n) => String(n).padStart(2, '0');
const round1 = (n) => Math.round(n * 10) / 10;

/* ---- 五行能量 ---- */

function wuxingStats(pillars, hasHour) {
  const weight = { wood: 0, fire: 0, earth: 0, metal: 0, water: 0 };
  const rawCount = { wood: 0, fire: 0, earth: 0, metal: 0, water: 0 };
  const cols = hasHour ? ['year', 'month', 'day', 'time'] : ['year', 'month', 'day'];
  cols.forEach((k) => {
    const p = pillars[k];
    weight[GAN_WUXING[p.gan]] += 1.0;
    rawCount[GAN_WUXING[p.gan]] += 1;
    ZHI_HIDE[p.zhi].forEach((g, i) => {
      let w = HIDE_WEIGHT[i];
      if (k === 'month' && i === 0) w *= MONTH_QI_BOOST;
      weight[GAN_WUXING[g]] += w;
    });
    rawCount[ZHI_WUXING[p.zhi]] += 1;
  });
  const total = WX_ORDER.reduce((s, k) => s + weight[k], 0);
  const detail = {};
  WX_ORDER.forEach((k) => {
    const pct = total > 0 ? Math.round((weight[k] / total) * 1000) / 10 : 0;
    detail[k] = {
      name: WX_CN[k], weight: Math.round(weight[k] * 100) / 100, pct,
      rawCount: rawCount[k],
      level: weight[k] === 0 ? 'missing' : pct < 8 ? 'weak' : pct > 30 ? 'strong' : 'normal',
    };
  });
  return detail;
}

/* ---- 日主强弱（得令/得地/得势，见 bazi-rules.md） ---- */

function judgeDayMaster(pillars, hasHour) {
  const dmGan = pillars.day.gan;
  const dm = GAN_WUXING[dmGan];
  const shengWo = Object.keys(GENERATES).find((k) => GENERATES[k] === dm); // 印
  const keWo = OVERCOMES[dm];                                             // 官杀（我克者所克？注意：克我 = 我所克之外的）——直接定义
  // 帮扶类：比劫(同我) + 印(生我)；耗泄克类：食伤(我生) + 财(我克) + 官杀(克我)
  const keMe = Object.keys(OVERCOMES).find((k) => OVERCOMES[k] === dm);

  // 1. 得令（月支本气）
  const monthQi = GAN_WUXING[ZHI_HIDE[pillars.month.zhi][0]];
  let deLing = 0;
  if (monthQi === dm) deLing = 2;
  else if (monthQi === shengWo) deLing = 1;
  else if (monthQi === keMe) deLing = -1.5;

  // 2. 得地（年/日/时支通根）
  let deDi = -1;
  outer: for (const k of ['year', 'day', ...(hasHour ? ['time'] : [])]) {
    const hide = ZHI_HIDE[pillars[k].zhi];
    if (hide[0] === dmGan || hide[1] === dmGan) { deDi = 1.5; break outer; }
    if (hide[2] === dmGan) { deDi = Math.max(deDi, 0.5); }
  }

  // 3. 得势（帮扶 vs 耗泄克，干1.0/支藏干本气0.7）
  let help = 0, drain = 0;
  const cols = hasHour ? ['year', 'month', 'day', 'time'] : ['year', 'month', 'day'];
  cols.forEach((k) => {
    const add = (wx, w) => {
      if (wx === dm || wx === shengWo) help += w; else drain += w;
    };
    add(GAN_WUXING[pillars[k].gan], 1.0);
    add(GAN_WUXING[ZHI_HIDE[pillars[k].zhi][0]], 0.7);
  });
  let deShi = help > drain ? 1.5 : help < drain ? -1.5 : 0;

  const score = deLing + deDi + deShi;
  const strength = score >= 1.5 ? 'strong' : score <= -1.5 ? 'weak' : 'balanced';

  // 特殊格局标注
  const total = help + drain;
  let specialPattern = null;
  if (total > 0) {
    if (help / total > 0.8 && deLing >= 2) specialPattern = 'congqiang-suspect';
    if (drain / total > 0.85 && deDi <= -1) specialPattern = 'congruo-suspect';
  }

  return {
    gan: dmGan, element: dm, score,
    detail: {
      deLing: { score: deLing, monthQi: WX_CN[monthQi] },
      deDi: { score: deDi }, deShi: { score: deShi, helpW: Math.round(help * 100) / 100, drainW: Math.round(drain * 100) / 100 },
    },
    strength: { strong: 'strong', weak: 'weak', balanced: 'balanced' }[strength],
    strengthCn: { strong: '身强', weak: '身弱', balanced: '中和' }[strength],
    specialPattern,
  };
}

/** 喜用神（扶抑法，见 bazi-rules.md 第五节） */
function favorableElements(dayMaster, wuxing) {
  const dm = dayMaster.element;
  const shengWo = Object.keys(GENERATES).find((k) => GENERATES[k] === dm);
  const woSheng = GENERATES[dm];
  const woKe = OVERCOMES[dm];
  const keMe = Object.keys(OVERCOMES).find((k) => OVERCOMES[k] === dm);

  if (dayMaster.specialPattern) {
    return { xi: [], ji: [], note: dayMaster.specialPattern === 'congqiang-suspect' ? '疑似从强格，喜用神需专业复核' : '疑似从弱格，喜用神需专业复核' };
  }
  let pool;
  if (dayMaster.strength === 'strong') pool = [keMe, woSheng, woKe];
  else if (dayMaster.strength === 'weak') pool = [shengWo, dm];
  else {
    const sorted = WX_ORDER.slice().sort((a, b) => wuxing[a].pct - wuxing[b].pct);
    return { xi: sorted.slice(0, 2), ji: [], note: '中和命局，取能量最低两行调剂' };
  }
  const sorted = pool.slice().sort((a, b) => wuxing[a].pct - wuxing[b].pct);
  const xi = [sorted[0]];
  // 第二喜用须与第一互不相克
  for (const cand of sorted.slice(1)) {
    if (xi.length >= 2) break;
    if (cand !== OVERCOMES[xi[0]] && xi[0] !== OVERCOMES[cand]) xi.push(cand);
  }
  return { xi, ji: dayMaster.strength === 'weak' ? [keMe, woSheng] : [shengWo, dm], note: dayMaster.strength === 'strong' ? '身强喜克泄耗' : '身弱喜生扶' };
}

/* ============ 主流程 ============ */

function main() {
  const args = parseArgs(process.argv);

  const gender = opt(args.gender);
  if (gender !== 'male' && gender !== 'female') fail('--gender 必填（male|female）');
  const calendar = opt(args.calendar) === 'lunar' ? 'lunar' : 'solar';
  const y = parseInt(args.year, 10), mo = parseInt(args.month, 10), d = parseInt(args.day, 10);
  if (!y || !mo || !d) fail('--year --month --day 必填');
  if (y < 1900 || y > 2100) fail('仅支持 1900-2100 年出生');
  const hasHour = args.hour !== undefined;
  const h = hasHour ? parseInt(args.hour, 10) : null;
  const mi = hasHour ? parseInt(args.minute || '0', 10) : null;
  if (hasHour && (isNaN(h) || h < 0 || h > 23)) fail('--hour 需为 0-23');
  const sect = opt(args.sect) === '1' ? 1 : 2;
  const isLeap = opt(args.leap) === 'true';

  const province = opt(args.province), city = opt(args.city), district = opt(args.district);
  if (!city && !province) fail('出生地至少提供 --city 或 --province');

  // 1. 出生地：行政校验 + 经度
  const division = verifyDivision(province, city, district);
  const loc = resolveLongitude(province, city, district);
  if (!loc) fail(`未能在经度表中匹配出生地（province=${province} city=${city} district=${district}），请核对接近的地级市名`);

  // 2. 农历→公历
  let solar, lunarForDisplay, lunarMeta;
  try {
    if (calendar === 'lunar') {
      const lm = isLeap ? -mo : mo;
      const l = Lunar.fromYmdHms(y, lm, d, hasHour ? h : 0, hasHour ? mi : 0, 0);
      solar = l.getSolar();
      lunarForDisplay = l;
      lunarMeta = { year: y, month: mo, day: d, isLeap, display: `${l.toString()}${isLeap ? '（闰）' : ''}` };
    } else {
      solar = Solar.fromYmdHms(y, mo, d, hasHour ? h : 12, hasHour ? mi : 0, 0);
      lunarForDisplay = solar.getLunar();
      lunarMeta = null; // 排盘后回填
    }
  } catch (e) {
    fail(`日期无效（calendar=${calendar} y=${y} m=${mo} d=${d} leap=${isLeap}）：${e.message}`);
  }

  // 3. 真太阳时校正（以公历日期为准）：始终用校正后的时间排盘（跨日与否都适用）
  let trueSolar = null;
  let pan = solar;
  if (hasHour) {
    trueSolar = applyTrueSolarTime(solar.getYear(), solar.getMonth(), solar.getDay(), solar.getHour(), solar.getMinute(), loc.lng);
    const [yy, mm, dd] = trueSolar.correctedTime.split(' ')[0].split('-').map(Number);
    const [hh, mi2] = trueSolar.correctedTime.split(' ')[1].split(':').map(Number);
    pan = Solar.fromYmdHms(yy, mm, dd, hh, mi2, 0);
  }

  // 4. 排盘
  const lunar = pan.getLunar();
  const ec = lunar.getEightChar();
  try { ec.setSect(sect); } catch (e) { /* 默认口径兜底 */ }

  const mkPillar = (key, gz, hide, naYin, ssGan, ssZhi) => ({
    key, ganZhi: gz, gan: gz[0], zhi: gz[1],
    ganWuxing: WX_CN[GAN_WUXING[gz[0]]],
    zhiWuxing: WX_CN[ZHI_WUXING[gz[1]]],
    hideGan: hide, naYin, shiShenGan: ssGan, shiShenZhi: ssZhi,
  });

  const pillars = {
    year: mkPillar('year', ec.getYear(), ec.getYearHideGan().join(''), ec.getYearNaYin(), ec.getYearShiShenGan(), ec.getYearShiShenZhi()),
    month: mkPillar('month', ec.getMonth(), ec.getMonthHideGan().join(''), ec.getMonthNaYin(), ec.getMonthShiShenGan(), ec.getMonthShiShenZhi()),
    day: mkPillar('day', ec.getDay(), ec.getDayHideGan().join(''), ec.getDayNaYin(), '日主', ec.getDayShiShenZhi()),
    time: hasHour ? mkPillar('time', ec.getTime(), ec.getTimeHideGan().join(''), ec.getTimeNaYin(), ec.getTimeShiShenGan(), ec.getTimeShiShenZhi()) : null,
  };

  // 5. 五行能量
  const wuxing = wuxingStats(pillars, hasHour);
  const missing = WX_ORDER.filter((k) => wuxing[k].level === 'missing').map((k) => k);
  const weak = WX_ORDER.filter((k) => wuxing[k].level === 'weak').map((k) => k);
  const strong = WX_ORDER.filter((k) => wuxing[k].level === 'strong').map((k) => k);

  // 6. 日主强弱 + 喜用神
  const dayMaster = judgeDayMaster(pillars, hasHour);
  const favorable = favorableElements(dayMaster, wuxing);

  // 7. 大运
  let daYun = [];
  try {
    const yun = ec.getYun(gender === 'male' ? 1 : 0);
    daYun = yun.getDaYun().slice(1, 9).map((dy, i) => ({
      index: i + 1, ganZhi: dy.getGanZhi(), startAge: dy.getStartAge(), endAge: dy.getEndAge(),
      startYear: dy.getStartYear(), endYear: dy.getEndYear(),
    }));
  } catch (e) { daYun = []; }

  // 8. 输出
  const out = {
    ok: true,
    meta: {
      gender, calendar, sect,
      input: { year: y, month: mo, day: d, hour: hasHour ? h : null, minute: hasHour ? mi : null, leap: isLeap },
      location: { province, city, district, lng: loc.lng, lngSource: loc.source, matched: loc.label, divisionWarning: division.warning || null },
      degraded: !hasHour,
    },
    trueSolarTime: trueSolar,
    solarDate: `${pan.getYear()}-${pad(pan.getMonth())}-${pad(pan.getDay())}`,
    clockDate: `${solar.getYear()}-${pad(solar.getMonth())}-${pad(solar.getDay())}`,
    lunar: lunarMeta || { display: lunar.toString(), yearInChinese: lunar.getYearInChinese(), monthInChinese: lunar.getMonthInChinese(), dayInChinese: lunar.getDayInChinese(), isLeap: lunar.getMonth() < 0 },
    zodiac: lunar.getYearShengXiao(),
    pillars,
    wuxing: { order: WX_ORDER.map((k) => WX_CN[k]), detail: wuxing },
    missing, weak, strong,
    missingCn: missing.map((k) => WX_CN[k]),
    dayMaster,
    favorable,
    extras: { taiYuan: ec.getTaiYuan(), mingGong: ec.getMingGong(), shenGong: ec.getShenGong(), dayXunKong: ec.getDayXunKong() },
    daYun,
    generator: { engine: 'lunar-javascript', trueSolarTime: 'Spencer EoT + longitude', dataRange: '1900-2100' },
  };
  process.stdout.write(JSON.stringify(out, null, 2));
}

main();
