import { fetchJson, request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }
export type { EntryRow }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ---------------------------------------------------------------- 档案章节与确认发布
export type Chapter = {
  code: string
  title: string
  content: string
  signed: boolean
  reviewer: string
  signed_at: string
}

export type Publication = EntryRow & {
  凭据编号: string
  档案记录id: number
  档案编号: string
  档案版本: string
  发布人: string
  发布时间: string
  选入章节: string[]
  发布内容: Record<string, { title: string; reviewer: string; content: string }>
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  if (!response.ok) throw new Error('接口请求失败')
  return (await response.json()) as T
}

export async function listChapters(entryId: number): Promise<Chapter[]> {
  return (await fetchJson<{ items: Chapter[] }>(`/api/archive_report/${entryId}/chapters`)).items
}

export async function saveChapter(
  entryId: number,
  chapter: { code: string; title: string; content: string },
): Promise<ActionResult> {
  return postJson(`/api/archive_report/${entryId}/chapters`, chapter)
}

export async function signChapter(
  entryId: number,
  code: string,
  reviewer: string,
): Promise<ActionResult> {
  return postJson(`/api/archive_report/${entryId}/chapters/sign`, { code, reviewer })
}

export async function startPublication(
  entryId: number,
  chapterCodes: string[],
  publisher: string,
): Promise<ActionResult> {
  return postJson(`/api/archive_report/${entryId}/publications`, {
    chapter_codes: chapterCodes,
    publisher,
  })
}

export async function confirmPublication(entryId: number): Promise<ActionResult> {
  return postJson(`/api/archive_report/${entryId}/publications/confirm`, {})
}

export async function listPublications(entryId: number): Promise<Publication[]> {
  return (
    await fetchJson<{ items: Publication[] }>(`/api/archive_report/${entryId}/publications`)
  ).items
}

export async function traceChapter(
  entryId: number,
  code: string,
): Promise<{
  档案记录id: number
  档案编号: string
  工作稿版本: string
  chapter: Chapter
  publications: {
    publication_id: number
    凭据编号: string
    档案版本: string
    发布时间: string
    status: string
    snapshot: { title: string; reviewer: string; content: string }
  }[]
}> {
  return fetchJson(`/api/archive_report/${entryId}/chapters/${code}/trace`)
}

// ---------------------------------------------------------------- 开工许可与材料
export type PermitSegment = {
  code: string
  title: string
  status: string
  发布凭据编号: string
  档案版本: string
  发布内容: string
  失效原因?: string
}

export async function openPermit(payload: {
  plan_code: string
  publication_id: number
  chapter_codes: string[]
  keeper: string
}): Promise<ActionResult> {
  return postJson('/api/conserve_plan/permits', payload)
}

export async function startPermitSegments(
  permitId: number,
  chapterCodes: string[],
  startTime = '',
): Promise<ActionResult> {
  return postJson(`/api/conserve_plan/permits/${permitId}/start`, {
    chapter_codes: chapterCodes,
    start_time: startTime,
  })
}

export type PermitDecision = {
  方案编号: string
  方案状态: string
  可保留开工范围: string[]
  需分段重新办理: string[]
  待退回材料: string[]
  segments: Record<string, unknown>[]
  materials: {
    领用编号: string
    许可编号: string
    章节代码: string
    材料名称: string
    数量: string
    状态: string
    处置建议: string
  }[]
  未签审章节: { 档案编号: string; 章节代码: string; 章节标题: string }[]
}

export async function getPermitDecision(planCode: string): Promise<PermitDecision> {
  return fetchJson(`/api/conserve_plan/${encodeURIComponent(planCode)}/permit-decision`)
}

export async function createRequisition(payload: {
  permit_id: number
  chapter_code: string
  material_name: string
  quantity: string
  keeper: string
}): Promise<ActionResult> {
  return postJson('/api/material_requisition/create', payload)
}

export async function returnMaterial(
  requisitionId: number,
  remark = '',
): Promise<ActionResult> {
  return postJson(`/api/material_requisition/${requisitionId}/return`, { remark })
}
