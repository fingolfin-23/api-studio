import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi, afterEach } from 'vitest'
import Studio from '../src/pages/index.vue'
import { draft, payload, parseCollection } from '../src/studio'

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
})

it('round trips collections and appends enabled parameters', () => {
  const d = draft('Example', 'posts?a=b')
  d.params = [
    { on: true, key: 'query', value: 'a & b' },
    { on: false, key: 'token', value: 'secret' },
  ]
  expect(parseCollection(JSON.stringify([d]))).toEqual([d])
  expect(payload(d).url).toContain('?a=b&query=a+%26+b')
  expect(() => parseCollection('[{}]')).toThrow()
})

it('sends a request, treats HTML as text, opens a new tab and shows analytics', async () => {
  const fetcher = vi.fn(async (url: string) => ({
    ok: true,
    json: async () =>
      url.endsWith('/send')
        ? { status: 200, body: '<script>alert(1)</script>', headers: [], checks: {}, ms: 10, size: 25 }
        : url.endsWith('/analytics')
          ? {
              total: 1,
              success: 100,
              failure: 0,
              average: 10,
              median: 10,
              codes: { 200: 1 },
              trend: [{ ms: 10, time: 'now' }],
              slow: [],
            }
          : [],
  }))
  vi.stubGlobal('fetch', fetcher)
  const ui = mount(Studio)
  await ui.get('.address').trigger('submit')
  await flushPromises()
  expect(ui.get('pre').text()).toContain('<script>')
  expect(ui.find('script').exists()).toBe(false)
  expect(fetcher).toHaveBeenCalledWith(
    expect.stringContaining('/send'),
    expect.objectContaining({ body: expect.stringContaining('users?id=1') }),
  )
  await ui.get('[aria-label="New tab"]').trigger('click')
  expect(ui.get('h1').text()).toBe('Untitled request')
  await ui.get('header button[aria-pressed=false]').trigger('click')
  await flushPromises()
  expect(ui.get('.metrics').text()).toContain('100%')
  ui.unmount()
})

it('saves collections without authentication headers and restores requests', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => [] })))
  const ui = mount(Studio)
  await ui.get('.strip button:nth-child(2)').trigger('click')
  await ui.get('[aria-label="Key 1"]').setValue('Authorization')
  await ui.get('[aria-label="Value 1"]').setValue('Bearer private')
  const dialog = ui.get('dialog').element as HTMLDialogElement
  dialog.showModal = vi.fn()
  dialog.close = vi.fn()
  await ui.get('.outlineBtn').trigger('click')
  await ui.get('dialog input').setValue('My users')
  await ui.get('dialog form').trigger('submit')
  const data = localStorage.getItem('api-studio-v1')!
  expect(data).not.toContain('Bearer private')
  expect(parseCollection(data).at(-1)?.name).toBe('My users')
  ui.unmount()
  const restored = mount(Studio)
  expect(restored.get('aside').text()).toContain('My users')
  restored.unmount()
})

it('rejects URL credentials during collection import, then imports and exports a safe POST', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => [] })))
  const ui = mount(Studio)
  const input = ui.get('input[type=file]')
  const post = draft('New post', 'posts', 'POST', '{"title":"Example"}')
  const upload = async (url: string) => {
    const text = JSON.stringify([{ ...post, url }])
    Object.defineProperty(input.element, 'files', {
      configurable: true, value: [{ size: text.length, text: async () => text }],
    })
    await input.trigger('change')
    await flushPromises()
  }
  await upload('https://test:private@example.org/posts')
  expect(localStorage.getItem('api-studio-v1')).toBeNull()
  await upload(post.url)
  expect(ui.get('aside').text()).toContain(post.name)
  const makeUrl = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:test')
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  await ui.get('[aria-label="Export collections"]').trigger('click')
  expect(click).toHaveBeenCalledOnce()
  const blob = makeUrl.mock.calls[0]![0] as Blob
  expect(parseCollection(await blob.text()).at(-1)).toEqual(post)
  ui.unmount()
  vi.restoreAllMocks()
})
