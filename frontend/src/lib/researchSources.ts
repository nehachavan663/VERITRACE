export interface SourceGroup {
  index: number
  url: string
}

export interface GroupedResearchSources {
  cited: SourceGroup[]
  retrievedNotCited: SourceGroup[]
}

const CITATION_RE = /\[(\d+(?:\s*[-,]\s*\d+)*)\]/g

export function extractCitedSourceIndices(text: string | null | undefined): Set<number> {
  const indices = new Set<number>()
  if (!text) return indices
  for (const match of text.matchAll(CITATION_RE)) {
    const inner = match[1]
    if (!inner) continue
    // Support "1", "1, 2", "1-3"
    const parts = inner.split(',').map((p) => p.trim()).filter(Boolean)
    for (const part of parts) {
      const range = part.match(/^(\d+)\s*-\s*(\d+)$/)
      if (range) {
        const start = Number(range[1])
        const end = Number(range[2])
        if (Number.isFinite(start) && Number.isFinite(end) && end >= start && end - start <= 20) {
          for (let n = start; n <= end; n++) indices.add(n)
        }
      } else if (/^\d+$/.test(part)) {
        const n = Number(part)
        if (Number.isFinite(n) && n > 0) indices.add(n)
      }
    }
  }
  return indices
}

export function groupResearchSources(
  sourceUrls: string[],
  draftAnswer: string | null | undefined,
): GroupedResearchSources {
  const citedIndices = extractCitedSourceIndices(draftAnswer)
  const cited: SourceGroup[] = []
  const retrievedNotCited: SourceGroup[] = []

  sourceUrls.forEach((url, i) => {
    const index = i + 1 // original 1-based citation index
    const item = { index, url }
    if (citedIndices.has(index)) cited.push(item)
    else retrievedNotCited.push(item)
  })

  // Also include cited markers that point outside known source_urls as unmapped?
  // We can't map them to a URL; ignore here and keep display honest.

  return { cited, retrievedNotCited }
}
