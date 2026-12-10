import type { AxiosResponse } from 'axios'
import { formatDateStamp } from './time'

/**
 * CSV 导出下载工具（05 §5.2）。
 * 后端返回 `text/csv` + `Content-Disposition`，前端负责保存 Blob；
 * 业务导出可传入更易读的文件名（活动标题 + 状态 + 日期，D-QA-02）。
 */

const FALLBACK_FILENAME = 'export.csv'

/** 文件名中不允许出现的字符：路径分隔符与 Windows 保留字符。 */
const UNSAFE_FILENAME_CHARS = '\\/:*?"<>|'

const MAX_TITLE_LENGTH = 40
const MAX_STATUS_LENGTH = 20

/** 将非法字符与控制字符替换为空格（按码点判断，避免控制字符正则）。 */
function replaceUnsafeChars(value: string): string {
  let result = ''
  for (const char of value) {
    const code = char.codePointAt(0) ?? 0
    const unsafe = code < 0x20 || code === 0x7f || UNSAFE_FILENAME_CHARS.includes(char)
    result += unsafe ? ' ' : char
  }
  return result
}

/**
 * 净化单个文件名片段：替换非法字符与控制字符、压缩空白，
 * 去掉首尾的 `-`/`.`，并按长度截断。中文等 Unicode 字符保留。
 */
export function sanitizeFilenamePart(value: string, maxLength = MAX_TITLE_LENGTH): string {
  return replaceUnsafeChars(value)
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^[-.]+|[-.]+$/g, '')
    .slice(0, maxLength)
    .replace(/[-.]+$/g, '')
}

export interface RegistrationExportFilenameOptions {
  eventId: string
  title: string
  /** 当前导出筛选，如 active / checked_in / all。 */
  status: string
  /** 活动开始时间；后端按 Asia/Shanghai 的日期生成文件名。 */
  startAt: string | number | Date
}

/**
 * 生成导出文件名：`event-<id8>-<标题>-<状态>-<YYYYMMDD>.csv`。
 * D-QA-02 要求文件名包含活动标题、状态与日期，同时保留活动 ID 前 8 位。
 */
export function buildRegistrationExportFilename(
  options: RegistrationExportFilenameOptions,
): string {
  const id = options.eventId.replace(/-/g, '').slice(0, 8) || 'unknown'
  const title = sanitizeFilenamePart(options.title) || 'event'
  const status = sanitizeFilenamePart(options.status, MAX_STATUS_LENGTH) || 'all'
  const stamp = formatDateStamp(options.startAt) || formatDateStamp(new Date())
  return `event-${id}-${title}-${status}-${stamp}.csv`
}

/** 解析 `Content-Disposition` 中的文件名，兼容 `filename*`（RFC 5987）。 */
export function parseFilename(contentDisposition: string | null | undefined): string | null {
  if (!contentDisposition) return null

  const encoded = /filename\*\s*=\s*(?:UTF-8'')?([^;]+)/i.exec(contentDisposition)
  if (encoded?.[1]) {
    try {
      return decodeURIComponent(encoded[1].trim().replace(/^"|"$/g, ''))
    } catch {
      // 非法编码时回退到 filename。
    }
  }

  const plain = /filename\s*=\s*"?([^";]+)"?/i.exec(contentDisposition)
  return plain?.[1]?.trim() ?? null
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

/**
 * 保存后端导出的 CSV 响应。
 * 传入 `filenameOverride` 时优先使用（业务可读文件名）；否则使用
 * `Content-Disposition`，再退化到兜底名称。
 */
export function downloadCsvResponse(
  response: AxiosResponse<Blob>,
  filenameOverride?: string,
): void {
  const filename =
    filenameOverride?.trim() ||
    parseFilename(response.headers['content-disposition'] as string | undefined) ||
    FALLBACK_FILENAME
  downloadBlob(response.data, filename)
}
