import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AxiosResponse } from 'axios'
import {
  buildRegistrationExportFilename,
  downloadCsvResponse,
  parseFilename,
} from '@/utils/csv'

describe('utils/csv parseFilename', () => {
  it('解析普通 filename 与 RFC 5987 filename*', () => {
    expect(parseFilename('attachment; filename="event-abc-registrations.csv"')).toBe(
      'event-abc-registrations.csv',
    )
    expect(
      parseFilename(
        "attachment; filename=\"fallback.csv\"; filename*=UTF-8''%E5%B9%B4%E7%BB%88.csv",
      ),
    ).toBe('年终.csv')
    expect(parseFilename(null)).toBeNull()
  })
})

describe('utils/csv buildRegistrationExportFilename（D-QA-02）', () => {
  it('包含活动 ID 前 8 位、标题、状态与开始日期', () => {
    expect(
      buildRegistrationExportFilename({
        eventId: '9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e',
        title: '年终晚会',
        status: 'active',
        startAt: '2026-12-10T19:30:00+08:00',
      }),
    ).toBe('event-9b8c7d6e-年终晚会-active-20261210.csv')
  })

  it('净化路径/保留字符与控制字符，并压缩空白', () => {
    expect(
      buildRegistrationExportFilename({
        eventId: 'abcdef12-0000-0000-0000-000000000000',
        title: ' a/b:c*?"<>|d\n\t e ',
        status: 'checked_in',
        startAt: '2026-12-10T19:30:00+08:00',
      }),
    ).toBe('event-abcdef12-a-b-c-d-e-checked_in-20261210.csv')
  })

  it('标题为空时回退 event，超长标题截断', () => {
    expect(
      buildRegistrationExportFilename({
        eventId: 'abcdef12-0000-0000-0000-000000000000',
        title: '   ',
        status: 'all',
        startAt: '2026-12-10T19:30:00+08:00',
      }),
    ).toBe('event-abcdef12-event-all-20261210.csv')

    const filename = buildRegistrationExportFilename({
      eventId: 'abcdef12-0000-0000-0000-000000000000',
      title: 'x'.repeat(80),
      status: 'registered',
      startAt: '2026-12-10T19:30:00+08:00',
    })
    expect(filename).toBe(`event-abcdef12-${'x'.repeat(40)}-registered-20261210.csv`)
  })

  it('日期按 Asia/Shanghai 截取', () => {
    // UTC 2026-12-10T16:30Z = 上海 2026-12-11 00:30。
    expect(
      buildRegistrationExportFilename({
        eventId: 'abcdef12-0000-0000-0000-000000000000',
        title: '跨日',
        status: 'active',
        startAt: '2026-12-10T16:30:00Z',
      }),
    ).toBe('event-abcdef12-跨日-active-20261211.csv')
  })
})

describe('utils/csv downloadCsvResponse', () => {
  const createDescriptor = Object.getOwnPropertyDescriptor(URL, 'createObjectURL')
  const revokeDescriptor = Object.getOwnPropertyDescriptor(URL, 'revokeObjectURL')

  beforeEach(() => {
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      writable: true,
      value: vi.fn(() => 'blob:test'),
    })
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      writable: true,
      value: vi.fn(),
    })
  })

  afterEach(() => {
    if (createDescriptor) {
      Object.defineProperty(URL, 'createObjectURL', createDescriptor)
    } else {
      Reflect.deleteProperty(URL, 'createObjectURL')
    }
    if (revokeDescriptor) {
      Object.defineProperty(URL, 'revokeObjectURL', revokeDescriptor)
    } else {
      Reflect.deleteProperty(URL, 'revokeObjectURL')
    }
  })

  function fakeResponse(contentDisposition: string): AxiosResponse<Blob> {
    return {
      data: new Blob(['id,name']),
      headers: { 'content-disposition': contentDisposition },
    } as unknown as AxiosResponse<Blob>
  }

  it('传入可读文件名时优先于 Content-Disposition', () => {
    let downloaded = ''
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      downloaded = this.download
    })

    downloadCsvResponse(
      fakeResponse('attachment; filename="event-server.csv"'),
      'event-abcdef12-年终晚会-active-20261210.csv',
    )

    expect(downloaded).toBe('event-abcdef12-年终晚会-active-20261210.csv')
  })

  it('未传文件名时回退 Content-Disposition', () => {
    let downloaded = ''
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      downloaded = this.download
    })

    downloadCsvResponse(fakeResponse('attachment; filename="event-server.csv"'))

    expect(downloaded).toBe('event-server.csv')
  })
})
