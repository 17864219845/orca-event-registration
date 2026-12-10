import { describe, expect, it } from 'vitest'
import { HttpResponse, http } from 'msw'
import EventEditView from '@/views/EventEditView.vue'
import { server } from '../msw/server'
import { makeEventDetail, makePageMeta } from '../helpers/fixtures'
import { flushAll, makeUser, mountView } from '../helpers/ui'

const category = {
  id: 'c1',
  name: '培训',
  description: null,
  sort_order: 0,
  is_active: true,
  created_at: '2026-01-01T00:00:00+08:00',
  updated_at: '2026-01-01T00:00:00+08:00',
}

function categoryHandler() {
  return http.get('*/api/v1/categories', () =>
    HttpResponse.json({ data: [category], meta: makePageMeta(1) }),
  )
}

async function fillCreateForm(wrapper: Awaited<ReturnType<typeof mountView>>['wrapper']) {
  await wrapper.get('input[placeholder="请输入活动标题"]').setValue('新活动')
  await wrapper.get('input[placeholder="请输入活动地点"]').setValue('总部大楼')

  const selects = wrapper.findAllComponents({ name: 'ElSelect' })
  selects[0].vm.$emit('update:modelValue', 'c1')
  selects[0].vm.$emit('change', 'c1')

  const pickers = wrapper.findAllComponents({ name: 'ElDatePicker' })
  pickers[0].vm.$emit('update:modelValue', '2999-01-01 10:00')
  pickers[1].vm.$emit('update:modelValue', '2999-01-01 12:00')
  pickers[2].vm.$emit('update:modelValue', '2998-12-31 18:00')
  await flushAll(2)
}

describe('EventEditView 新建/编辑活动', () => {
  it('新建活动提交 ISO 8601 +08:00 时间并跳转管理页', async () => {
    const captured: { payload: Record<string, unknown> | null } = { payload: null }
    server.use(
      categoryHandler(),
      http.post('*/api/v1/events', async ({ request }) => {
        captured.payload = (await request.json()) as Record<string, unknown>
        return HttpResponse.json(
          { data: makeEventDetail({ status: 'draft', title: '新活动' }) },
          { status: 201 },
        )
      }),
    )

    const { wrapper } = await mountView(EventEditView, {
      path: '/manage/events/new',
      user: makeUser('organizer'),
    })

    await fillCreateForm(wrapper)
    await wrapper.get('[data-test="save-event"]').trigger('click')
    await flushAll(6)

    expect(captured.payload).not.toBeNull()
    expect(captured.payload?.title).toBe('新活动')
    expect(captured.payload?.category_id).toBe('c1')
    expect(captured.payload?.location).toBe('总部大楼')
    expect(captured.payload?.start_at).toBe('2999-01-01T10:00:00+08:00')
    expect(captured.payload?.end_at).toBe('2999-01-01T12:00:00+08:00')
    expect(captured.payload?.registration_deadline).toBe('2998-12-31T18:00:00+08:00')
  })

  it('结束时间早于开始时间、截止晚于开始时阻止提交并提示', async () => {
    let postCalls = 0
    server.use(
      categoryHandler(),
      http.post('*/api/v1/events', async ({ request }) => {
        postCalls += 1
        await request.json()
        return HttpResponse.json({ data: makeEventDetail() }, { status: 201 })
      }),
    )

    const { wrapper } = await mountView(EventEditView, {
      path: '/manage/events/new',
      user: makeUser('organizer'),
    })

    await wrapper.get('input[placeholder="请输入活动标题"]').setValue('时间错误活动')
    await wrapper.get('input[placeholder="请输入活动地点"]').setValue('总部大楼')
    const selects = wrapper.findAllComponents({ name: 'ElSelect' })
    selects[0].vm.$emit('update:modelValue', 'c1')
    selects[0].vm.$emit('change', 'c1')

    const pickers = wrapper.findAllComponents({ name: 'ElDatePicker' })
    pickers[0].vm.$emit('update:modelValue', '2999-01-02 10:00')
    pickers[1].vm.$emit('update:modelValue', '2999-01-01 10:00')
    pickers[2].vm.$emit('update:modelValue', '2999-01-03 10:00')
    await flushAll(2)

    expect(
      (wrapper.get('input[placeholder="选择开始时间"]').element as HTMLInputElement)
        .value,
    ).toBe('2999-01-02 10:00')
    expect(
      (wrapper.get('input[placeholder="选择结束时间"]').element as HTMLInputElement)
        .value,
    ).toBe('2999-01-01 10:00')

    await wrapper.get('[data-test="save-event"]').trigger('click')
    await flushAll(4)
    // el-form-item 的错误提示经过 100ms 防抖后才渲染
    await new Promise((resolve) => setTimeout(resolve, 150))
    await flushAll(2)

    expect(postCalls).toBe(0)
    expect(wrapper.text()).toContain('结束时间必须晚于开始时间')
    expect(wrapper.text()).toContain('报名截止时间不能晚于开始时间')
  })

  it('已发布活动锁定时间/地点/报名截止，仅提交可改字段', async () => {
    const captured: { payload: Record<string, unknown> | null; url: string } = {
      payload: null,
      url: '',
    }
    server.use(
      categoryHandler(),
      http.get('*/api/v1/events/:id', () =>
        HttpResponse.json({ data: makeEventDetail({ status: 'published' }) }),
      ),
      http.patch('*/api/v1/events/:id', async ({ request }) => {
        captured.url = request.url
        captured.payload = (await request.json()) as Record<string, unknown>
        return HttpResponse.json({ data: makeEventDetail({ status: 'published' }) })
      }),
    )

    const { wrapper } = await mountView(EventEditView, {
      path: '/manage/events/e1/edit',
      user: makeUser('organizer'),
    })

    expect(wrapper.text()).toContain('活动已发布')
    expect(
      wrapper.get('input[placeholder="选择开始时间"]').attributes('disabled'),
    ).toBeDefined()
    expect(
      wrapper.get('input[placeholder="请输入活动地点"]').attributes('disabled'),
    ).toBeDefined()

    await wrapper.get('input[placeholder="请输入活动标题"]').setValue('更新后的标题')
    await wrapper.get('[data-test="save-event"]').trigger('click')
    await flushAll(6)

    expect(captured.url).toContain('/events/e1')
    expect(captured.payload?.title).toBe('更新后的标题')
    expect(captured.payload).not.toHaveProperty('start_at')
    expect(captured.payload).not.toHaveProperty('end_at')
    expect(captured.payload).not.toHaveProperty('location')
    expect(captured.payload).not.toHaveProperty('registration_deadline')
    expect(captured.payload).not.toHaveProperty('category_id')
  })
})
