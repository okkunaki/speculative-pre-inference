import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

const isEnabled = atom({ plugin: 'draft-preview', key: 'isEnabled' } as const, false)
const chars = atom({ plugin: 'draft-preview', key: 'chars' } as const, 0)

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'draft',
      description: '入力中のプロンプトから回答の下書きを作る（on / off）',
    })

    return next(e)
  })

  on('command.run', { command: 'draft' }, async ($, e) => {
    const arg = e.args.trim()
    if (arg === 'on' || arg === 'off') {
      await update($, isEnabled, () => arg === 'on')
    }

    return {
      text: (await read($, isEnabled))
        ? '下書きは on です。未送信の入力が API に送られます。'
        : '下書きは off です。/draft on で有効にします。',
    }
  })

  on('prompt.edit', async ($, e, next) => {
    const box = await next(e)
    if (await read($, isEnabled)) {
      await update($, chars, () => box.text.length)
    }

    return box
  })

  on('prompt.change', async ($, e, next) => {
    if (await read($, isEnabled)) {
      await update($, chars, () => e.text.length)
    }

    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey || !(await read($, isEnabled))) {
      return next(e)
    }

    const { Text } = $.ui.resolve(e)

    return <Text dimColor>下書き（入力 {await read($, chars)} 文字）</Text>
  })
}
