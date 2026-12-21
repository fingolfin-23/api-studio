<script setup lang="ts">
import {
  call,
  download,
  draft,
  methods,
  pairs,
  parseCollection,
  payload,
  type Draft,
  type Result,
  type Run,
} from '../studio'
import { isDark, toggleDark } from '../composables/dark'

const logo = '/favicon.svg'
const examples = [
  draft('List users', 'users'),
  draft('Get post', 'posts/1'),
  draft('Create post', 'posts', 'POST', '{\n  "title": "Hello"\n}'),
]
examples[0]!.params.unshift({ on: true, key: 'id', value: '1' })
const saved = ref<Draft[]>(examples)
const notice = ref('')
const storage = 'api-studio-v1'
try {
  const data = localStorage.getItem(storage)
  if (data) saved.value = parseCollection(data)
} catch {
  notice.value = 'Unable to read saved requests.'
}
const search = ref('')
const groups = computed(() =>
  Object.entries(
    Object.groupBy(
      saved.value.filter((x) =>
        [x.group, x.name, x.method, x.url].join(' ').toLowerCase().includes(search.value.toLowerCase()),
      ),
      (x) => x.group,
    ),
  ),
)
const mobile = useMediaQuery('(max-width: 760px)')
const sidebar = ref(!mobile.value)
watch(mobile, (v) => (sidebar.value = !v))
const analytics = ref(false)
const history = shallowRef<Run[]>([])
const connection = ref('Connecting…')
async function refresh() {
  try {
    history.value = await call<Run[]>('/history')
    connection.value = 'Ready'
  } catch {
    connection.value = 'Backend offline'
  }
}
onMounted(refresh)

let id = 0
function tab(request: Draft) {
  return {
    id: id++,
    d: JSON.parse(JSON.stringify(request)) as Draft,
    config: 'Params',
    view: 'Body',
    busy: false,
    error: '',
    result: undefined as Result | undefined,
  }
}
const tabs = ref([tab(saved.value[0] ?? draft())])
const active = ref(0)
const current = computed(() => tabs.value.find((t) => t.id === active.value)!)
const d = computed(() => current.value.d)
function open(request = draft()) {
  const t = tab(request)
  tabs.value.push(t)
  active.value = t.id
  analytics.value = false
  if (mobile.value) sidebar.value = false
  nextTick(() => document.querySelector('.worktabs .selected')?.scrollIntoView?.({ block: 'nearest' }))
}
function close(i: number) {
  const t = tabs.value[i]!
  if (t.busy) return
  tabs.value.splice(i, 1)
  if (!tabs.value.length) open()
  else if (active.value === t.id) active.value = tabs.value.at(-1)!.id
}
async function send() {
  const t = current.value
  if (t.busy || analytics.value) return
  t.busy = true
  t.result = undefined
  t.error = ''
  t.view = 'Body'
  try {
    t.result = await call<Result>('/send', payload(t.d))
  } catch (e) {
    t.error = (e as Error).message
  } finally {
    t.busy = false
    refresh()
  }
}
const output = computed(() => {
  const r = current.value.result
  if (!r) return ''
  if (current.value.view === 'Headers') return r.headers.map((h) => h.join(': ')).join('\n')
  if (current.value.view === 'Body') {
    try {
      return JSON.stringify(JSON.parse(r.body), null, 2)
    } catch {
      return r.body || 'Empty response body'
    }
  }
  return r.body
})
const naming = reactive({ name: '', group: '' })
const dialog = ref<HTMLDialogElement>()
const file = ref<HTMLInputElement>()
function serialize(list: Draft[]) {
  for (const item of list) {
    const url = URL.parse(item.url, location.origin)
    if (url?.username || url?.password) {
      notice.value = 'Remove credentials from request URLs before saving, importing or exporting.'
      return
    }
  }
  return JSON.stringify(
    list.map((x) => ({
      ...x,
      headers: x.headers.filter((h) => !/(auth|cookie|token|key|secret|password)/i.test(h.key)),
    })),
  )
}
function exportCollections() {
  const data = serialize(saved.value)
  if (data) download(data, 'collections.json')
}
function persist(list: Draft[]) {
  try {
    const data = serialize(list)
    if (!data) return false
    if (new Blob([data]).size > 4000000) throw Error()
    const checked = parseCollection(data)
    localStorage.setItem(storage, data)
    saved.value = checked
    return true
  } catch {
    notice.value = 'Check names and collection size. Storage may be full.'
    return false
  }
}
function navigate(showAnalytics:boolean) {
  analytics.value = showAnalytics
  if (mobile.value) sidebar.value = false
}
function showSave() {
  naming.name = d.value.name
  naming.group = d.value.group
  dialog.value?.showModal()
}
function save() {
  const item = JSON.parse(JSON.stringify(d.value)) as Draft
  Object.assign(item, naming)
  const index = saved.value.findIndex((x) => x.group === item.group && x.name === item.name)
  const list = saved.value.slice()
  if (index >= 0) list[index] = item
  else list.push(item)
  dialog.value?.close()
  if (persist(list)) {
    Object.assign(d.value, naming)
    notice.value = 'Request saved'
  }
}
async function importFile() {
  const input = file.value!
  const source = input.files?.[0]
  if (!source) return
  input.value = ''
  try {
    if (source.size > 4000000) throw Error()
    const list = parseCollection(await source.text())
    const incoming = list.filter(x => !saved.value.some(y => JSON.stringify(y) === JSON.stringify(x)))
    for (const x of incoming) {
      if (saved.value.some((y) => y.group === x.group && y.name === x.name)) throw Error()
    }
    if (new Set(list.map((x) => JSON.stringify([x.group, x.name]))).size !== list.length) throw Error()
    if (persist([...saved.value, ...incoming])) notice.value = 'Collection imported'
  } catch {
    notice.value = 'Import failed. Check format, size and duplicate names.'
  }
}
function remove(item: Draft) {
  if (confirm('Remove ' + item.name + ' from ' + item.group + '?'))
    persist(saved.value.filter((x) => x !== item))
}
onKeyStroke('Enter', (e) => {
  if ((e.ctrlKey || e.metaKey) && !dialog.value?.open) send()
})
</script>

