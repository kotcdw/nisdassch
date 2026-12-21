/** Tiny, safe Markdown → HTML for SIONAI replies (bold, italics, code, headings, lists, links, line breaks).
 *  Escapes HTML first so model/user text can never inject markup. */
function esc(s: string) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}
function inline(s: string) {
  return s
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>')
    .replace(/\b(https?:\/\/[^\s<]+|[a-z0-9.-]+\.(?:org|com|gh|edu)(?:\/[^\s<]*)?)/gi,
      (m) => `<a href="${m.startsWith('http') ? m : 'https://' + m}" target="_blank" rel="noopener">${m}</a>`)
}
export function renderMarkdown(src: string): string {
  const lines = esc(src || '').split('\n')
  const out: string[] = []
  let list: 'ul' | 'ol' | null = null
  const close = () => { if (list) { out.push(`</${list}>`); list = null } }
  for (const raw of lines) {
    const line = raw.replace(/\s+$/, '')
    let m
    if ((m = line.match(/^(#{1,3})\s+(.*)$/))) { close(); out.push(`<h${m[1].length + 2}>${inline(m[2])}</h${m[1].length + 2}>`); continue }
    if ((m = line.match(/^\s*(?:[-•*])\s+(.*)$/))) { if (list !== 'ul') { close(); out.push('<ul>'); list = 'ul' } out.push(`<li>${inline(m[1])}</li>`); continue }
    if ((m = line.match(/^\s*(\d+)[.)]\s+(.*)$/))) { if (list !== 'ol') { close(); out.push('<ol>'); list = 'ol' } out.push(`<li>${inline(m[2])}</li>`); continue }
    if (line.trim() === '') { close(); out.push(''); continue }
    close(); out.push(`<p>${inline(line)}</p>`)
  }
  close()
  return out.join('\n')
}
