import katex from 'katex'

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function renderLatex(latex: string, displayMode: boolean): string {
  try {
    return katex.renderToString(latex.trim(), {
      displayMode,
      throwOnError: false,
      strict: 'ignore',
      output: 'html',
    })
  } catch {
    const wrapped = displayMode ? `\\[${latex}\\]` : `\\(${latex}\\)`
    return escapeHtml(wrapped)
  }
}

/** 将正文中的 \\(\\)、\\[\\]（及 $$）转为 KaTeX HTML，其余段落做 HTML 转义。 */
export function renderAnswerBody(text: string): string {
  if (!text) return ''

  let html = ''
  let i = 0

  while (i < text.length) {
    if (text.startsWith('$$', i)) {
      const end = text.indexOf('$$', i + 2)
      if (end !== -1) {
        html += renderLatex(text.slice(i + 2, end), true)
        i = end + 2
        continue
      }
    }

    if (text.startsWith('\\[', i)) {
      const end = text.indexOf('\\]', i + 2)
      if (end !== -1) {
        html += renderLatex(text.slice(i + 2, end), true)
        i = end + 2
        continue
      }
    }

    if (text.startsWith('\\(', i)) {
      const end = text.indexOf('\\)', i + 2)
      if (end !== -1) {
        html += renderLatex(text.slice(i + 2, end), false)
        i = end + 2
        continue
      }
    }

    if (text[i] === '$' && text[i + 1] !== '$') {
      const end = text.indexOf('$', i + 1)
      if (end !== -1) {
        html += renderLatex(text.slice(i + 1, end), false)
        i = end + 1
        continue
      }
    }

    const nextParen = text.indexOf('\\(', i)
    const nextBracket = text.indexOf('\\[', i)
    const nextDollar = text.indexOf('$$', i)
    const nextSingle = text.indexOf('$', i)

    let next = text.length
    for (const pos of [nextParen, nextBracket, nextDollar, nextSingle]) {
      if (pos >= 0) next = Math.min(next, pos)
    }

    html += escapeHtml(text.slice(i, next))
    i = next
  }

  return html
}