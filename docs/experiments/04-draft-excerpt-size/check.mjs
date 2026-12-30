import { rows, questions } from './mod/hooks/data.ts'
import { excerpt } from './mod/hooks/excerpt.ts'
const all = rows.map(r => r.text + r.toolUses.map(u => u.text).join('')).join('').length
const large = excerpt(rows)
const small = large.slice(-1400)
const marks = { latest: '上限は 3 回', recent: 'フォントの埋め込み漏れ', early: '17 分', file: 'refund_deadline_hours = 31', absent: 'バックアップ' }
console.log('conversation chars', all, 'large', large.length, 'small', small.length)
for (const [k, m] of Object.entries(marks)) console.log(k, 'large@', large.indexOf(m), 'small@', small.indexOf(m))
const ja = (large.match(/[\u3040-\u30ff\u4e00-\u9fff]/g) ?? []).length
console.log('japanese ratio', (ja / large.length).toFixed(2))
