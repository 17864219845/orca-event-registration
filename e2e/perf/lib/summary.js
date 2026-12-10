/**
 * 无外部依赖的 k6 汇总输出。
 * 不引用 jslib，保证离线测试机也能运行。
 */

function formatNumber(value) {
  return typeof value === 'number' && Number.isFinite(value) ? value.toFixed(1) : '-'
}

function formatMetric(name, metric) {
  const values = metric.values || {}
  let detail

  // k6 v0.50+ 的 Counter 也带 rate 字段，必须先按 passes/fails 判断 Rate，
  // 否则计数会被误显示成百分比。
  if ('rate' in values && ('passes' in values || 'fails' in values)) {
    const total = (values.passes || 0) + (values.fails || 0)
    detail = `rate=${((values.rate || 0) * 100).toFixed(2)}% (${values.passes || 0}/${total})`
  } else if ('count' in values && !('avg' in values)) {
    detail = `count=${values.count}`
  } else if ('avg' in values) {
    detail =
      `avg=${formatNumber(values.avg)}ms ` +
      `p(90)=${formatNumber(values['p(90)'])}ms ` +
      `p(95)=${formatNumber(values['p(95)'])}ms ` +
      `p(99)=${formatNumber(values['p(99)'])}ms ` +
      `max=${formatNumber(values.max)}ms`
  } else if ('value' in values) {
    detail = `value=${formatNumber(values.value)}`
  } else {
    detail = JSON.stringify(values)
  }

  const failed = Object.entries(metric.thresholds || {})
    .filter(([, state]) => state && state.ok === false)
    .map(([expression]) => expression)

  return failed.length > 0
    ? `${name}: ${detail} [THRESHOLD FAILED: ${failed.join(', ')}]`
    : `${name}: ${detail}`
}

export function summarize(data) {
  const metrics = data.metrics || {}
  const preferred = [
    'checks',
    'http_req_duration',
    'http_req_failed',
    'http_reqs',
    'iteration_duration',
    'registration_success',
    'registration_full',
    'registration_unexpected',
    'registration_duration',
    'roster_page_duration',
    'roster_rows_verified',
  ]

  const names = [
    ...preferred.filter((name) => metrics[name]),
    ...Object.keys(metrics).filter((name) => !preferred.includes(name)).sort(),
  ]

  const lines = ['', '========== k6 summary ==========']
  for (const name of names) {
    lines.push(formatMetric(name, metrics[name]))
  }
  lines.push('================================', '')
  return lines.join('\n')
}
