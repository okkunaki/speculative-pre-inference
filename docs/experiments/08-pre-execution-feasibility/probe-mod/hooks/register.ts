import type { EngineInterface, Register } from 'claude-code'

const PROMPT = `これは、ユーザーが入力中でまだ送っていない依頼の下書きです。依頼は実行せず、回答も作らないでください。
依頼に答えるときに必要になる情報を読み取り専用で調べて、分かった事実と参照した箇所を 10 行以内で列挙してください。

<draft>
--record で保存する記録に、使ったモデル名も残すようにしたい。
</draft>`
const ARGV = ['claude', '-p', '--model', 'sonnet', '--tools', 'Read,Grep,Glob', '--strict-mcp-config',
  '--setting-sources', 'project,local', '--no-session-persistence', '--output-format', 'stream-json', '--verbose']

const s = {
  lines: [] as string[],
  findings: [] as string[],
  started: false,
  stop: undefined as undefined | (() => void),
}

async function note($: EngineInterface, what: string) {
  s.lines.push(`${await $.clock.now()} ${what}`)
  const path = (await $.env.get('PROBE_LOG')) ?? '/tmp/spi-probe-log.txt'
  await $.fs.write(path, s.lines.join('\n') + '\n')
}

async function look($: EngineInterface, from: string) {
  await note($, `start from=${from}`)
  const stream = $.process.spawn({ argv: ARGV, input: PROMPT, env: { CLAUDE_CODE_PLUGIN_DIRS: '' } })
  let isStopped = false
  s.stop = () => {
    isStopped = true
    void stream.return(undefined as never).then(() => note($, 'return resolved'), err => note($, `return rejected ${err}`))
  }
  let rest = ''
  for await (const chunk of stream) {
    if (isStopped) break
    if (chunk.stream === 'stderr') {
      await note($, `stderr ${chunk.text.slice(0, 300)}`)
      continue
    }
    const parts = (rest + chunk.text).split('\n')
    rest = parts.pop() ?? ''
    for (const line of parts) {
      const m = JSON.parse(line)
      if (m.type === 'system' && m.subtype === 'init') await note($, `init plugins=${m.plugins?.map((p: { name: string }) => p.name)}`)
      if (m.type === 'assistant') {
        for (const c of m.message.content) {
          if (c.type === 'tool_use') {
            s.findings.push(`${c.name} ${JSON.stringify(c.input)}`)
            await note($, `tool ${c.name}`)
          }
        }
      }
      if (m.type === 'result') {
        s.findings.push(m.result)
        await note($, `result turns=${m.num_turns}`)
      }
    }
  }
  s.stop = undefined
  await note($, `loop ended stopped=${isStopped}`)
}

async function spawnAgent($: EngineInterface) {
  const { agent } = await $.agent.register({
    name: 'looker', description: 'Read-only probe', prompt: 'You only read files.', tools: ['Read', 'Grep', 'Glob'],
  })
  const got = await $.agent.spawn({ subagentType: agent, prompt: PROMPT, model: 'sonnet' })
  await note($, `agent spawned ${JSON.stringify(got)}`)
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'probe', description: 'run | agent | abort' })
    return next(e)
  })

  on('command.run', { command: 'probe' }, async ($, e) => {
    const arg = e.args.trim()
    if (arg === 'run') await look($, 'command')
    if (arg === 'agent') await spawnAgent($)
    if (arg === 'abort') s.stop?.()
    return { text: `probe ${arg} done` }
  })

  on('prompt.edit', async ($, e, next) => {
    const box = await next(e)
    if (!s.started && box.text.length >= 20 && !box.text.startsWith('/')) {
      s.started = true
      void look($, 'prompt.edit').catch(err => note($, `failed ${err}`))
    }
    return box
  })

  on('prompt.submit', async ($, e, next) => {
    if (e.origin.kind !== 'composer' || e.command) return next(e)
    await note($, `submit running=${Boolean(s.stop)} findings=${s.findings.length}`)
    s.stop?.()
    const context = [...(e.context ?? []), `合言葉: ZEBRA-42\n事前調査の記録:\n${s.findings.join('\n')}`]
    return next({ ...e, context })
  })

  on('turn.start', async ($, e, next) => {
    await note($, `turn.start agent=${e.agentId ?? '-'} text=${JSON.stringify(e.text).slice(0, 200)}`)
    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    await note($, `turn.complete agent=${e.agentId ?? '-'} answer=${JSON.stringify(e.answer).slice(0, 200)}`)
    return next(e)
  })
}
