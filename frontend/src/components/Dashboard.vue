<script setup lang="ts">
import { api, call, download, type Stats } from '../studio'
const stats = shallowRef<Stats>()
const error = ref('')
async function load() {
  error.value = ''
  try {
    stats.value = await call<Stats>('/analytics')
  } catch (e) {
    error.value = (e as Error).message
  }
}
onMounted(load)
async function csv() {
  try {
    const r = await fetch(api + '/history.csv')
    if (!r.ok) throw Error()
    download(await r.text(), 'history.csv')
  } catch {
    error.value = 'CSV export failed'
  }
}
</script>
<template>
  <section class="dashboard">
    <div class="line">
      <h1>Analytics</h1>
      <button class="outlineBtn" @click="load"><i i-carbon-renew />Refresh</button
      ><button class="primary" @click="csv"><i i-carbon-download />Export CSV</button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="!stats && !error">Loading history…</p>
    <p v-else-if="stats?.total === 0">Send your first request to see analytics.</p>
    <template v-else-if="stats">
      <div class="metrics">
        <div
          v-for="(v, k) in {
            Requests: stats.total,
            Success: stats.success + '%',
            Failure: stats.failure + '%',
            Average: stats.average + ' ms',
            Median: stats.median + ' ms',
          }"
          :key="k"
        >
          {{ k }}<strong>{{ v }}</strong>
        </div>
      </div>
      <h2>Response time · last {{ stats.trend.length }} requests</h2>
      <div class="bars">
        <span
          v-for="r in stats.trend"
          :key="r.time"
          :title="r.time + ' · ' + r.ms + ' ms'"
          :style="{ height: Math.max(2, (100 * r.ms) / Math.max(1, ...stats.trend.map((t) => t.ms))) + '%' }"
        />
      </div>
      <div class="line">
        <small>Oldest</small
        ><small style="margin: auto">Peak {{ Math.max(...stats.trend.map((t) => t.ms)) }} ms</small
        ><small>Latest</small>
      </div>
      <h2>Status codes</h2>
      <div v-for="(n, code) in stats.codes" :key="code" class="line">
        <b>{{ Number(code) || 'Error' }}</b
        ><meter :max="stats.total" :value="n" />{{ n }}
      </div>
      <h2>Slowest endpoints · mean time</h2>
      <div v-for="r in stats.slow" :key="r.method + r.endpoint" class="line record">
        <b>{{ r.method }}</b
        ><span>{{ r.endpoint }}</span
        ><strong>{{ r.ms }} ms</strong>
      </div>
    </template>
  </section>
</template>
