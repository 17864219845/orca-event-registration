import type {
  EventDetail,
  EventSummary,
  MyRegistration,
  RegistrationSummary,
} from '@/types'

export function makeEventSummary(overrides: Partial<EventSummary> = {}): EventSummary {
  return {
    id: 'e1',
    title: '安全培训',
    category: { id: 'c1', name: '培训' },
    status: 'published',
    start_at: '2999-01-01T10:00:00+08:00',
    end_at: '2999-01-01T12:00:00+08:00',
    location: '总部大楼',
    capacity: 20,
    active_count: 5,
    registration_deadline: '2998-12-31T18:00:00+08:00',
    ...overrides,
  }
}

export function makeEventDetail(overrides: Partial<EventDetail> = {}): EventDetail {
  return {
    id: 'e1',
    title: '安全培训',
    description: '安全生产专题培训。',
    category: { id: 'c1', name: '培训' },
    organizer: { id: 'o1', display_name: '张组织' },
    status: 'published',
    start_at: '2999-01-01T10:00:00+08:00',
    end_at: '2999-01-01T12:00:00+08:00',
    location: '总部大楼',
    capacity: 20,
    active_count: 5,
    registration_deadline: '2998-12-31T18:00:00+08:00',
    registration_open: true,
    registration_closed_reason: null,
    is_registered: false,
    my_registration: null,
    published_at: '2026-01-01T00:00:00+08:00',
    cancelled_at: null,
    finished_at: null,
    cancel_reason: null,
    created_at: '2026-01-01T00:00:00+08:00',
    updated_at: '2026-01-01T00:00:00+08:00',
    ...overrides,
  }
}

export function makeRegistration(
  overrides: Partial<RegistrationSummary> = {},
): RegistrationSummary {
  return {
    id: 'r1',
    event_id: 'e1',
    user: { id: 'u1', username: 'li01', display_name: '李参与' },
    status: 'registered',
    registered_at: '2026-01-02T09:00:00+08:00',
    cancelled_at: null,
    checked_in_at: null,
    checked_in_by: null,
    ...overrides,
  }
}

export function makeMyRegistration(
  overrides: Partial<MyRegistration> = {},
): MyRegistration {
  return {
    id: 'r1',
    event: {
      id: 'e1',
      title: '安全培训',
      status: 'published',
      start_at: '2999-01-01T10:00:00+08:00',
      end_at: '2999-01-01T12:00:00+08:00',
      location: '总部大楼',
      cancel_reason: null,
    },
    status: 'registered',
    registered_at: '2026-01-02T09:00:00+08:00',
    cancelled_at: null,
    checked_in_at: null,
    checked_in_by: null,
    ...overrides,
  }
}

export function makePageMeta(total: number) {
  return { page: 1, page_size: 20, total, total_pages: total > 0 ? 1 : 0 }
}