<template>
  <a class="skip" href="#workspace">Skip to workspace</a>
  <header class="line">
    <button aria-label="Toggle sidebar" :aria-expanded="sidebar" @click="sidebar = !sidebar">
      <i i-carbon-side-panel-open />
    </button>
    <strong class="brand"><img alt="" :src="logo" width="26" />API Studio</strong>
    <button
      :aria-pressed="!analytics"
      @click="navigate(false)"
    >
      <i i-carbon-code />Request
    </button>
    <button
      :aria-pressed="analytics"
      @click="navigate(true)"
    >
      <i i-carbon-chart-column />Analytics
    </button>
    <button class="theme" aria-label="Toggle dark theme" @click="toggleDark()">
      <i v-if="isDark" i-carbon-sun /><i v-else i-carbon-moon />
    </button>
  </header>
  <div class="shell">
    <aside v-if="sidebar">
      <button class="primary wide" @click="open()"><i i-carbon-add />New request</button>
      <label class="search"
        ><i i-carbon-search /><input
          v-model="search"
          type="search"
          aria-label="Search collections"
          placeholder="Search collections and requests…"
      /></label>
      <div class="line">
        <h2>Collections</h2>
        <input ref="file" type="file" accept=".json" hidden @change="importFile" />
        <button title="Import collections" aria-label="Import collections" @click="file?.click()">
          <i i-carbon-upload />
        </button>
        <button
          title="Export collections"
          aria-label="Export collections"
          @click="exportCollections"
        >
          <i i-carbon-download />
        </button>
      </div>
      <p v-if="!groups.length">No matching requests</p>
      <details v-for="[group, items] in groups" :key="group" open>
        <summary><i i-carbon-folder />{{ group }}</summary>
        <div
          v-for="item in items"
          :key="item.name"
          class="entry"
          :class="{ chosen: item.group === d.group && item.name === d.name && !analytics }"
        >
          <button @click="open(item)">
            <b :data-method="item.method">{{ item.method }}</b
            >{{ item.name }}
          </button>
          <button :aria-label="'Remove ' + item.name" @click="remove(item)"><i i-carbon-trash-can /></button>
        </div>
      </details>
      <details open class="past">
        <summary><i i-carbon-recently-viewed />History</summary>
        <div v-if="!history.length" class="empty">
          <i i-carbon-box /><strong>{{ connection === 'Ready' ? 'No history yet' : connection }}</strong>
          <button v-if="connection === 'Backend offline'" @click="refresh">Retry</button>
          <small v-else>Requests you send will appear here.</small>
        </div>
        <div v-for="r in history" :key="r.id" class="run">
          <b :data-method="r.method">{{ r.method }}</b> {{ r.status || 'Error' }} · {{ r.ms }} ms
          <small>{{ r.endpoint }}<br />{{ new Date(r.time).toLocaleString() }}</small>
        </div>
      </details>
    </aside>
    <main id="workspace" spellcheck="false">
      <Dashboard v-if="analytics" />
      <template v-else>
        <nav class="worktabs">
          <div v-for="(t, i) in tabs" :key="t.id" :class="{ selected: t.id === active }">
            <button @click="active = t.id">
              <b :data-method="t.d.method">{{ t.d.method }}</b
              >{{ t.d.name }}
            </button>
            <button :disabled="t.busy" :aria-label="'Close ' + t.d.name" @click="close(i)">
              <i i-carbon-close />
            </button>
          </div>
          <button aria-label="New tab" @click="open()"><i i-carbon-add /></button>
        </nav>
        <section class="editor">
          <div class="line">
            <h1>{{ d.name }}</h1>
            <button
              class="outlineBtn"
              @click="showSave"
            >
              <i i-carbon-save />Save
            </button>
          </div>
          <form class="address" autocomplete="off" @submit.prevent="send">
            <select v-model="d.method" aria-label="HTTP method" :data-verb="d.method">
              <option v-for="m in methods" :key="m">{{ m }}</option>
            </select>
            <input v-model="d.url" aria-label="URL" placeholder="https://api.example.com/users" required />
            <button class="primary" :disabled="current.busy">
              <i i-carbon-send-alt />{{ current.busy ? 'Sending…' : 'Send' }}
            </button>
          </form>
          <nav class="strip">
            <button
              v-for="(icon, k) in {
                Params: 'i-carbon-settings-adjust',
                Headers: 'i-carbon-code-reference',
                Body: 'i-carbon-document',
                Tests: 'i-carbon-chemistry',
              }"
              :key="k"
              :aria-pressed="current.config === k"
              @click="current.config = k"
            >
              <i :class="icon" />{{ k
              }}<small v-if="k === 'Params' && pairs(d.params).length">{{ pairs(d.params).length }}</small>
            </button>
          </nav>
          <div class="config">
            <PairTable v-if="current.config === 'Params'" v-model="d.params" />
            <PairTable v-else-if="current.config === 'Headers'" v-model="d.headers" />
            <textarea
              v-else-if="current.config === 'Body'"
              v-model="d.body"
              placeholder="JSON body…"
              aria-label="JSON body"
            />
            <div v-else class="checks">
              <label>Status equals<input v-model="d.status" placeholder="200" inputmode="numeric" /></label>
              <label
                >Maximum time (ms)<input v-model="d.limit" placeholder="1000" inputmode="decimal"
              /></label>
              <label>JSON path<input v-model="d.path" placeholder="users.0.id" /></label>
              <label>Expected JSON<input v-model="d.expected" placeholder='1 or "text"' /></label>
            </div>
          </div>
        </section>
        <section class="response" aria-live="polite">
          <div class="line">
            <h2>Response</h2>
            <template v-if="current.result"
              ><strong :class="{ bad: current.result.status < 200 || current.result.status >= 300 }">{{
                current.result.status || 'Error'
              }}</strong
              >{{ current.result.ms }} ms · {{ current.result.size }} B</template
            >
          </div>
          <div v-if="current.error || current.result?.error" class="empty bad" role="alert">
            {{ current.error || current.result?.error }}
          </div>
          <div v-else-if="!current.result" class="empty">
            <div class="plane"><i i-carbon-send-alt /></div>
            <strong>{{
              current.busy ? 'Waiting for response…' : 'Send a request to see the response'
            }}</strong>
            <kbd>Ctrl &nbsp; Enter</kbd>
          </div>
          <template v-else>
            <nav class="strip">
              <button
                v-for="v in ['Body', 'Raw', 'Headers', 'Tests']"
                :key="v"
                :aria-pressed="current.view === v"
                @click="current.view = v"
              >
                {{ v }}
              </button>
            </nav>
            <div v-if="current.view === 'Tests'">
              <p v-if="!Object.keys(current.result.checks).length">
                Add assertions in the request Tests tab.
              </p>
              <p v-for="(pass, k) in current.result.checks" :key="k">
                {{ k }} — {{ pass ? 'Passed' : 'Failed' }}
              </p>
            </div>
            <pre v-else tabindex="0">{{ output }}</pre>
          </template>
        </section>
      </template>
    </main>
  </div>
  <footer class="line">
    <span :class="{ bad: connection !== 'Ready' }">●</span>{{ connection }}<small>Local workspace</small>
  </footer>
  <dialog ref="dialog">
    <form @submit.prevent="save">
      <h2>Save request</h2>
      <label>Name<input v-model.trim="naming.name" required maxlength="80" /></label>
      <label>Collection<input v-model.trim="naming.group" required maxlength="80" list="groups" /></label>
      <datalist id="groups">
        <option v-for="g in new Set(saved.map((x) => x.group))" :key="g">{{ g }}</option>
      </datalist>
      <p>
        Saving replaces a matching name. Common authentication headers are omitted. Remove secrets from all
        other fields before saving or exporting.
      </p>
      <div class="line">
        <button type="button" @click="dialog?.close()">Cancel</button
        ><button class="primary">Save request</button>
      </div>
    </form>
  </dialog>
  <button v-if="notice" class="notice" aria-live="polite" @click="notice = ''">
    {{ notice }} <i i-carbon-close />
  </button>
</template>


