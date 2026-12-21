const CITE_PREFIX = '参考资料：'

export function splitCitation(content: string | undefined) {
  const text = content || ''
  const index = text.lastIndexOf('\n' + CITE_PREFIX)
  if (index < 0) return { body: text, files: [] as string[] }
  const body = text.slice(0, index).trimEnd()
  const cited = text.slice(index + 1 + CITE_PREFIX.length).trim()
  const files = cited
    .split('、')
    .map((s) => s.trim())
    .filter(Boolean)
  return { body, files }
}