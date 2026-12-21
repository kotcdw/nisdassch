import { api } from '@/lib/api'

/** GET a file from the API and save it with the name the server gives. */
export async function downloadFile(url: string, params: Record<string, any> = {}, fallback = 'nisdas-report') {
  const res = await api.get(url, { params, responseType: 'blob' })
  const blob = res.data instanceof Blob ? res.data : new Blob([res.data])
  const cd = String(res.headers?.['content-disposition'] || '')
  const match = cd.match(/filename="?([^";]+)"?/i)
  const name = match ? match[1] : `${fallback}.${params.file || 'csv'}`
  const href = URL.createObjectURL(blob)
  const a = document.createElement('a'); a.href = href; a.download = name
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(href), 2000)
}

/** Open a PDF from the API in a new tab, for printing. */
export async function openPdf(url: string, params: Record<string, any> = {}) {
  const res = await api.get(url, { params: { ...params, file: 'pdf' }, responseType: 'blob' })
  const blob = res.data instanceof Blob ? res.data : new Blob([res.data], { type: 'application/pdf' })
  const href = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }))
  window.open(href, '_blank')
  setTimeout(() => URL.revokeObjectURL(href), 60000)
}

/**
 * Save or print a report in the format picked from an Export menu:
 * print opens the PDF in a new tab; xlsx, pdf, docx (Word) and csv download.
 */
export function exportDoc(url: string, format: string, params: Record<string, any> = {}, fallback = 'nisdas-document') {
  if (format === 'print') return openPdf(url, params)
  return downloadFile(url, { ...params, file: format }, fallback)
}
