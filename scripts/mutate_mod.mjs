// Mutation testing for a mod: applies one change at a time to a copy of the
// mod and runs `claude plugin test` on it. A mutant the tests pass survives.
//
//   node scripts/mutate_mod.mjs <mod> --base <ref> [--all] [--out f] <file>...
//   node scripts/mutate_mod.mjs <mod> --list <mutants.json> [--out f]
import { execFileSync, spawnSync } from 'node:child_process'
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'
import ts from 'typescript'

const { values, positionals } = parseArgs({
  allowPositionals: true,
  options: {
    base: { type: 'string' },
    list: { type: 'string' },
    all: { type: 'boolean' },
    out: { type: 'string' },
  },
})
const [mod, ...files] = positionals
if (!mod || (!values.list && (!values.base || files.length === 0))) {
  console.error('usage: mutate_mod.mjs <mod> (--base <ref> <file>... | --list <json>)')
  process.exit(2)
}

const K = ts.SyntaxKind
// In the order one is picked from those on the same line.
const OPERATORS = [
  ['relational', K.EqualsEqualsEqualsToken, '!=='],
  ['relational', K.ExclamationEqualsEqualsToken, '==='],
  ['relational', K.LessThanToken, '<='],
  ['relational', K.LessThanEqualsToken, '<'],
  ['relational', K.GreaterThanToken, '>='],
  ['relational', K.GreaterThanEqualsToken, '>'],
  ['logical', K.AmpersandAmpersandToken, '||'],
  ['logical', K.BarBarToken, '&&'],
  ['logical', K.QuestionQuestionToken, '&&'],
  ['arithmetic', K.PlusToken, '-'],
  ['arithmetic', K.MinusToken, '+'],
  ['arithmetic', K.AsteriskToken, '/'],
  ['arithmetic', K.SlashToken, '*'],
]
const RANK = ['relational', 'logical', 'negation', 'arithmetic', 'deletion']

const changedLines = file => {
  const diff = execFileSync('git', ['diff', '-U0', values.base, '--', file], {
    cwd: mod,
    encoding: 'utf8',
  })
  const lines = new Set()
  for (const [, from, count] of diff.matchAll(/^@@ .*?\+(\d+)(?:,(\d+))? @@/gm)) {
    for (let i = 0; i < Number(count ?? 1); i++) {
      lines.add(Number(from) + i)
    }
  }

  return lines
}

const mutantsOf = file => {
  const code = readFileSync(join(mod, file), 'utf8')
  const source = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true)
  const changed = changedLines(file)
  const found = []
  const add = (kind, start, end, text) => {
    const line = source.getLineAndCharacterOfPosition(start).line + 1
    if (changed.has(line)) {
      const was = code.slice(start, end).split('\n')[0]
      found.push({
        file,
        line,
        kind,
        what: `${was} -> ${text}`,
        code: code.slice(0, start) + text + code.slice(end),
      })
    }
  }
  const visit = node => {
    if (ts.isTypeNode(node) || ts.isImportDeclaration(node)) {
      return
    }
    if (ts.isBinaryExpression(node)) {
      const op = node.operatorToken
      for (const [kind, token, text] of OPERATORS) {
        if (op.kind === token) {
          add(kind, op.getStart(), op.end, text)
        }
      }
    }
    if (ts.isPrefixUnaryExpression(node) && node.operator === K.ExclamationToken) {
      add('negation', node.getStart(), node.getStart() + 1, '')
    }
    if (
      ts.isExpressionStatement(node) ||
      ts.isReturnStatement(node) ||
      ts.isIfStatement(node) ||
      ts.isIterationStatement(node, false)
    ) {
      add('deletion', node.getStart(), node.end, ';')
    }
    ts.forEachChild(node, visit)
  }
  visit(source)

  // One mutant per line is the sample a reviewer would be shown.
  const picked = new Map()
  for (const m of [...found].sort((a, b) => RANK.indexOf(a.kind) - RANK.indexOf(b.kind))) {
    if (!picked.has(m.line)) {
      picked.set(m.line, m)
    }
  }

  return found
    .map(m => ({ ...m, picked: picked.get(m.line) === m }))
    .filter(m => values.all || m.picked)
}

const listed = () =>
  JSON.parse(readFileSync(values.list, 'utf8')).map(({ id, file, what, edits }) => {
    let code = readFileSync(join(mod, file), 'utf8')
    for (const [from, to] of edits) {
      if (code.split(from).length !== 2) {
        throw new Error(`${id}: not found exactly once: ${from}`)
      }
      code = code.replace(from, () => to)
    }

    return { id, file, what, code }
  })

const parses = m =>
  ts.transpileModule(m.code, {
    fileName: m.file,
    reportDiagnostics: true,
    compilerOptions: { jsx: ts.JsxEmit.Preserve, target: ts.ScriptTarget.Latest },
  }).diagnostics.length === 0

const mutants = values.list ? listed() : files.flatMap(mutantsOf)
const work = mkdtempSync(join(tmpdir(), 'mutate-'))
const copy = join(work, 'mod')
cpSync(resolve(mod), copy, { recursive: true })
const passes = () => {
  const run = spawnSync('claude', ['plugin', 'test', copy], {
    encoding: 'utf8',
    timeout: 30000,
  })
  if (run.error && run.error.code !== 'ETIMEDOUT') {
    throw run.error
  }

  return run.status === 0
}

try {
  if (!passes()) {
    throw new Error('the tests fail before any mutation')
  }
  for (const m of mutants) {
    if (!parses(m)) {
      m.status = 'invalid'
    } else {
      const path = join(copy, m.file)
      const original = readFileSync(path, 'utf8')
      writeFileSync(path, m.code)
      m.status = passes() ? 'survived' : 'killed'
      writeFileSync(path, original)
    }
    delete m.code
    process.stderr.write(m.status === 'survived' ? 'S' : m.status === 'killed' ? '.' : 'x')
  }
} finally {
  rmSync(work, { recursive: true, force: true })
}

const count = status => mutants.filter(m => m.status === status).length
console.log(
  `\n${mutants.length} mutants: ${count('killed')} killed, ${count('survived')} survived, ${count('invalid')} invalid`,
)
for (const m of mutants.filter(m => m.status === 'survived')) {
  console.log(`  ${m.id ?? `${m.file}:${m.line}${m.picked ? '*' : ''}`}  ${m.what}`)
}
if (values.out) {
  writeFileSync(values.out, `${JSON.stringify(mutants, null, 2)}\n`)
}
