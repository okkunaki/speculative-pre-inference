export const ask = (draft: string, past: string) =>
  [
    ...(past === ''
      ? []
      : [
          'The conversation so far, its most recent part only:',
          '<conversation>',
          past,
          '</conversation>',
          '',
        ]),
    'The message inside <draft> is still being typed and has not been sent.',
    'Write a short preview of your answer to it as if it had been sent:',
    'conclusion first, at most 5 lines, in the language of the draft, no preamble.',
    'You cannot use tools now, so answer straight away without deliberating.',
    'If it is too incomplete to tell what is asked, or answering needs files,',
    'command output or earlier talk that is not given here, reply with exactly',
    'SKIP.',
    '',
    '<draft>',
    draft,
    '</draft>',
  ].join('\n')
