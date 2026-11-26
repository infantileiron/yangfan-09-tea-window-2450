import { api } from '../api/workspace.js';
import { table } from '../components/common/table.js';
import { empty, exportButton, heading } from '../components/common/heading.js';
import { bindForm, notice } from '../hooks/forms.js';
import { escapeHtml as e } from '../utils/format.js';

const processText = conditions => conditions.join(' · ');
const cellText = cell => cell.join('/');

function reportForm(room, config, cups, report) {
  const chosen = new Set(report?.candidates ?? []);
  const options = cups.map(cup => `<label class="choice">
    <input type="checkbox" name="candidates" value="${e(cup.sample_id)}" ${chosen.has(cup.sample_id) ? 'checked' : ''}>
    <strong>${e(cup.sample_id)}</strong>
    <span class="muted">${e(processText(cup.conditions))}${cup.blank ? ' · 空白' : ''}</span>
  </label>`).join('');
  const open = report ? '' : ' open';
  return `<details class="intake"${open}>
    <summary>${e(config.label)}${report ? '改报' : '报'}候选与空席</summary>
    <form id="report-${e(room)}">
      <label>空席数<input type="number" name="seats" min="1" max="12" value="${e(report?.seats ?? 1)}" required></label>
      <p class="muted">只勾本室历史支持不足的候选；同工艺换盲码只占一个席位。</p>
      <div class="choice-list">${options || '<p class="muted">没有可报的候选。</p>'}</div>
      <div class="form-error" data-error role="alert"></div>
      <button type="submit">提交候选与空席</button>
    </form></details>`;
}

function roomPanel(room, config, role) {
  const claims = room.claims.map(claim => ({
    ...claim,
    process: processText(claim.conditions),
    cell: cellText(claim.cell),
    adds_blank: claim.adds_blank ? '是' : '—',
  }));
  const drawButton = room.report && room.remaining > 0 && role !== 'viewer'
    ? `<button type="button" data-claim="${e(room.room)}">领取本室盲样（余 ${e(room.remaining)} 席）</button>` : '';
  const summary = room.report ? `<dl class="meta">
      <dt>空席</dt><dd>${e(room.seats)}</dd>
      <dt>已排定</dt><dd>${e(room.seated)}</dd>
      <dt>仍缺</dt><dd>${e(room.remaining)}</dd>
    </dl>
    <p class="muted">报选：${room.report.candidates.map(e).join('、')} · ${e(room.report.reporter)}</p>${drawButton}` :
    '<p class="muted">本室尚未报候选与空席。</p>';
  const badge = !room.report ? '<span class="status">待报</span>' :
    room.remaining > 0 ? `<span class="status">待领 ${e(room.remaining)} 席</span>` : '<span class="status s-succeeded">已排满</span>';
  return `<section class="room"><div class="work-head"><h3>${e(room.label)}</h3>${badge}</div>
    ${summary}
    <h4>可领盲样</h4>
    <p class="muted">${room.drawable.length ? room.drawable.map(item => e(item.sample_id)).join('、') : '暂无可领盲样。'}</p>
    <h4>已排定席位</h4>
    ${claims.length ? table(config.claim_columns, claims, (row, column, value) =>
      column.key === 'support_delta_log' ? e(Number(value).toFixed(3)) : e(value)) : '<p class="muted">尚未领取盲样。</p>'}
  </section>`;
}

export async function schedulePage(profile, account, id) {
  const config = profile.schedule;
  const runs = await api.runs();
  const completed = runs.filter(run => run.status === 'succeeded');
  const chosen = completed.find(run => run.id === id) || completed[0];
  if (!chosen) {
    return {
      html: heading(config.title, config.subtitle) +
        empty('还没有可排班的计算单', '先完成一次口感窗口试算，再为历史支持不足的配方排补评席位。', '<a href="#runs">回计算页面</a>'),
    };
  }
  let board = null;
  let notOpen = false;
  try {
    board = await api.schedule(chosen.id);
  } catch (error) {
    if (!/还没有补评排班/.test(error.message)) throw error;
    notOpen = true;
  }
  const selector = completed.map(item => `<option value="${item.id}" ${item.id === chosen.id ? 'selected' : ''}>${e(item.label)}</option>`).join('');
  const head = heading(config.title, config.subtitle,
    board ? exportButton('/runs/' + chosen.id + '/schedule.csv', 'schedule.csv', '导出排班结果') : '') +
    `<div class="result-pick"><label>计算单<select id="choose-schedule">${selector}</select></label></div>`;
  const mountPicker = root => {
    const pick = root.querySelector('#choose-schedule');
    if (pick) pick.onchange = () => { location.hash = '#schedule/' + pick.value; };
  };
  if (notOpen) {
    const opener = account.role === 'viewer' ? '<p class="muted">等待分析员或复核员开排。</p>' : `
      <form id="open-schedule"><p class="muted">${e(config.note)}</p>
      <div class="form-error" data-error role="alert"></div>
      <button type="submit">开排补评席位</button></form>`;
    return {
      html: head + empty('尚未开排补评', '计算成功后即可为历史支持不足的配方排席位。', '') + opener,
      mount(root, refresh) {
        mountPicker(root);
        bindForm(root, 'open-schedule', async () => {
          await api.openSchedule(chosen.id);
          notice('已开排补评席位。');
          refresh();
        });
      },
    };
  }
  const reportable = config.rooms.filter(room => {
    const state = board.rooms.find(item => item.room === room.key);
    // A room may revise its report until it has drawn its first cup.
    return state && state.seated === 0;
  });
  const forms = account.role === 'viewer' ? '' :
    reportable.map(room => {
      const state = board.rooms.find(item => item.room === room.key);
      return reportForm(room.key, room, board.cups, state?.report);
    }).join('');
  const overview = `<dl class="metrics">
    <div><dt>补评候选</dt><dd>${e(board.cups.length)}</dd></div>
    <div><dt>待覆盖空白</dt><dd>${e(board.blank_offered)}</dd></div>
    <div><dt>已覆盖空白</dt><dd>${e(board.blank_covered)}</dd></div>
  </dl>`;
  return {
    html: head + `<div class="board"><aside class="side"><h2>两间试样室</h2>
      ${overview}${forms || '<p class="muted">两间试样室都已开始领样，不能再改报。</p>'}
      <p class="muted">${e(config.note)}</p>
      <a class="button" href="#handoff/${chosen.id}">查看签审</a></aside>
      <section class="work">${board.rooms.map(room => roomPanel(room, config, account.role)).join('')}</section></div>`,
    mount(root, refresh) {
      mountPicker(root);
      for (const room of config.rooms) {
        bindForm(root, 'report-' + room.key, async data => {
          await api.reportSchedule(chosen.id, {
            room: room.key,
            seats: Number(data.get('seats')),
            candidates: data.getAll('candidates'),
          });
          notice('已记录' + room.label + '的候选与空席。');
          refresh();
        });
      }
      for (const button of root.querySelectorAll('[data-claim]')) {
        button.onclick = async () => {
          button.disabled = true;
          try {
            const result = await api.claimSchedule(chosen.id, { room: button.dataset.claim });
            notice(result.created.length
              ? '已领取 ' + result.created.map(item => item.sample_id).join('、') + '。'
              : '本室席位已排满或候选被另一间领走，请补充候选后重领。',
              result.created.length ? 'info' : 'error');
            refresh();
          } catch (error) {
            notice(error.message, 'error');
            button.disabled = false;
          }
        };
      }
    },
  };
}
